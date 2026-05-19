"""
Route planning and movement logic.

The navigator converts screen-space flower positions into controller
stick inputs, walking the character toward each flower in order and
pressing Interact (A) to pick it.

Coordinate convention
---------------------
- (0, 0) is the top-left of the captured game frame.
- The character is assumed to be at the screen centre.
- Positive X  → right,  Positive Y  → down (screen space).
- Left-stick Y is inverted so positive ly moves the character forward
  (up the screen).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

import config
from controller import VirtualController
from vision import Flower


class NavState(Enum):
    IDLE       = auto()
    TURNING    = auto()
    WALKING    = auto()
    ARRIVING   = auto()
    PICKING    = auto()
    ROUTE_DONE = auto()


@dataclass
class Route:
    flowers: list[Flower]
    current_idx: int = 0

    @property
    def current(self) -> Optional[Flower]:
        if self.current_idx < len(self.flowers):
            return self.flowers[self.current_idx]
        return None

    def advance(self) -> None:
        self.current_idx += 1

    @property
    def remaining(self) -> int:
        return len(self.flowers) - self.current_idx

    @property
    def done(self) -> bool:
        return self.current_idx >= len(self.flowers)


def build_route(
    flowers: list[Flower],
    frame_w: int,
    frame_h: int,
) -> Route:
    """
    Build a greedy nearest-first route from the character's current position
    (screen centre) through all detected flowers.
    """
    if not flowers:
        return Route(flowers=[])

    origin_x = frame_w / 2
    origin_y = frame_h / 2

    remaining = list(flowers)
    ordered: list[Flower] = []
    cx, cy = origin_x, origin_y

    while remaining:
        best = min(remaining, key=lambda f: _dist(cx, cy, f.cx, f.cy))
        ordered.append(best)
        cx, cy = best.cx, best.cy
        remaining.remove(best)

    return Route(flowers=ordered)


class Navigator:
    """
    Drives the virtual controller to walk to and pick each flower on a route.
    Call .tick(flowers, frame_w, frame_h) every frame.
    """

    def __init__(self, controller: VirtualController):
        self._ctrl   = controller
        self._route: Optional[Route] = None
        self._state  = NavState.IDLE
        self._pick_start: float = 0.0
        self._frame_w: int = 1920
        self._frame_h: int = 1080

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def state(self) -> NavState:
        return self._state

    @property
    def route(self) -> Optional[Route]:
        return self._route

    def start_route(self, flowers: list[Flower], frame_w: int, frame_h: int) -> None:
        self._frame_w = frame_w
        self._frame_h = frame_h
        self._route  = build_route(flowers, frame_w, frame_h)
        self._state  = NavState.WALKING if not self._route.done else NavState.ROUTE_DONE

    def stop(self) -> None:
        self._ctrl.stop()
        self._state = NavState.IDLE
        self._route = None

    def tick(self, flowers: list[Flower]) -> NavState:
        """
        Called every frame.  Updates route targets with fresh positions,
        drives the controller, and advances the state machine.
        Returns the current NavState.
        """
        if self._state == NavState.IDLE:
            return self._state

        if self._state == NavState.ROUTE_DONE:
            self._ctrl.stop()
            return self._state

        if self._route is None or self._route.done:
            self._state = NavState.ROUTE_DONE
            self._ctrl.stop()
            return self._state

        # Refresh target position from live tracker data
        target = self._route.current
        target = _refresh_target(target, flowers)

        if target is None:
            # Flower disappeared — skip to next
            self._route.advance()
            return self._state

        cx_char = self._frame_w / 2
        cy_char = self._frame_h / 2

        dx = target.cx - cx_char
        dy = target.cy - cy_char
        dist = _dist(cx_char, cy_char, target.cx, target.cy)

        if self._state == NavState.PICKING:
            self._handle_picking()

        elif dist <= config.ARRIVAL_THRESHOLD_PX:
            self._state = NavState.PICKING
            self._ctrl.stop()
            self._pick_start = time.monotonic()
            self._ctrl.tap_button(config.BUTTON_INTERACT, hold=config.PICK_HOLD_SECONDS)

        else:
            self._state = NavState.WALKING
            lx, ly = _direction_to_stick(dx, dy, dist)
            speed = (
                config.SPRINT_SPEED
                if dist > config.SPRINT_DISTANCE_PX
                else config.WALK_SPEED
            )
            # Right-stick look: aim camera at the flower
            rx = _clamp(dx / (self._frame_w / 2) * 0.4)
            ry = _clamp(dy / (self._frame_h / 2) * 0.4)
            self._ctrl.move(lx=lx * speed, ly=ly * speed, rx=rx, ry=ry)

        return self._state

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _handle_picking(self) -> None:
        elapsed = time.monotonic() - self._pick_start
        if elapsed >= config.PICK_HOLD_SECONDS + 0.3:
            # Picking animation should be done; advance route
            self._route.advance()
            if self._route.done:
                self._state = NavState.ROUTE_DONE
                self._ctrl.stop()
            else:
                self._state = NavState.WALKING


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


def _clamp(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _direction_to_stick(dx: float, dy: float, dist: float) -> tuple[float, float]:
    """
    Convert screen-space delta to normalised left-stick (lx, ly).
    Screen Y is inverted relative to stick Y (up screen = forward = positive ly).
    """
    if dist < 1e-6:
        return 0.0, 0.0
    lx = _clamp(dx / dist)
    ly = _clamp(-dy / dist)   # invert Y: moving up screen = forward
    return lx, ly


def _refresh_target(
    target: Optional[Flower],
    flowers: list[Flower],
) -> Optional[Flower]:
    """Return updated flower with same ID from live list, or None if gone."""
    if target is None:
        return None
    for f in flowers:
        if f.id == target.id:
            return f
    return None
