"""
Fallout 76 Blue Flower Picking Bot
===================================
Usage:
    python main.py

Keys (with bot window focused):
    SPACE   — start / restart picking route
    S       — stop / pause
    ESC     — quit
    C       — calibration mode (sample HSV under cursor on game preview)

Requirements:
    pip install -r requirements.txt

    ViGEm Bus Driver must be installed on Windows:
    https://github.com/nefarius/ViGEmBus/releases
"""

from __future__ import annotations

import sys
import time

import pygame

import config
from controller import VirtualController
from navigation import Navigator, NavState, build_route
from ui import Dashboard
from vision import FlowerTracker, ScreenCapture, draw_detections


def main() -> None:
    capture    = ScreenCapture()
    tracker    = FlowerTracker()
    dashboard  = Dashboard()

    with VirtualController() as ctrl:
        navigator = Navigator(ctrl)
        dashboard.log("Virtual controller connected.")
        dashboard.log(
            f"Game monitor: {config.GAME_MONITOR}  |  "
            f"UI monitor: {config.UI_MONITOR}"
        )
        dashboard.log("SPACE = start route   S = stop   ESC = quit")

        last_frame: object = None
        running = True
        calibration_mode = False

        # --------------- main loop ----------------------------------------
        while running:
            loop_start = time.monotonic()

            # --- pygame events ---
            if not dashboard.pump():
                break

            keys = pygame.key.get_just_pressed()

            if keys[pygame.K_ESCAPE]:
                break

            if keys[pygame.K_s]:
                navigator.stop()
                dashboard.log("Stopped.")

            if keys[pygame.K_c]:
                calibration_mode = not calibration_mode
                dashboard.log(
                    "Calibration mode ON." if calibration_mode
                    else "Calibration mode OFF."
                )

            if keys[pygame.K_SPACE]:
                flowers = tracker.flowers
                if flowers:
                    mon = capture.monitor_info
                    navigator.start_route(
                        flowers,
                        frame_w=mon["width"],
                        frame_h=mon["height"],
                    )
                    dashboard.log(
                        f"Route started: {len(flowers)} flower(s)."
                    )
                else:
                    dashboard.log("No flowers detected yet — can't start route.")

            # --- capture & detect ---
            frame = capture.grab_throttled()
            if frame is not None:
                last_frame = frame
                flowers = tracker.update(frame)
            else:
                flowers = tracker.flowers

            # --- navigation tick ---
            state = navigator.tick(flowers)

            if state == NavState.ROUTE_DONE:
                dashboard.log("Route complete! All flowers picked.")
                navigator.stop()

            # --- render dashboard ---
            route = navigator.route
            active_id = (route.current.id if route and route.current else None)

            dashboard.render(
                game_frame=last_frame,
                flowers=flowers,
                route=route,
                state=state,
                active_id=active_id,
            )

            # --- frame-rate cap ---
            elapsed_ms = (time.monotonic() - loop_start) * 1000
            sleep_ms   = config.FRAME_BUDGET_MS - elapsed_ms
            if sleep_ms > 0:
                time.sleep(sleep_ms / 1000.0)

        # ------------------------------------------------------------------
        navigator.stop()
        dashboard.close()


if __name__ == "__main__":
    main()
