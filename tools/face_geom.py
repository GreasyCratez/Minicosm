"""Minicosm face geometry, shared by the print (face_paint.py), the 3D bake (render_pedal.py) and the skin
(make_skin.py). No dependencies.

Positions are "face pixels": the 1280 x 628 coordinates of the flat 1.2.x face, so the 3D pedal keeps the same
layout. The box is the rectangle BOX in them; render_pedal.py builds it in inches (model_xy) and anchors.json says
where it landed on the screen. 1.3.0 moved a few things apart so a finger still hits them at the smaller 3D size:
the knob columns sit a little closer, the list boxes are wider and the phrase looper's rows are taller.
"""
BOX = (12, 6, 926, 616)                 # x, y, w, h of the enclosure in face pixels
OX, OY, FW, FH = BOX
PED_W = 7.6                             # inches across
UNIT = PED_W / FW                       # inches per face pixel
PED_L = FH * UNIT                       # about 5.06 deep
PED_H = 1.15                            # box height

# ---- eight knobs, the TIME ring and the selector ----
A, B, C, D = 100, 226, 350, 466         # knob columns
Y1, Y2 = 88, 252                        # knob rows
KNOB_D = 72                             # diameter (face px)
KNOB_H = 0.30                           # height, inches
TICK_R0, TICK_R1 = 42.0, 50.0           # printed tick ring
KNOBS = {                               # parameter -> (x, y, label, grey second legend)
    "Activity": (A, Y1, "ACTIVITY", ""),
    "Time": (A, Y2, "TIME", ""),
    "Shape": (B, Y1, "SHAPE", "MOD FREQ"),
    "Repeats": (B, Y2, "REPEATS", "MOD DEPTH"),
    "Filter": (C, Y1, "FILTER", "RESONANCE"),
    "Space": (C, Y2, "SPACE", "REVERB TIME"),
    "Mix": (D, Y1, "MIX", "EFFECT VOLUME"),
    "Loop Level": (D, Y2, "LOOP LEVEL", "FADE TIME"),
}
TIME_ANGLES = [-92.0, -46.0, 0.0, 46.0, 92.0, 138.0]      # 1/4, 1/2, Tap, 2X, 4X, 8X (degrees clockwise from 12)
TIME_SPAN = (-115.0, 161.0)
TIME_NAMES = ["1/4", "1/2", "TAP", "2X", "4X", "8X"]
TIME_SEGS = 24
SEG_R0, SEG_R1 = KNOB_D / 2 + 7.0, KNOB_D / 2 + 15.0
EX, EY, ED = 716, 160, 80               # the selector knob
ENC_H = 0.36

# ---- the four effect lists: title, box (x, y, w, h), LED side, names ----
LISTS = [("MICRO LOOP", (536, 32, 148, 114), "left", ["Mosaic", "Seq", "Glide"]),
         ("GRANULES", (748, 32, 164, 114), "right", ["Haze", "Tunnel", "Strum"]),
         ("GLITCH", (536, 172, 148, 114), "left", ["Blocks", "Interrupt", "Arp"]),
         ("MULTIDELAY", (748, 172, 164, 84), "right", ["Pattern", "Warp"])]
ROW_H = 30
USER_BAR = (750, 264, 160, 28)          # the cyan bar with the live effect name
LED_R = 9.0                             # list / looper LED bezel radius


def list_led(i, k):
    """Centre of LED k in list i."""
    _, (x, y, w, h), side, _ = LISTS[i]
    cy = y + 14 + k * ROW_H + ROW_H / 2
    return (x + 19, cy) if side == "left" else (x + w - 19, cy)


# ---- round lit buttons: name -> (x, y, lens diameter, colour) ----
RED = (244, 70, 58)
ORANGE = (250, 130, 26)
CYAN = (18, 166, 220)
SYNC_C = (A, 374)
TMODE_Y = 438
TMODE_X = (A - 33, A + 33)
LOOP_X = 726                            # the looper's two buttons
PL_BOX = (540, 310, 372, 166)
PL_ROWS = (344, 410)
BUTTONS = {
    "sync": (SYNC_C[0], SYNC_C[1], 34, RED),
    "subdiv": (TMODE_X[0], TMODE_Y, 31, ORANGE),
    "tempo": (TMODE_X[1], TMODE_Y, 31, CYAN),
    "looper": (LOOP_X, 350, 34, RED),
    "reverse": (LOOP_X, 448, 30, CYAN),
}
REV_BAR = (LOOP_X + 8, 436, 160, 24)

# ---- single LEDs: name -> (x, y, colour) ----
LEDS = {"fwdrev": (EX, 103, ORANGE), "hold": (810, 489, ORANGE),
        "Pre-FX": (559, PL_ROWS[0], ORANGE), "Looper Only": (559, PL_ROWS[1], ORANGE),
        "Burst": (893, PL_ROWS[0], ORANGE), "Quantize": (893, PL_ROWS[1], ORANGE)}

# ---- the four bar lights (variation), the mark under them ----
BARS_C = (488, 426)
BAR_W, BAR_H, BAR_GAP = 20, 46, 7


def bar_rect(i):
    total = 4 * BAR_W + 3 * BAR_GAP
    x = BARS_C[0] - total / 2 + i * (BAR_W + BAR_GAP)
    return (x, BARS_C[1] - BAR_H / 2, BAR_W, BAR_H)


MARK = (BARS_C[0] - 66, 456, 132)       # the Greasy.wtf mark: left, top, width (under the lights, where a maker's sits)

# ---- the footswitch rail ----
FY = 556
FL, FC, FR = 116, 488, 850
FS = {"tap": (FL, FY), "bypass": (FC, FY), "hold": (FR, FY)}
FS_D = 74                               # washer diameter
RING_R0, RING_R1 = FS_D / 2 + 3.0, FS_D / 2 + 10.0
EMBLEM = (292, FY, 96)


def model_xy(x, y):
    """Face pixels -> model x, y in inches (origin under the box's centre, y to the back)."""
    return (x - OX - FW / 2.0) * UNIT, (FH / 2.0 - (y - OY)) * UNIT
