"""bent_spec.py - Minicosm's BENT page: the granular pedal's board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Minicosm's board).

The board: U1, the grain DSP, its crystal Y1, U2, the SDRAM that holds the last 20 seconds of input (the capture
memory every grain is read from), U3, the codec, and the 3.3 V regulator. The bends (src/dsp/Engine.h, bent*()):
  XTAL       a pot across the crystal               -> the whole DSP runs slow: grains drop up to an octave, the
                                                       steps stretch, the output aliases
  BIT ROT    a data line of U2 bridged to a noisy pad -> random bit flips land in the capture memory: crackle, glints
  GHOST      U2's address pin lifted on a clip       -> for moments nothing new is written: grains read stale memory
  LOOPBACK   a bodge wire from the codec's output     -> the wet signal goes round again into the memory: flurries
             back to its input
  FINGER     brass body contacts on Y1's load caps   -> the clock wanders under a finger (pitch and timing drift)
  STARVE     a pot in series with the 3.3 V regulator -> the wet path sags with the level, then sputters out
  RAM        which data lines still reach U2: 16 bit (stock) / 12 bit / 8 bit
  BEND       the toggle that switches all of it in (down = the stock pedal, bit-identical)
Coral solder mask, a snow globe (a tiny world in a glass, the minicosm) hidden in the copper, REV GC-25.

The coral mask and the snow globe are registered here, not in bent_board.py, so that file stays identical in every
plugin (MoodRing's copy is the master).

Q-Links in COLUMNS (the house direction, 2026-12-05). The master bent_board.py draws two rows of four panels; this
file registers a two-column layout at import (as The Lost Hertz does), so bent_board.py stays byte-identical:
  left column  (Q-Link bank 1, spec "top")     Xtal, Bit Rot, Ghost, Loopback
  right column (Q-Link bank 2, spec "bottom")  Finger, Starve, RAM, BEND        (BEND last, bottom right)
The parts sit between the columns. If the master gains a column option, delete the layout block and use it.
"""

import bent_board as bb

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)           # the via stitching along the top and bottom edges skips these x ranges


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


# Gold pads sit where bent_board.render_page puts them: left column 14 px under each panel, right column 14 px over
# it; pad_dx moves them just outside the column, into the board.
_control_layout = bb.control_layout


def _layout_48(ctl, row, col):
    """The RAM segments at 50 px tall (the shared board draws them 40 px, under the 48 px touch minimum)."""
    out = _control_layout(ctl, row, col)
    for wd in out:
        if wd["kind"] == "bseg":
            wd["y"] -= 3
            wd["h"] = 50
    return out


bb.control_layout = _layout_48


LPAD = bb.SLOT_W + 14             # left column: x = 332
RPAD = -14                        # right column: x = 948


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- Minicosm's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("coral", dict(sub=(58, 16, 12), pour=(168, 66, 52), hi=(190, 82, 66), hi2=(218, 114, 94),
                                  hatch=(206, 104, 86), panel=(32, 9, 7), line=(250, 222, 212),
                                  dim=(246, 206, 196), edge=(38, 9, 5), bevel=(200, 98, 80)))

_mascot_mask = bb.mascot_mask


def _snow_globe_mask(kind, x, y, s=1.0):
    """A snow globe: a glass ball with a little house and a fir tree inside, snow falling, on a turned base."""
    if kind != "snow globe":
        return _mascot_mask(kind, x, y, s)
    import math
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def rrect(x0, y0, x1, y1, r, fill=255):
        (ax, ay), (bx, by) = T(x0, y0), T(x1, y1)
        d.rounded_rectangle([bb.P(ax), bb.P(ay), bb.P(bx), bb.P(by)], radius=bb.P(r * s), fill=fill)

    ell(100, 92, 84, 84)                                                   # the glass
    ell(100, 92, 72, 72, 0)                                                # hollow: the copper shows through
    poly([(28, 150), (172, 150), (160, 168), (40, 168)])                   # the snow drift the scene stands on
    poly([(64, 150), (64, 118), (84, 100), (104, 118), (104, 150)])        # a little house ...
    rrect(76, 128, 90, 150, 2, 0)                                          # ... with a door
    poly([(132, 64), (112, 104), (124, 104), (108, 128), (156, 128), (140, 104), (152, 104)])   # a fir tree
    rrect(128, 128, 136, 150, 1)
    poly([(30, 168), (170, 168), (184, 206), (16, 206)])                   # the turned base
    rrect(10, 204, 190, 220, 5)
    poly([(36, 176), (164, 176), (168, 186), (32, 186)], 0)                # a groove round the base
    extras.append((bb.bezier(T(44, 50), T(56, 28), T(80, 16), T(104, 14), 24), 2.0))   # light on the glass
    for k, (fx, fy) in enumerate(((52, 74), (76, 52), (120, 40), (150, 70), (44, 112), (158, 108), (96, 70),
                                  (64, 92), (134, 92), (110, 54))):         # the snow
        px_, py_ = T(fx, fy)
        dots.append((px_, py_, (2.2 if k % 3 else 3.0) * s))
    _ = math
    return m, extras, dots


bb.mascot_mask = _snow_globe_mask

# ---- the parts (all between the columns: x 340 .. 940) ---------------------------------------------------------
Y1 = (560, 58)       # the DSP's crystal
U1 = (600, 172)      # grain DSP
U2 = (600, 300)      # SDRAM: the 20 s capture memory
U3 = (560, 470)      # codec
XPOT = (410, 96)     # XTAL pot
NOISE = (440, 372)   # the noisy pad BIT ROT bridges to (a 100n film cap)
CLIP = (470, 454)    # where GHOST's clip lead ends
FC = ((842, 52), (892, 52))   # FINGER's brass contacts
SPOT = (880, 236)    # STARVE pot
VR1 = (850, 316)     # 3.3 V regulator


def parts(d, lyr):
    _ = lyr
    # Y1 and its load caps (FINGER's contacts are wired to them), the XTAL pot
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 30, Y1[1] - 34), "Y1", 15)
    bb.ceramic(d, Y1[0] - 52, Y1[1] + 36, 10, "18p")
    bb.ceramic(d, Y1[0] + 52, Y1[1] + 36, 10, "18p")
    bb.pot(d, XPOT[0], XPOT[1], 24, "XTAL")
    for x, y in FC:
        bb.body_contact(d, x, y)
    # U1: the grain DSP
    bb.dip(d, U1[0], U1[1], 40, 236, 62, ["GRAIN DSP", "32 VOICES"], print_size=15)
    bb.silk_text(d, (U1[0] - 118, U1[1] + 36), "U1", 13)
    # U2: the capture memory
    bb.dip(d, U2[0], U2[1], 28, 196, 56, ["SDRAM", "20 S CAPTURE"], print_size=14)
    bb.silk_text(d, (U2[0] - 126, U2[1] - 8), "U2", 13)
    bb.film_box(d, NOISE[0], NOISE[1], 46, 20, "100n")
    # U3: the codec, and the LOOPBACK path round it
    bb.dip(d, U3[0], U3[1], 16, 112, 44, ["CODEC", "24/48"], print_size=13)
    bb.silk_text(d, (U3[0] + 62, U3[1] - 8), "U3", 13)
    # the 3.3 V supply and the STARVE pot
    bb.film_box(d, VR1[0], VR1[1], 40, 22, "3V3")
    bb.silk_text(d, (VR1[0] - 14, VR1[1] - 34), "VR1", 13)
    bb.electrolytic(d, 906, 316, 14, "C4")
    bb.pot(d, SPOT[0], SPOT[1], 22, "STARVE")
    bb.resistor(d, 380, 460, 236)
    bb.silk_text(d, (406, 248), "R9", 13)


def on_tape(d, lyr):
    _ = lyr
    # RAM: three cut data-line jumpers, bits of wire taped beside the memory
    for y in (272, 300, 328):
        bb.leads(d, (744, y), (776, y), 2.4)
        bb.solder_joint(d, 744, y, 4)
        bb.solder_joint(d, 776, y, 4)


PRODUCT = "Minicosm"
TABS = ["PEDAL", "EFFECT", "SHIFT", "LOOPER", "BENT"]
ACTIVE = 4
DEMO = {"Xtal": (0.3, "30 %"), "Bit Rot": (0.2, "20 %"), "Ghost": (0.0, "0 %"), "Loopback": (0.35, "35 %"),
        "Finger": (0.55, "55 %"), "Starve": (0.0, "0 %"), "RAM": (0, ""), "Bend": (1, "")}

SPEC = dict(
    mask="coral",
    title="MINICOSM",
    rev="REV GC-25",
    mascot=("snow globe", 724, 376, 0.8),
    seed=25,
    top=[
        dict(kind="knob", param="Xtal", name="Xtal", pad_dx=LPAD, to=(XPOT[0], XPOT[1] + 22),
             path=bb.route_hv(lpad(0), (XPOT[0], XPOT[1] + 22))),
        dict(kind="knob", param="Bit Rot", name="Bit Rot", pad_dx=LPAD, to=(NOISE[0] - 23, NOISE[1]),
             path=[lpad(1), (380, lpad(1)[1]), (396, lpad(1)[1] + 16), (396, NOISE[1]), (NOISE[0] - 23, NOISE[1])]),
        dict(kind="knob", param="Ghost", name="Ghost", pad_dx=LPAD, to=CLIP, path=[lpad(2), CLIP]),
        dict(kind="knob", param="Loopback", name="Loopback", pad_dx=LPAD, to=(U3[0] - 56, U3[1]),
             path=[lpad(3), (352, lpad(3)[1]), (368, lpad(3)[1] - 16), (368, U3[1] + 16), (384, U3[1]),
                   (U3[0] - 56, U3[1])]),
    ],
    bottom=[
        dict(kind="knob", param="Finger", name="Finger", pad_dx=RPAD, to=FC[1],
             path=[rpad(0), (FC[1][0] + 14, rpad(0)[1]), FC[1]]),
        dict(kind="knob", param="Starve", name="Starve", pad_dx=RPAD, to=(SPOT[0], SPOT[1] - 22),
             path=[rpad(1), (SPOT[0] + 16, rpad(1)[1]), (SPOT[0], rpad(1)[1] + 16), (SPOT[0], SPOT[1] - 22)]),
        dict(kind="seg", param="RAM", name="RAM", options=["16 bit", "12 bit", "8 bit"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] + 30, Y1[1]), (640, Y1[1]), (656, Y1[1] + 16), (656, U1[1] - 32)],      # Y1 -> U1
        [(560, U1[1] + 32), (560, U2[1] - 28)],                                            # U1 <-> U2 bus
        [(600, U1[1] + 32), (600, U2[1] - 28)],
        [(640, U1[1] + 32), (640, U2[1] - 28)],
        [(U3[0] + 20, U3[1] - 22), (U3[0] + 20, 400), (536, 384), (536, U2[1] + 28)],      # U3 <-> U1 (via U2's side)
        [(VR1[0] - 20, VR1[1]), (760, VR1[1] + 60), (700, VR1[1] + 60), (684, 360), (684, U2[1] + 28)],   # supply
    ],
    parts=parts,
    tape=[(760, 300, 64, 92, 0.0, 31)],
    on_tape=on_tape,
    wires=[
        ((XPOT[0] + 16, XPOT[1] - 8), (450, 40), (500, 30), (Y1[0] - 28, Y1[1]), (240, 200, 40)),       # XTAL pot -> Y1
        ((FC[0][0] - 8, FC[0][1]), (760, 100), (680, 110), (Y1[0] + 52, Y1[1] + 36), (236, 236, 236)),  # contact -> cap
        ((U3[0] + 56, U3[1] + 10), (650, 530), (470, 530), (U3[0] - 40, U3[1] + 22), (60, 160, 236)),  # LOOPBACK out -> in
        ((U2[0] - 60, U2[1] + 28), (560, 360), (500, 340), (NOISE[0] + 23, NOISE[1]), (230, 120, 200)),  # BIT ROT
    ],
    leads=[((U2[0] + 40, U2[1] + 28), CLIP, 90, 180, (220, 40, 40), 60)],   # GHOST: the lifted address pin
    glue=[(Y1[0] + 6, Y1[1] - 22, 16, 10)],
    kapton=[(U1[0] + 90, U1[1] - 46, 34, 14, 12, 21)],
    sticker=(860, 590),
    notes=[
        (346, 18, "slow the clock", 19, -3),
        (700, 18, "touch Y1", 19, 3),
        (360, 290, "rotten bits", 19, -2),
        (636, 404, "lift pin 23", 18, 4),
        (632, 488, "out -> in", 19, -3),
        (764, 166, "starve", 20, 6),
        (764, 188, "the 3V3", 20, 6),
        (806, 236, "cut", 18, -4),
        (700, 590, "flip it", 20, -5),
    ],
    arrows=[[(760, 604), (840, 600), (900, 576)]],
    skulls=[(916, 420, 10)],
    stars=[(356, 340), (930, 470)],
    tag=(744, 112),
    legend=(380, 548),
)
