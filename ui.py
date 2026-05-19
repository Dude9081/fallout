"""
Left-screen dashboard using pygame.

Layout
------
+-----------------------------------+----------+
|                                   | Status   |
|   Game-feed preview               | panel    |
|   (with flower boxes & route)     |          |
|                                   | Flower   |
+-----------------------------------+ list     |
|   Log strip (last N messages)     |          |
+-----------------------------------+----------+
"""

from __future__ import annotations

import math
import time
from collections import deque
from typing import Optional

import cv2
import numpy as np
import pygame

import config
from navigation import NavState, Route
from vision import Flower


_LOG_MAX = 12


class Dashboard:
    """Renders the bot status on the left monitor."""

    def __init__(self):
        pygame.init()
        # Position window on left monitor by setting SDL env before display init.
        # mss monitors include offset for multi-monitor; replicate that here.
        import mss
        with mss.mss() as sct:
            monitors = sct.monitors
            ui_idx = config.UI_MONITOR
            if ui_idx < len(monitors):
                mon = monitors[ui_idx]
                import os
                os.environ.setdefault(
                    "SDL_VIDEO_WINDOW_POS",
                    f"{mon['left']},{mon['top']}",
                )

        self._screen = pygame.display.set_mode(
            (config.UI_WIDTH, config.UI_HEIGHT),
            pygame.NOFRAME,
        )
        pygame.display.set_caption(config.UI_TITLE)

        self._font       = pygame.font.SysFont("monospace", config.UI_FONT_SIZE)
        self._font_small = pygame.font.SysFont("monospace", config.UI_SMALL_FONT)

        self._log: deque[tuple[float, str]] = deque(maxlen=_LOG_MAX)
        self._fps_history: deque[float] = deque(maxlen=60)
        self._last_frame_time = time.monotonic()

        self._preview_w = int(config.UI_WIDTH  * config.PREVIEW_WIDTH_FRAC)
        self._preview_h = int(config.UI_HEIGHT * config.PREVIEW_HEIGHT_FRAC)
        self._panel_x   = self._preview_w + 8
        self._panel_w   = config.UI_WIDTH - self._panel_x - 4

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def log(self, msg: str) -> None:
        self._log.append((time.monotonic(), msg))

    def pump(self) -> bool:
        """Process pygame events.  Returns False if the window was closed."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return False
        return True

    def render(
        self,
        game_frame: Optional[np.ndarray],
        flowers: list[Flower],
        route: Optional[Route],
        state: NavState,
        active_id: Optional[int] = None,
    ) -> None:
        now = time.monotonic()
        dt = now - self._last_frame_time
        self._last_frame_time = now
        if dt > 0:
            self._fps_history.append(1.0 / dt)

        self._screen.fill(config.UI_BG_COLOR)

        self._draw_preview(game_frame, flowers, route, active_id)
        self._draw_panel(flowers, route, state)
        self._draw_log()

        pygame.display.flip()

    def close(self) -> None:
        pygame.quit()

    # ------------------------------------------------------------------
    # Internal drawing helpers
    # ------------------------------------------------------------------

    def _draw_preview(
        self,
        frame: Optional[np.ndarray],
        flowers: list[Flower],
        route: Optional[Route],
        active_id: Optional[int],
    ) -> None:
        pw, ph = self._preview_w, self._preview_h

        if frame is not None:
            # Draw route lines first (on frame)
            frame_disp = _draw_route_on_frame(frame, flowers, route, active_id)
            # Resize to preview area
            small = cv2.resize(frame_disp, (pw, ph), interpolation=cv2.INTER_LINEAR)
            # BGR → RGB for pygame
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            surf = pygame.surfarray.make_surface(np.transpose(rgb, (1, 0, 2)))
            self._screen.blit(surf, (0, 0))
        else:
            pygame.draw.rect(self._screen, (30, 30, 40), (0, 0, pw, ph))
            _blit_text(self._screen, self._font, "Waiting for game frame…",
                       config.UI_TEXT_COLOR, pw // 2, ph // 2, centre=True)

        # Border
        pygame.draw.rect(self._screen, (60, 60, 80), (0, 0, pw, ph), 1)

    def _draw_panel(
        self,
        flowers: list[Flower],
        route: Optional[Route],
        state: NavState,
    ) -> None:
        px = self._panel_x
        y  = 10
        lh = config.UI_FONT_SIZE + 4

        # FPS
        fps = (sum(self._fps_history) / len(self._fps_history)
               if self._fps_history else 0.0)
        fps_color = config.UI_ACTIVE_COLOR if fps >= 50 else config.UI_WARN_COLOR
        _blit_text(self._screen, self._font, f"FPS: {fps:5.1f}",
                   fps_color, px, y)
        y += lh + 4

        # State
        state_color = _state_color(state)
        _blit_text(self._screen, self._font, f"State: {state.name}",
                   state_color, px, y)
        y += lh + 8

        # Divider
        pygame.draw.line(self._screen, (60, 60, 80),
                         (px, y), (config.UI_WIDTH - 4, y))
        y += 8

        # Flower list
        _blit_text(self._screen, self._font_small, "Tracked flowers:",
                   config.UI_TEXT_COLOR, px, y)
        y += config.UI_SMALL_FONT + 4

        active_id = (
            route.current.id
            if route and route.current
            else None
        )
        for f in flowers:
            col = (
                config.UI_ACTIVE_COLOR if f.id == active_id
                else config.UI_FLOWER_COLOR
            )
            marker = "▶ " if f.id == active_id else "  "
            _blit_text(
                self._screen, self._font_small,
                f"{marker}F{f.id}  ({int(f.cx):4d},{int(f.cy):4d})  "
                f"area={int(f.area)}",
                col, px, y,
            )
            y += config.UI_SMALL_FONT + 2

        if not flowers:
            _blit_text(self._screen, self._font_small, "  (none detected)",
                       (100, 100, 120), px, y)
            y += config.UI_SMALL_FONT + 2

        y += 8
        pygame.draw.line(self._screen, (60, 60, 80),
                         (px, y), (config.UI_WIDTH - 4, y))
        y += 8

        # Route summary
        if route:
            _blit_text(
                self._screen, self._font_small,
                f"Route: {route.current_idx}/{len(route.flowers)} done  "
                f"({route.remaining} left)",
                config.UI_ROUTE_COLOR, px, y,
            )
        else:
            _blit_text(self._screen, self._font_small, "Route: (none)",
                       (100, 100, 120), px, y)

    def _draw_log(self) -> None:
        log_y = self._preview_h + 6
        lh = config.UI_SMALL_FONT + 2
        now = time.monotonic()
        for ts, msg in self._log:
            age = now - ts
            alpha = max(40, int(255 * (1.0 - age / 30.0)))
            col = (min(255, alpha), min(255, alpha), min(255, alpha))
            _blit_text(self._screen, self._font_small, msg, col, 4, log_y)
            log_y += lh


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _blit_text(
    surface: pygame.Surface,
    font: pygame.font.Font,
    text: str,
    color: tuple,
    x: int,
    y: int,
    centre: bool = False,
) -> None:
    rendered = font.render(text, True, color)
    if centre:
        rect = rendered.get_rect(center=(x, y))
        surface.blit(rendered, rect)
    else:
        surface.blit(rendered, (x, y))


def _state_color(state: NavState) -> tuple:
    return {
        NavState.IDLE:       config.UI_TEXT_COLOR,
        NavState.TURNING:    config.UI_ACTIVE_COLOR,
        NavState.WALKING:    config.UI_ROUTE_COLOR,
        NavState.ARRIVING:   config.UI_ACTIVE_COLOR,
        NavState.PICKING:    (255, 160, 60),
        NavState.ROUTE_DONE: (100, 255, 100),
    }.get(state, config.UI_TEXT_COLOR)


def _draw_route_on_frame(
    frame: np.ndarray,
    flowers: list[Flower],
    route: Optional[Route],
    active_id: Optional[int],
) -> np.ndarray:
    out = frame.copy()
    h, w = out.shape[:2]
    char_x, char_y = w // 2, h // 2

    # Draw route lines
    if route and route.flowers:
        prev = (char_x, char_y)
        for f in route.flowers[route.current_idx:]:
            pt = (int(f.cx), int(f.cy))
            cv2.line(out, prev, pt, (60, 220, 100), 1, cv2.LINE_AA)
            prev = pt

    # Draw flower markers
    for f in flowers:
        color = (0, 200, 255) if f.id == active_id else (255, 140, 0)
        x, y, bw, bh = f.bbox
        cv2.rectangle(out, (x, y), (x + bw, y + bh), color, 2)
        cv2.circle(out, (int(f.cx), int(f.cy)), 5, color, -1)
        cv2.putText(
            out, f"F{f.id}", (x, y - 6),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA,
        )

    # Draw character marker
    cv2.drawMarker(out, (char_x, char_y), (200, 200, 200),
                   cv2.MARKER_CROSS, 20, 1, cv2.LINE_AA)

    return out
