"""
Screen capture and blue-flower detection / tracking.

FlowerTracker.update(frame) → list[Flower]

Each Flower has:
    .id          unique int
    .cx, .cy     centroid in frame-local pixels
    .area        contour area
    .bbox        (x, y, w, h)
    .missing     frames not seen
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

import cv2
import mss
import numpy as np

import config


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------

@dataclass
class Flower:
    id:      int
    cx:      float
    cy:      float
    area:    float
    bbox:    tuple[int, int, int, int]   # x, y, w, h
    missing: int = 0

    @property
    def center(self) -> tuple[float, float]:
        return self.cx, self.cy


# ---------------------------------------------------------------------------
# Screen capture
# ---------------------------------------------------------------------------

class ScreenCapture:
    """Captures the game monitor at up to TARGET_FPS."""

    def __init__(self):
        self._sct = mss.mss()
        # Load monitor geometry once; index 0 is virtual desktop
        monitors = self._sct.monitors
        idx = config.GAME_MONITOR
        if idx >= len(monitors):
            raise RuntimeError(
                f"GAME_MONITOR={idx} does not exist. "
                f"Available indices: 0–{len(monitors)-1}"
            )
        self._monitor = monitors[idx]
        self._last_grab = 0.0

    @property
    def monitor_info(self) -> dict:
        return dict(self._monitor)

    def grab(self) -> np.ndarray:
        """Return a BGR numpy array of the current game frame."""
        raw = self._sct.grab(self._monitor)
        # mss returns BGRA; drop alpha channel
        frame = np.array(raw)[:, :, :3]
        return frame

    def grab_throttled(self) -> Optional[np.ndarray]:
        """Return a frame only if enough time has elapsed for TARGET_FPS."""
        now = time.monotonic()
        if (now - self._last_grab) * 1000 < config.FRAME_BUDGET_MS:
            return None
        self._last_grab = now
        return self.grab()


# ---------------------------------------------------------------------------
# Flower detector
# ---------------------------------------------------------------------------

def detect_flowers(frame: np.ndarray) -> list[tuple[float, float, float, tuple]]:
    """
    Detect blue flower candidates in frame.
    Returns list of (cx, cy, area, (x,y,w,h)).
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = np.zeros(hsv.shape[:2], dtype=np.uint8)

    for rng in config.BLUE_FLOWER_HSV_RANGES:
        lo = np.array(rng["lower"], dtype=np.uint8)
        hi = np.array(rng["upper"], dtype=np.uint8)
        mask |= cv2.inRange(hsv, lo, hi)

    # Morphological cleanup — remove tiny speckles, close small gaps
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,  kernel, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    results = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if not (config.FLOWER_MIN_AREA <= area <= config.FLOWER_MAX_AREA):
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        cx = x + w / 2
        cy = y + h / 2
        results.append((cx, cy, area, (x, y, w, h)))

    return results


# ---------------------------------------------------------------------------
# Tracker
# ---------------------------------------------------------------------------

class FlowerTracker:
    """
    Simple nearest-neighbour tracker for up to MAX_FLOWERS flowers.
    Maintains stable IDs across frames.
    """

    def __init__(self):
        self._tracked: list[Flower] = []
        self._next_id = 1

    @property
    def flowers(self) -> list[Flower]:
        return list(self._tracked)

    def update(self, frame: np.ndarray) -> list[Flower]:
        detections = detect_flowers(frame)

        # Mark all existing as missing by default
        for f in self._tracked:
            f.missing += 1

        # Match detections to tracked flowers (nearest centroid)
        unmatched_dets = list(detections)
        for f in self._tracked:
            if not unmatched_dets:
                break
            best_idx, best_dist = _nearest(f.cx, f.cy, unmatched_dets)
            if best_dist <= config.TRACKER_MAX_DRIFT:
                cx, cy, area, bbox = unmatched_dets.pop(best_idx)
                f.cx = cx
                f.cy = cy
                f.area = area
                f.bbox = bbox
                f.missing = 0

        # Drop flowers missing too long
        self._tracked = [
            f for f in self._tracked
            if f.missing <= config.TRACKER_MAX_MISSING
        ]

        # Add new detections (up to MAX_FLOWERS total)
        for cx, cy, area, bbox in unmatched_dets:
            if len(self._tracked) >= config.MAX_FLOWERS:
                break
            self._tracked.append(
                Flower(id=self._next_id, cx=cx, cy=cy, area=area, bbox=bbox)
            )
            self._next_id += 1

        return self.flowers

    def clear(self) -> None:
        self._tracked.clear()

    # ------------------------------------------------------------------
    # Calibration helpers
    # ------------------------------------------------------------------

    @staticmethod
    def sample_hsv(frame: np.ndarray,
                   cx: int, cy: int,
                   radius: int = 8) -> tuple[float, float, float]:
        """Return the mean HSV value in a circle around (cx, cy)."""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
        cv2.circle(mask, (cx, cy), radius, 255, -1)
        mean = cv2.mean(hsv, mask=mask)
        return mean[0], mean[1], mean[2]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _nearest(
    cx: float, cy: float,
    candidates: list[tuple[float, float, float, tuple]],
) -> tuple[int, float]:
    best_idx, best_dist = 0, float("inf")
    for i, (fx, fy, *_) in enumerate(candidates):
        d = ((fx - cx) ** 2 + (fy - cy) ** 2) ** 0.5
        if d < best_dist:
            best_dist = d
            best_idx = i
    return best_idx, best_dist


def draw_detections(
    frame: np.ndarray,
    flowers: list[Flower],
    active_id: Optional[int] = None,
) -> np.ndarray:
    """Return a copy of frame with flower detections and IDs drawn on it."""
    out = frame.copy()
    for f in flowers:
        color = (0, 200, 255) if f.id == active_id else (255, 140, 0)
        x, y, w, h = f.bbox
        cv2.rectangle(out, (x, y), (x + w, y + h), color, 2)
        cv2.circle(out, (int(f.cx), int(f.cy)), 4, color, -1)
        cv2.putText(
            out, f"F{f.id}", (x, y - 6),
            cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1, cv2.LINE_AA,
        )
    return out
