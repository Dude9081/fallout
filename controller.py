"""
Virtual Xbox 360 controller wrapper using vgamepad / ViGEm.

Usage:
    ctrl = VirtualController()
    ctrl.connect()
    ctrl.move(lx=0.5, ly=-0.3)   # left stick
    ctrl.press_button("A")
    ctrl.release_button("A")
    ctrl.disconnect()
"""

import time
import threading
import vgamepad as vg

import config

# Map friendly button names → vgamepad XUSB_BUTTON values
_BUTTON_MAP = {
    "A":                  vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
    "B":                  vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
    "X":                  vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
    "Y":                  vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
    "LB":                 vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
    "RB":                 vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
    "START":              vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
    "BACK":               vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
    "DPAD_UP":            vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
    "DPAD_DOWN":          vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
    "DPAD_LEFT":          vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
    "DPAD_RIGHT":         vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
    "LEFT_THUMBSTICK":    vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
    "RIGHT_THUMBSTICK":   vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
}


def _clamp(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _apply_deadzone(v: float, dz: float) -> float:
    if abs(v) < dz:
        return 0.0
    return v


class VirtualController:
    """Thread-safe virtual Xbox 360 gamepad."""

    def __init__(self):
        self._pad: vg.VX360Gamepad | None = None
        self._lock = threading.Lock()
        self._lx = 0.0
        self._ly = 0.0
        self._rx = 0.0
        self._ry = 0.0
        self._lt = 0.0
        self._rt = 0.0

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def connect(self) -> None:
        with self._lock:
            self._pad = vg.VX360Gamepad()
            self._pad.reset()
            self._pad.update()

    def disconnect(self) -> None:
        with self._lock:
            if self._pad:
                self._pad.reset()
                self._pad.update()
                self._pad = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *_):
        self.disconnect()

    # ------------------------------------------------------------------
    # Sticks & triggers
    # ------------------------------------------------------------------

    def move(self, lx: float = 0.0, ly: float = 0.0,
             rx: float = 0.0, ry: float = 0.0) -> None:
        """Set left/right analogue stick positions.  Values are -1.0 to 1.0.
        Positive lx = right, positive ly = forward."""
        dz = config.STICK_DEADZONE
        self._lx = _clamp(_apply_deadzone(lx, dz))
        self._ly = _clamp(_apply_deadzone(ly, dz))
        self._rx = _clamp(_apply_deadzone(rx, dz))
        self._ry = _clamp(_apply_deadzone(ry, dz))
        self._flush_sticks()

    def stop(self) -> None:
        """Zero all stick and trigger inputs."""
        self._lx = self._ly = self._rx = self._ry = 0.0
        self._lt = self._rt = 0.0
        with self._lock:
            if self._pad:
                self._pad.reset()
                self._pad.update()

    def set_trigger(self, left: float = 0.0, right: float = 0.0) -> None:
        self._lt = _clamp(left, 0.0, 1.0)
        self._rt = _clamp(right, 0.0, 1.0)
        with self._lock:
            if self._pad:
                self._pad.left_trigger_float(value_float=self._lt)
                self._pad.right_trigger_float(value_float=self._rt)
                self._pad.update()

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    def press_button(self, name: str) -> None:
        btn = _BUTTON_MAP[name.upper()]
        with self._lock:
            if self._pad:
                self._pad.press_button(button=btn)
                self._pad.update()

    def release_button(self, name: str) -> None:
        btn = _BUTTON_MAP[name.upper()]
        with self._lock:
            if self._pad:
                self._pad.release_button(button=btn)
                self._pad.update()

    def tap_button(self, name: str, hold: float = 0.1) -> None:
        """Press, wait hold seconds, then release."""
        self.press_button(name)
        time.sleep(hold)
        self.release_button(name)

    # ------------------------------------------------------------------
    # Convenience: look toward a screen-space delta
    # ------------------------------------------------------------------

    def look_toward(self, dx: float, dy: float, sensitivity: float = 0.8) -> None:
        """Nudge the right stick toward (dx, dy) normalised to ±1."""
        mag = (dx ** 2 + dy ** 2) ** 0.5
        if mag < 1e-6:
            return
        rx = _clamp(dx / mag * sensitivity)
        ry = _clamp(dy / mag * sensitivity)
        self.move(lx=self._lx, ly=self._ly, rx=rx, ry=ry)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _flush_sticks(self) -> None:
        with self._lock:
            if self._pad:
                self._pad.left_joystick_float(
                    x_value_float=self._lx,
                    y_value_float=self._ly,
                )
                self._pad.right_joystick_float(
                    x_value_float=self._rx,
                    y_value_float=self._ry,
                )
                self._pad.update()
