"""
Fallout 76 Flower Picking Bot — Configuration
All tunable values live here. Edit before running.
"""

# ---------------------------------------------------------------------------
# Monitor layout
# ---------------------------------------------------------------------------
# mss monitor indices: 0 = full virtual desktop, 1+ = individual monitors.
# Adjust GAME_MONITOR and UI_MONITOR to match your physical setup.
# Right screen = game, left screen = bot UI.
GAME_MONITOR = 2   # monitor index for the right (game) screen
UI_MONITOR   = 1   # monitor index for the left (bot UI) screen

# ---------------------------------------------------------------------------
# Target frame rate
# ---------------------------------------------------------------------------
TARGET_FPS = 60
FRAME_BUDGET_MS = 1000.0 / TARGET_FPS   # ~16.67 ms per frame

# ---------------------------------------------------------------------------
# Flower detection — blue flower HSV ranges
# These are initial estimates.  Run calibrate_vision() after capturing
# screenshots of actual in-game flowers to refine the values.
# ---------------------------------------------------------------------------

# HSV lower / upper bounds for Fallout 76 blue Bloodleaf / Aster flowers.
# Format: [H, S, V]  (OpenCV uses H: 0-179, S: 0-255, V: 0-255)
BLUE_FLOWER_HSV_RANGES = [
    # primary blue-violet range
    {"lower": [100, 80,  60],  "upper": [130, 255, 255]},
    # secondary cyan-blue range (some lighting conditions)
    {"lower": [85,  60,  80],  "upper": [105, 255, 255]},
]

# Minimum contour area in pixels to be considered a flower (filters noise)
FLOWER_MIN_AREA = 120
# Maximum contour area (avoids sky/water false positives)
FLOWER_MAX_AREA = 8000

# How many flowers to track simultaneously
MAX_FLOWERS = 3

# Pixels a detection centroid can move between frames and still be the same flower
TRACKER_MAX_DRIFT = 60

# Frames a tracked flower can be "missing" before it is dropped
TRACKER_MAX_MISSING = 20

# ---------------------------------------------------------------------------
# Navigation / controller
# ---------------------------------------------------------------------------
# Analogue stick dead-zone (0.0–1.0)
STICK_DEADZONE = 0.10

# How close (in screen pixels from centre) we consider the flower "reached"
ARRIVAL_THRESHOLD_PX = 30

# Walk speed — left-stick magnitude when approaching a flower (0.0–1.0)
WALK_SPEED = 0.55

# Sprint speed — used when flower is far away
SPRINT_SPEED = 1.0
SPRINT_DISTANCE_PX = 200

# Duration (seconds) the interact button is held to pick a flower
PICK_HOLD_SECONDS = 0.15

# Xbox button mappings  (vgamepad XUSB_BUTTON constants)
BUTTON_INTERACT = "A"       # E / interact in Fallout 76
BUTTON_SPRINT   = "LEFT_THUMBSTICK"   # sprint modifier via stick click

# ---------------------------------------------------------------------------
# UI dashboard
# ---------------------------------------------------------------------------
UI_WIDTH  = 960
UI_HEIGHT = 540
UI_TITLE  = "FO76 Flower Bot"

# Colours (R, G, B)
UI_BG_COLOR      = (15,  15,  20)
UI_TEXT_COLOR    = (220, 220, 220)
UI_FLOWER_COLOR  = (80,  140, 255)
UI_ROUTE_COLOR   = (80,  255, 140)
UI_ACTIVE_COLOR  = (255, 200,  60)
UI_WARN_COLOR    = (255,  80,  80)
UI_FONT_SIZE     = 18
UI_SMALL_FONT    = 14

# Fraction of the dashboard occupied by the game-feed preview
PREVIEW_WIDTH_FRAC  = 0.60
PREVIEW_HEIGHT_FRAC = 0.70
