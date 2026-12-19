#!/usr/bin/env python3
"""Writes the touch-screen skin of Minicosm for standalone MPC, and offline previews of every page.

    python tools/make_skin.py <build/params.json> <skins dir> [--preview <dir>] [--screenshot <png>]

One layout, written once here, produces everything:

    <skins dir>/TUI.json        the five pages (PEDAL, EFFECT, SHIFT, LOOPER, BENT) and every control on them
    <skins dir>/Q-Links.json    which parameter each Q-Link knob drives on each page
    <skins dir>/*.png           the artwork, drawn by tools/face_art.py (no image files are kept in the project),
                                plus the BENT board drawn by tools/bent_board.py
    <preview dir>/*.png         each page at default settings: "<page>.png" with its Q-Link frames, "<page> (clean).png"
                                without (not shipped)

The look (1.3.0): the same face as a 3D object (handbook pedal-3d-process.md and desk-and-margins.md). PEDAL is a
path-traced plate of our own model of the box (tools/render_pedal.py, Blender; the print is tools/face_paint.py,
positions tools/face_geom.py, results checked in under tools/chassis/) on a butcher-block desk. The live parts on the
pedal are cut from a second render with every lamp lit; the knob notches turn in the plate's own perspective. Beside
it the matte-black deck of ours holds the Q-Link columns, and under it the read-out of what the pedal hides under
SHIFT. EFFECT, SHIFT and LOOPER are the same hardware seen closer (tools/face_art.py, with the rendered knob); BENT is the family's circuit-bent board (tools/bent_board.py, MoodRing's copy is the master;
tools/bent_spec.py: coral mask, snow globe, REV GC-25).

Q-Links: every page in vertical columns of four (the house direction).
Choice lists open the knob overlay (turn to pick), never the MenuOverlay, which the MPC draws blank.
"""

import argparse
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
sys.path.insert(0, HERE)
from gen_ui import Obj  # noqa: E402  (the BENT page's pieces come from gen_ui helpers)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face_art as fa  # noqa: E402
import face_geom as G    # noqa: E402
import gc_mark           # noqa: E402
import numpy as np       # noqa: E402
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402
from scipy import ndimage  # noqa: E402

CHASSIS = os.path.join(HERE, "chassis")

BG = "ff14161a"          # behind the panels
FOCUS = "ffffffff"       # focus ring
VALUE = "ff5f6066"       # live values on the white face: the grey of the pedal's second legends
VALUE_LCD = "ffa6e6fa"   # live values in the read-out box
VALUE_BAR = "ffffffff"   # live text on a cyan bar


# --------------------------------------------------------------------------------------------
# JSON writing. The MPC reads keys in order and some objects carry two "version" keys, so the
# file is written by hand rather than with json.dump.
# --------------------------------------------------------------------------------------------

class Pairs(list):
    """An object written from (key, value) pairs, so a key can appear twice."""


def emit(obj, indent=0):
    pad, pad2 = " " * indent, " " * (indent + 1)
    if isinstance(obj, (Pairs, Obj)):
        items = list(obj)
    elif isinstance(obj, dict):
        items = list(obj.items())
    elif isinstance(obj, (list, tuple)):
        if not obj:
            return "[]"
        return "[\n" + ",\n".join(pad2 + emit(v, indent + 1) for v in obj) + "\n" + pad + "]"
    elif isinstance(obj, bool):
        return "true" if obj else "false"
    elif isinstance(obj, (int, float)):
        return repr(obj)
    else:
        return json.dumps(obj, ensure_ascii=False)
    if not items:
        return "{}"
    return "{\n" + ",\n".join(pad2 + json.dumps(k) + ": " + emit(v, indent + 1) for k, v in items) + "\n" + pad + "}"


def rect_str(r):
    return " ".join("%g" % v for v in r)


def bounds(r, focus="No", invalid="Show", when="Always"):
    return {"version": 1, "acceptsHWFocus": focus, "showWhenDataModelInvalid": invalid,
            "whenVisible": when, "boundsType": "Absolute", "bounds": rect_str(r)}


def entry(name, kind, data, r, remap=(), **kw):
    return {"version": 2,
            "componentData": {"version": 1, "name": name, "type": kind, "data": data},
            "handle remapping": {"version": 1, "map": [{"key": k, "value": v} for k, v in remap]},
            "bounds": bounds(r, **kw)}


def component(actions, children, colour="00000000"):
    side = {"version": 1, "colour": colour, "image": ""}
    return {"version": 2, "actions": actions,
            "backgroundData": {"version": 1, "focussed": dict(side), "unfocussed": dict(side)},
            "ignoreMousePresses": False, "disableCoarseDataWheel": False, "componentsData": children}


def action(on, handler, extra=""):
    return {"version": 1, "onAction": on, "handler": handler, "handleName": "Data", "additionalData": extra}


def focus_ring(w, h):
    return entry("focus", "Focus", {"version": 1, "backgroundColour": "14ffffff", "outlineColour": FOCUS,
                                    "backgroundInset": 2.0, "outlineThickness": 1.5}, (0, 0, w, h), when="WhenFocussed")


def value_label(colour, height):
    return {"version": 1,
            "textStyle": {"version": 1, "font": {"version": 1, "name": "Titillium Web", "style": "SemiBold", "height": float(height)},
                          "colour": colour, "justification": "horizontallyCentred verticallyCentred", "case": "Original"},
            "type": "Value", "handleName": "Data"}


def button(on, off, handle="Data", button_id=1, group=1):
    return {"version": 2, "onImage": on, "offImage": off, "buttonId": button_id, "numButtonsInGroup": group,
            "handleName": handle, "gestureBehaviour": "Instant"}


def overlay(kind, data_pairs, colour=BG):
    lost = {"version": 1, "onAction": "Focus Lost", "handler": "Focus Lost", "handleName": "Focus Lost", "additionalData": ""}
    data = Pairs([("version", data_pairs[0]), ("version", 1), ("actions", [lost])] + data_pairs[1:])
    comp = component([], [entry("overlay", kind, data, (0, 0, 1280, 800))], colour)
    comp["ignoreMousePresses"] = True
    return comp


# --------------------------------------------------------------------------------------------
# Controls. Every control that is on a Q-Link sits in a cell that also holds its printed name
# and its live value, so a Q-Link group's highlight is simply the box around its cells.
# --------------------------------------------------------------------------------------------

KNOBS = {
    #        film strip        D    frames  label px  value px  ticks r0, r1
    "big":   ("knob92.png",    92,  101,    17.0,     22,       (52.5, 60.5)),
    "small": ("knob84.png",    84,  101,    16.0,     22,       (48.0, 55.5)),
}
MARGIN = 6      # gap between a Q-Link group's cells and its highlight rectangle


def touch_actions(overlay_name="knob overlay", double_click=True, qlink=True):
    acts = [action("Mouse Down", "Q-Link")] if qlink else []
    if double_click:
        acts.append(action("Double Click", "Show Overlay", overlay_name))
    if qlink:
        acts.append(action("Enter Pressed", "Show Overlay", overlay_name))
    return acts


class Skin:
    def __init__(self, params):
        self.params = params["params"]
        self.index = {p["name"]: p["index"] for p in self.params}
        self.images = {}
        self.defs = {}

    def p(self, name):
        return self.params[self.index[name]]

    def image(self, file, draw):
        """An image of the skin, drawn once (draw() returns a PIL image)."""
        if file not in self.images:
            self.images[file] = draw()
        return file

    def define(self, name, build):
        if name not in self.defs:
            self.defs[name] = build()
        return name

    def definitions(self):
        defs = [{"key": k, "value": v} for k, v in self.defs.items()]
        defs.append({"key": "knob overlay", "value": overlay("KnobOverlay", [
            2, ("overlayType", "Knob With Header"), ("scaleType", "Linear"), ("polarityType", "Unipolar"),
            ("showMinusSign", True), ("handleName", "Data")])})
        return defs


def slug(text):
    return "".join(ch if ch.isalnum() else "_" for ch in text.lower()).strip("_")


class Page:
    def __init__(self, skin, background):
        self.skin = skin
        self.background = background
        self.entries = [entry("background", "Image", {"version": 2, "imageType": "Regular", "colour": "0", "image": background},
                              (0, 0, 1280, 628))]
        self.art = []           # what is printed / built on the background: functions of a face_art.Canvas, in order
        self.mock = []          # what the preview lays over it
        self.cells = {}
        self.compose = None
        self.margin = MARGIN

    def bake(self, fn):
        self.art.append(fn)

    def text(self, x, y, s, size, colour=fa.INK, anchor="mm", wght=800, track=0.25):
        self.bake(lambda cv: cv.text(x, y, s, size, colour, anchor, wght, track))

    def group_rect(self, names):
        rects = [self.cells[n] for n in names if n]
        x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
        x1, y1 = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
        m = self.margin
        return [x0 - m, y0 - m, x1 - x0 + 2 * m, y1 - y0 + 2 * m]

    def handle(self, name):
        return "Parameter %d" % self.skin.index[name]

    def _place(self, name, comp, cell, mapped=True):
        if mapped:
            self.cells[name] = list(cell)
        self.entries.append(entry(name, comp, {"version": 1, "handleName": "Data"}, cell,
                                  [("Data", self.handle(name))], focus="Yes" if mapped else "No", invalid="Hide"))

    def default_index(self, name):
        par = self.skin.p(name)
        n = len(par["choices"]) if par["kind"] == "choice" else 2
        return round(par["default"] * (n - 1))

    def _mock_sprite(self, file, r, frames=1, frame=0):
        self.mock.append(dict(sprite=file, frames=frames, frame=frame, r=list(r)))

    def _mock_text(self, name, r, size, colour):
        self.mock.append(dict(text=self.skin.p(name)["display"], r=list(r), size=size, colour=colour))

    # ---- a film-strip knob: ticks round it, its printed name under it, its live value where the pedal prints
    #      the grey second legend
    def knob(self, name, label, cx, cy, style="big", cellw=92, sub="", stops=None, deco="", mapped=True):
        strip, D, frames, lsize, vsize, (r0, r1) = KNOBS[style]
        par = self.skin.p(name)
        self.skin.image(strip, lambda: fa.knob_strip(D, frames))
        top = int(round(r1 + 2))
        ly = cy + r1 + 3 + lsize * 0.5                      # label centre
        vy = ly + lsize * 0.5 + (17 if sub else 2)          # value top
        vh = vsize + 4
        cell = (cx - cellw / 2, cy - top, cellw, top + (vy + vh - cy) + 2)
        kx, ky = (cellw - D) / 2, top - D / 2
        vr = (0, vy - cell[1], cellw, vh)

        def build():
            knob = {"version": 2, "knobType": "FilmStrip", "filmStrip": strip, "numFrames": frames, "invert": False, "handleName": "Data"}
            return component(touch_actions(qlink=mapped),
                             [focus_ring(cell[2], cell[3]), entry("knob", "Knob", knob, (kx, ky, D, D)),
                              entry("value", "Label", value_label(VALUE, vsize), vr)])

        self._place(name, self.skin.define("knob_%s_%dx%d_%d_%d" % (style, cell[2], cell[3], 1 if sub else 0, 1 if mapped else 0), build),
                    cell, mapped)

        def art(cv):
            cv.shadow(cx, cy, D / 2 - 1, 0.44, D * 0.095, D * 0.05, D * 0.105)
            if stops:
                cv.stops(cx, cy, r1 + 6, stops, 12.5, 150.0, r0, r1)
            else:
                steps = len(par["choices"]) if par["kind"] == "choice" else 21
                cv.ticks(cx, cy, r0, r1, steps)
            if deco == "shape":
                cv.waves(cx, cy, r1 + 9, 10.0)
            cv.text(cx, ly, label, lsize)
            if sub:
                cv.text(cx, ly + lsize * 0.5 + 8.5, sub, 12.5, fa.GREY, "mm", 700, 0.5)
        self.bake(art)
        self._mock_sprite(strip, (cell[0] + kx, cell[1] + ky, D, D), frames, round(par["default"] * (frames - 1)))
        self._mock_text(name, (cell[0], vy, cellw, vh), vsize, VALUE)

    # ---- the selector knob (no pointer on the pedal; ours carries a dot)
    def encoder(self, name, cx, cy, D, mapped=True, value_rect=None, pad=6):
        par = self.skin.p(name)
        n = len(par["choices"])
        strip = self.skin.image("encoder%d.png" % D, lambda: fa.knob_strip(D, n, 150.0, dot=True))
        cell = [cx - D / 2 - pad, cy - D / 2 - pad, D + 2 * pad, D + 2 * pad]
        kids = [entry("knob", "Knob", {"version": 2, "knobType": "FilmStrip", "filmStrip": strip, "numFrames": n, "invert": False,
                                        "handleName": "Data"}, (pad, pad, D, D))]
        if value_rect:      # the live effect name on its cyan bar, inside the cell
            cell[3] = value_rect[1] + value_rect[3] - cell[1] + pad
            kids.append(entry("value", "Label", value_label(VALUE_BAR, value_rect[4]),
                              (value_rect[0] - cell[0], value_rect[1] - cell[1], value_rect[2], value_rect[3])))
            self._mock_text(name, value_rect[:4], value_rect[4], VALUE_BAR)

        def build():
            return component(touch_actions(qlink=mapped), [focus_ring(cell[2], cell[3])] + kids)

        self._place(name, self.skin.define("encoder%d_%d_%d" % (D, cell[3], 1 if mapped else 0), build), cell, mapped)
        self.bake(lambda cv: cv.shadow(cx, cy, D / 2 - 1, 0.46, D * 0.095, D * 0.05, D * 0.105))
        self._mock_sprite(strip, (cx - D / 2, cy - D / 2, D, D), n, self.default_index(name))

    # ---- a choice shown by lamps: one film strip that draws every state, clear buttons over it to tap a choice
    def radio(self, name, cell, strip, frame, at, hot):
        """strip: image file with one frame per choice; frame = (w, h) of a frame; at = its place in the cell;
        hot = one rectangle per choice (page coordinates) that picks it when tapped."""
        x, y, w, h = cell
        n = len(hot)

        def build():
            lever = {"version": 3, "knobType": "FilmStrip", "filmStrip": strip, "numFrames": n, "invert": False,
                     "dragOrientation": "Horizontal", "handleName": "Data"}
            return component(touch_actions(), [focus_ring(w, h), entry("lamps", "Knob", lever, (at[0], at[1], frame[0], frame[1]))])

        self._place(name, self.skin.define("radio_%s_%dx%d" % (slug(strip), w, h), build), cell)
        self._mock_sprite(strip, (x + at[0], y + at[1], frame[0], frame[1]), n, self.default_index(name))
        for i, r in enumerate(hot):
            clr = self.skin.image("clear_%dx%d.png" % (r[2], r[3]), lambda r=r: fa.clear(r[2], r[3]))
            self.entries.append(entry("%s %d" % (name, i), "Button", button(clr, clr, self.handle(name), i, n), r))

    def led_list(self, name, label, cell, names, cols=None, size=14.0, row_h=48, label_size=15.5):
        """A setting as the pedal prints its lists: its name, then a lamp for each choice."""
        x, y, w, h = cell
        par = self.skin.p(name)
        n = len(names)
        assert n == (len(par["choices"]) if par["kind"] == "choice" else 2), name
        cols = cols or n
        rows = -(-n // cols)
        fw, fh = int(w - 8), row_h * rows
        strip = self.skin.image("list_%s_%dx%d_%d.png" % (slug(name), fw, fh, cols),
                                lambda: fa.led_radio_strip(fw, fh, names, cols, size=size))
        top = 26
        cw = fw // cols
        hot = [(x + 4 + (i % cols) * cw, y + top + (i // cols) * row_h, cw, row_h) for i in range(n)]
        self.radio(name, cell, strip, (fw, fh), (4, top), hot)
        self.text(x + 10, y + 14, label, label_size, anchor="lm")

    def bars(self, name, cx, cy, k=1.35, label=""):
        """The four bar lights: they show the variation, and a tap on one picks it."""
        pitch = 50
        gap = pitch - 19 * k
        w, h = 4 * pitch + 8, int(round(64 * k))
        strip = self.skin.image("bars_%d.png" % w, lambda: _strip([fa.bars(w, h, i, False, k, gap) for i in range(4)]))
        cell = (cx - w / 2, cy - h / 2, w, h + (26 if label else 0))
        if label:
            self.text(cx, cy + h / 2 + 11, label, 16.0)
        hot = [(int(cx - 2 * pitch + i * pitch), int(cy - h / 2), pitch, h) for i in range(4)]
        self.radio(name, cell, strip, (w, h), (0, 0), hot)

    def time_mode(self, name, cx, cy, d=31.0, w=120, h=56, by=18, label_size=12.5):
        """SUBDIV and TEMPO: the pedal's two lit buttons."""
        strip = self.skin.image("timemode_%d.png" % w, lambda: fa.time_mode_strip(w, h, d, by))
        cell = (cx - w / 2, cy - by, w, h)
        hot = [(int(cx - w / 2), int(cy - by), w // 2, h), (int(cx), int(cy - by), w // 2, h)]
        self.radio(name, cell, strip, (w, h), (0, 0), hot)
        self.text(cx - w / 4, cy + d / 2 + 4 + label_size / 2, "SUBDIV", label_size, track=0.1)
        self.text(cx + w / 4, cy + d / 2 + 4 + label_size / 2, "TEMPO", label_size, track=0.1)

        def art(cv):
            cv.shadow(cx - w / 4, cy, d / 2, 0.30, 3.0, 2.0, 3.0)
            cv.shadow(cx + w / 4, cy, d / 2, 0.30, 3.0, 2.0, 3.0)
        self.bake(art)

    # ---- on / off things
    def toggle(self, name, cell, on, off, size, at):
        """A lamp or switch on a Q-Link: its cell holds the two-state picture."""
        x, y, w, h = cell
        par = self.skin.p(name)

        def build():
            return component(touch_actions(double_click=False),
                             [focus_ring(w, h), entry("button", "Button", button(on, off), (at[0], at[1], size[0], size[1]))])

        self._place(name, self.skin.define("tog_%s_%dx%d" % (slug(on), w, h), build), cell)
        self._mock_sprite(on if par["default"] >= 0.5 else off, (x + at[0], y + at[1], size[0], size[1]))

    def tap(self, name, r, on, off, index=None, group=1):
        """A touch-only button (not on this page's Q-Links): a plain two-picture button on the parameter."""
        par = self.skin.p(name)
        if index is None:
            self.entries.append(entry(name + " tap", "Button", button(on, off, self.handle(name), 1, 1), r))
            self._mock_sprite(on if par["default"] >= 0.5 else off, r)
        else:
            self.entries.append(entry("%s %d" % (name, index), "Button", button(on, off, self.handle(name), index, group), r))
            self._mock_sprite(on if index == self.default_index(name) else off, r)

    def led_pair(self, text, w, h, side="left", size=13.0, colour=fa.ORANGE, led_d=16.0):
        files = []
        for state in ("on", "off"):
            f = "row_%s_%s_%d_%s.png" % (slug(text), side, w, state)
            files.append(self.skin.image(f, lambda state=state: fa.led_row(w, h, text, state == "on", side, colour, size, led_d)))
        return files

    def button_pair(self, size, d, colour, ring=None):
        tag = "%d_%d_%s" % (size, int(d), "%02x%02x%02x" % tuple(colour))
        on = self.skin.image("btn_%s_on.png" % tag, lambda: fa.button(size, colour, True, d, ring))
        off = self.skin.image("btn_%s_off.png" % tag, lambda: fa.button(size, colour, False, d, ring))
        return on, off

    def foot_pair(self, size, d, ring):
        if ring:
            on = self.skin.image("foot%d_ring_on.png" % size, lambda: fa.footswitch(size, True, d))
            off = self.skin.image("foot%d_ring_off.png" % size, lambda: fa.footswitch(size, False, d))
            return on, off
        f = self.skin.image("foot%d.png" % size, lambda: fa.footswitch(size, None, d))
        return f, f

    def display(self, name, r, size=18, colour=VALUE):
        """A read-out of a parameter's value (not touchable)."""
        self.entries.append(entry("%s display" % name, "Label", value_label(colour, size), r, [("Data", self.handle(name))], invalid="Hide"))
        self._mock_text(name, r, size, colour)


def _strip(frames):
    from PIL import Image
    w, h = frames[0].size
    out = Image.new("RGBA", (w, h * len(frames)), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        out.paste(f, (0, i * h))
    return out


# --------------------------------------------------------------------------------------------
# PEDAL: the 3D pedal on the desk, the read-out under it, our deck beside it
# --------------------------------------------------------------------------------------------
MARK_DECK = (214, 216, 220)
VALUE_DECK = "ffa6e6fa"
SS = 4
GAP = 22                # wood between the pedal and the deck
MARGIN_DESK = 26        # wood round the deck and the read-out


class Plate:
    """The rendered pedal (tools/chassis) and where things on its face landed on the screen."""

    def __init__(self):
        with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as fh:
            self.a = json.load(fh)
        self.off = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
        self.lit = Image.open(os.path.join(CHASSIS, "pedal_lit.png")).convert("RGBA")
        src = [(G.OX, G.OY), (G.OX + G.FW, G.OY), (G.OX + G.FW, G.OY + G.FH), (G.OX, G.OY + G.FH)]
        self.h = self._homography(src, self.a["plane"])
        self.h_up = self._homography(src, self.a["plane_up"])
        solid = np.where((np.asarray(self.off)[..., 3] > 200).any(axis=0))[0]
        self.left, self.right = int(solid.min()), int(solid.max())

    @staticmethod
    def _homography(src, dst):
        rows, rhs = [], []
        for (x, y), (u, v) in zip(src, dst):
            rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
            rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
            rhs += [u, v]
        h = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
        return np.append(h, 1.0).reshape(3, 3)

    def pt(self, x, y, up=True):
        """Face pixels -> screen (up: at lamp height, a little above the face)."""
        v = (self.h_up if up else self.h) @ np.array([x, y, 1.0])
        return float(v[0] / v[2]), float(v[1] / v[2])

    def scale(self, x, y):
        a, b = self.pt(x - 10, y), self.pt(x + 10, y)
        return math.hypot(b[0] - a[0], b[1] - a[1]) / 20.0

    def rect(self, x, y, w, h):
        """A rectangle of the face -> whole screen pixels."""
        pts = [self.pt(px, py, False) for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
        x0, x1 = int(round(min(p[0] for p in pts))), int(round(max(p[0] for p in pts)))
        y0, y1 = int(round(min(p[1] for p in pts))), int(round(max(p[1] for p in pts)))
        return (x0, y0, x1 - x0, y1 - y0)

    def cut(self, r, mask, halo=None):
        """The lit render inside `mask` (an array the size of screen rect r), over an optional halo (rgb, alpha)."""
        x, y, w, h = r
        lit = np.asarray(self.lit.crop((x, y, x + w, y + h)), np.float32).copy()
        lit[..., 3] *= mask
        top = Image.fromarray(np.clip(lit, 0, 255).astype(np.uint8), "RGBA")
        if halo is None:
            return top
        colour, ha = halo
        base = np.zeros((h, w, 4), np.float32)
        base[..., :3] = colour
        base[..., 3] = ha * 255.0
        out = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGBA")
        out.alpha_composite(top)
        return out

    def lamp(self, r, x, y, radius, colour, halo=0.55, reach=1.7):
        """A round lamp at face (x, y), radius in face pixels, cut into screen rect r: the lens from the lit render
        and its glow on the enamel."""
        cx, cy = self.pt(x, y)
        rr = radius * self.scale(x, y)
        yy, xx = np.mgrid[0:r[3], 0:r[2]].astype(np.float32)
        d = np.hypot(xx + r[0] + 0.5 - cx, yy + r[1] + 0.5 - cy)
        mask = np.clip((rr * 1.45 - d) / (rr * 0.4), 0, 1)
        t = np.clip((d - rr) / (rr * reach), 0, 1)
        return self.cut(r, mask, (colour, halo * (1 - t) ** 2.0))

    def poly_mask(self, r, pts, blur=0.7):
        big = Image.new("L", (r[2] * SS, r[3] * SS), 0)
        ImageDraw.Draw(big).polygon([((px - r[0]) * SS, (py - r[1]) * SS) for px, py in pts], fill=255)
        m = big.resize((r[2], r[3]), Image.LANCZOS).filter(ImageFilter.GaussianBlur(blur))
        return np.asarray(m, np.float32) / 255.0


def blank(w, h):
    return Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))


def blurred(mask, radius):
    im = Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(im, np.float32) / 255.0


def pointer_frame(plate, anchor, ox, oy, size, ang, dot=False):
    """A knob's notch (or the selector's dot) on the rendered cap, in the plate's perspective. ang: radians,
    clockwise from 12 o'clock."""
    a = plate.a["knobs"][anchor]
    c = np.array(a["c"])
    ex, ey = np.array(a["ex"]) - c, np.array(a["ey"]) - c

    def p(rho):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang))
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    im = blank(size * SS, size * SS)
    d = ImageDraw.Draw(im)
    if dot:
        x, y = p(0.55)
        k = math.hypot(*ex) * 0.11 * SS
        d.ellipse([x - k, y - k, x + k, y + k], fill=fa.INK + (255,))
    else:
        w = 3.0 * SS
        line = [p(0.44), p(0.92)]
        d.line(line, fill=fa.INK + (255,), width=int(w))
        for x, y in line:
            d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=fa.INK + (255,))
    return im.resize((size, size), Image.LANCZOS)


def face_strip(pg, par, key, file, frames, cell, at, size, extra=(), frame=None):
    """A live film strip on the pedal for parameter `par`, not on a Q-Link (the deck holds those): touch or drag it,
    double tap for the picker. at = (x, y) of the picture on the screen; extra = further entries of the component."""
    x, y, w, h = cell

    def build():
        knob = {"version": 2, "knobType": "FilmStrip", "filmStrip": file, "numFrames": frames, "invert": False, "handleName": "Data"}
        return component(touch_actions(qlink=False),
                         [focus_ring(w, h), entry("knob", "Knob", knob, (at[0] - x, at[1] - y, size[0], size[1]))] + list(extra))

    pg._place(par, pg.skin.define(key, build), cell, False)
    if frame is None:
        frame = int(round(pg.skin.p(par)["default"] * (frames - 1)))
    pg._mock_sprite(file, (at[0], at[1], size[0], size[1]), frames, frame)


def face_knob(pg, plate, par, frames, angles, cell, ring=None, dot=False):
    """A rendered knob's live notch. ring = per-frame pictures under the notch (TIME's segments)."""
    a = plate.a["knobs"][par]
    c = a["c"]
    radius = math.hypot(a["ex"][0] - c[0], a["ex"][1] - c[1])
    # the selector's dot stays well inside the cap, so its picture can be smaller (it must not reach FWD/REV above)
    size = ring[0].width if ring else (max(48, int(1.4 * radius) + 2) if dot else int(2 * radius) + 8)
    ox, oy = int(round(c[0] - size / 2)), int(round(c[1] - size / 2))
    file = "face_%s.png" % slug(par)

    def draw():
        out = []
        for i in range(frames):
            fr = ring[i].copy() if ring else blank(size, size)
            fr.alpha_composite(pointer_frame(plate, par, ox, oy, size, math.radians(angles[i]), dot))
            out.append(fr)
        return _strip(out)

    pg.skin.image(file, draw)
    face_strip(pg, par, "face_%s" % slug(par), file, frames, cell, (ox, oy), (size, size))


def face_button(pg, plate, par, r, on, tag, index=None, group=1):
    """A tap area on the pedal: clear when off, `on` (a picture the size of the area) when the lamp is lit."""
    off = pg.skin.image("clear_%dx%d.png" % (r[2], r[3]), lambda: blank(r[2], r[3]))
    pic = off if on is None else pg.skin.image("lamp_%s.png" % tag, lambda: on)
    pg.tap(par, r, pic, off, index, group)


def face_parts(pg, plate):
    skin = pg.skin
    # ---- the knobs: notches in the plate's perspective
    for par in ("Activity", "Shape", "Repeats", "Filter", "Space", "Mix", "Loop Level"):
        x, y = G.KNOBS[par][:2]
        face_knob(pg, plate, par, 101, [-150 + 3.0 * i for i in range(101)], plate.rect(x - 48, y - 46, 96, 94))

    # TIME: its notch and the lit segments of the chosen value
    tx, ty = G.KNOBS["Time"][:2]
    c = plate.a["knobs"]["Time"]["c"]
    size = int(2 * (G.SEG_R1 + 12) * plate.scale(tx, ty))
    box = (int(round(c[0] - size / 2)), int(round(c[1] - size / 2)), size, size)
    ring = []
    for k in range(6):
        a0 = G.TIME_SPAN[0] + k * 46.0
        degs = [a0 + 46.0 * j / 12 for j in range(13)]
        pts = []
        for radius, order in ((G.SEG_R1 + 1.2, degs), (G.SEG_R0 - 1.2, degs[::-1])):
            for deg in order:
                t = math.radians(deg)
                pts.append(plate.pt(tx + radius * math.sin(t), ty - radius * math.cos(t)))
        mask = plate.poly_mask(box, pts)
        ring.append(plate.cut(box, mask, ((40, 190, 250), np.clip(blurred(mask, 3.0) * 1.3, 0, 0.55))))
    face_knob(pg, plate, "Time", 6, G.TIME_ANGLES, plate.rect(tx - 56, ty - 58, 112, 118), ring=ring)

    # ---- the selector and the four lists: turn or drag either pair of lists, the lit LED follows
    names = skin.p("Effect")["choices"]
    n = len(names)
    face_knob(pg, plate, "Effect", n, [-150 + 300.0 * i / (n - 1) for i in range(n)],
              plate.rect(G.EX - 38, G.EY - 38, 76, 82), dot=True)
    bar = plate.rect(*G.USER_BAR)
    for side, idx, area in (("left", (0, 2), (536, 32, 140, 256)), ("right", (1, 3), (758, 32, 156, 264))):
        cell = plate.rect(*area)
        frames = []
        for f in range(n):
            fr = blank(cell[2], cell[3])
            for i in idx:
                for k, e in enumerate(G.LISTS[i][3]):
                    if names.index(e) == f:
                        x, y = G.list_led(i, k)
                        fr.alpha_composite(plate.lamp(cell, x, y, G.LED_R, fa.ORANGE))
            frames.append(fr)
        file = skin.image("lists_%s.png" % side, lambda: _strip(frames))
        extra = []
        if side == "right":
            extra.append(entry("value", "Label", value_label(VALUE_BAR, 22), (bar[0] - cell[0], bar[1] - cell[1], bar[2], bar[3])))
        face_strip(pg, "Effect", "face_lists_%s" % side, file, n, cell, (cell[0], cell[1]), (cell[2], cell[3]), extra,
                   pg.default_index("Effect"))
    pg._mock_text("Effect", bar, 22, VALUE_BAR)

    # ---- the four lights: the warm one is the chosen variation (drag it; the deck has four keys)
    cell = plate.rect(432, 394, 112, 66)
    frames = []
    for i in range(4):
        bx, by, bw, bh = G.bar_rect(i)
        pts = [plate.pt(px, py) for px, py in ((bx - 2, by - 2), (bx + bw + 2, by - 2), (bx + bw + 2, by + bh + 2), (bx - 2, by + bh + 2))]
        mask = plate.poly_mask(cell, pts, 0.8)
        frames.append(plate.cut(cell, mask, ((255, 200, 80), np.clip(blurred(mask, 5.0) * 1.2, 0, 0.55))))
    file = skin.image("face_bars.png", lambda: _strip(frames))
    face_strip(pg, "Variation", "face_bars", file, 4, cell, (cell[0], cell[1]), (cell[2], cell[3]), (), pg.default_index("Variation"))

    # ---- the round buttons
    def round_on(r, name):
        x, y, d, colour = G.BUTTONS[name]
        return plate.lamp(r, x, y, d / 2.0, colour, 0.50, 1.0)

    r = plate.rect(G.SYNC_C[0] - 33, G.SYNC_C[1] - 33, 66, 66)
    face_button(pg, plate, "Host Sync", r, round_on(r, "sync"), "sync")
    for i, name in enumerate(("subdiv", "tempo")):
        r = plate.rect(G.TMODE_X[i] - 33, G.TMODE_Y - 32, 66, 66)
        face_button(pg, plate, "Time Mode", r, round_on(r, name), name, i, 2)
    r = plate.rect(G.LOOP_X - 33, 316, 66, 66)
    face_button(pg, plate, "Phrase Looper", r, round_on(r, "looper"), "looper")
    r = plate.rect(G.LOOP_X - 33, 416, 66, 66)
    face_button(pg, plate, "Loop Reverse", r, round_on(r, "reverse"), "reverse")

    # ---- FWD/REV and the looper's four lamps
    def led_on(r, name):
        x, y, colour = G.LEDS[name]
        return plate.lamp(r, x, y, G.LED_R, colour)

    r = plate.rect(G.EX - 33, 49, 66, 68)
    face_button(pg, plate, "FWD/REV", r, led_on(r, "fwdrev"), "fwdrev")
    for par, x, w in (("Pre-FX", 546, 146), ("Looper Only", 546, 146), ("Burst", 762, 144), ("Quantize", 762, 144)):
        r = plate.rect(x, G.LEDS[par][1] - 33, w, 66)
        face_button(pg, plate, par, r, led_on(r, par), slug(par))

    # ---- the three footswitches; the centre one wears the ring of light while the effect is on
    r = plate.rect(G.FL - 50, G.FY - 46, 100, 96)
    face_button(pg, plate, "Tap", r, None, "tap")
    r = plate.rect(G.FC - 52, G.FY - 52, 104, 104)
    face_button(pg, plate, "Engage", r, plate.lamp(r, G.FC, G.FY, G.RING_R1, (120, 220, 255), 0.60, 0.28), "engage")
    hy = G.LEDS["hold"][1]
    r = plate.rect(G.FR - 58, hy - 14, 110, G.FY + 50 - (hy - 14))
    face_button(pg, plate, "Hold", r, led_on(r, "hold"), "hold")


# ---- the deck: matte black, ours ------------------------------------------------------------------------------------
READ_ROWS = [[("REVERB", "Reverb Time"), ("TEMPO", "Tempo"), ("MOD FREQ", "Mod Freq"), ("RESONANCE", "Resonance"),
              ("LOOP SPEED", "Loop Speed")],
             [("FADE TIME", "Fade Time"), ("OUTPUT", "Output"), ("MOD DEPTH", "Mod Depth"), ("FX VOLUME", "Effect Volume"),
              ("EXPRESSION", "Expression")]]


class Sheet:
    """Print on the deck: drawn at 3x over a 1280 x 628 layer."""
    S = 3

    def __init__(self):
        self.im = Image.new("RGBA", (1280 * self.S, 628 * self.S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, x, y, s, size, colour, anchor="mm", wght=800, track=0.6):
        fa.put_text(self.d, (x * self.S, y * self.S), s, fa.font(size * self.S, wght), tuple(colour) + (255,), anchor, track * self.S)

    def box(self, r, fill, radius=8, outline=None, width=1.0):
        x, y, w, h = r
        self.d.rounded_rectangle([x * self.S, y * self.S, (x + w) * self.S - 1, (y + h) * self.S - 1], radius=radius * self.S,
                                 fill=tuple(fill), outline=None if outline is None else tuple(outline),
                                 width=int(round(width * self.S)))

    def onto(self, base):
        base.alpha_composite(self.im.resize((1280, 628), Image.LANCZOS))


def rr_mask(r, radius):
    m = Image.new("L", (1280 * 2, 628 * 2), 0)
    x, y, w, h = r
    ImageDraw.Draw(m).rounded_rectangle([x * 2, y * 2, (x + w) * 2 - 1, (y + h) * 2 - 1], radius=radius * 2, fill=255)
    return m.resize((1280, 628), Image.LANCZOS)


def lay_sheet(base, r, seed=5, radius=14):
    """A sheet of matte black lying on the desk: a tight contact shadow and a wide soft one (the key light is up and
    to the left), a faint lit edge."""
    m = rr_mask(r, radius)
    for off, blur, alpha in (((7, 10), 13, 120), ((2, 3), 2.5, 155)):
        sh = Image.new("L", (1280, 628), 0)
        sh.paste(m, off)
        sh = sh.filter(ImageFilter.GaussianBlur(blur)).point(lambda v, a=alpha: v * a // 255)
        dark = Image.new("RGBA", (1280, 628), (18, 10, 4, 0))
        dark.putalpha(sh)
        base.alpha_composite(dark)
    rng = np.random.default_rng(seed)
    yy = np.linspace(0, 1, 628, dtype=np.float32)[:, None]
    grain = ndimage.gaussian_filter(rng.normal(0, 1, (628, 1280)).astype(np.float32), 0.6) * 1.6
    col = np.array(fa.NIGHT, np.float32)[None, None, :] * (1.10 - 0.22 * yy)[..., None] + grain[..., None]
    face = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    face.putalpha(m)
    base.alpha_composite(face)
    edge = Sheet()
    edge.box(r, (0, 0, 0, 0), radius, (255, 255, 255, 40), 1.4)
    edge.onto(base)


def slot(sheet, r):
    """The dark window a live value sits in."""
    x, y, w, h = r
    sheet.box((x, y, w, h), (96, 98, 104, 255), 7)
    sheet.box((x, y, w, h - 1.2), fa.GLASS + (255,), 7)


def key_img(w, h, word, lit, colour, size=13.0):
    """A deck key: a cap with its lamp over its word."""
    im = blank(w * SS, h * SS)
    d = ImageDraw.Draw(im)
    body = (228, 229, 226) if lit else (72, 74, 80)
    d.rounded_rectangle([SS, SS * 2, w * SS - SS, h * SS - SS], radius=9 * SS, fill=(8, 8, 10, 255))
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS * 4], radius=9 * SS, fill=body + (255,),
                        outline=(255, 255, 255, 60), width=SS)
    cx, cy = w * SS / 2, h * SS * 0.32
    r = 5.5 * SS
    if lit:
        for k in range(5, 0, -1):
            g = r * (1 + 0.3 * k)
            d.ellipse([cx - g, cy - g, cx + g, cy + g], outline=colour + (34,), width=int(r * 0.35))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(colour if lit else (32, 34, 38)) + (255,), outline=(20, 20, 24, 255), width=SS)
    fa.put_text(d, (cx, h * SS * 0.66), word, fa.font(size * SS, 800), (fa.INK if lit else (214, 216, 220)) + (255,), "mm", 0.3 * SS)
    return im.resize((w, h), Image.LANCZOS)


def deck_value(pg, name, r):
    pg._mock_text(name, r, 22, VALUE_DECK)


def deck_knob(pg, name, x, y, cw, ch):
    strip = pg.skin.image("knob70.png", lambda: fa.knob_strip(70, 101))
    par = pg.skin.p(name)

    def build():
        knob = {"version": 2, "knobType": "FilmStrip", "filmStrip": strip, "numFrames": 101, "invert": False, "handleName": "Data"}
        return component(touch_actions(), [focus_ring(cw, ch), entry("knob", "Knob", knob, ((cw - 70) // 2, 23, 70, 70)),
                                           entry("value", "Label", value_label(VALUE_DECK, 22), (2, 97, cw - 4, 30))])

    pg._place(name, pg.skin.define("deck_knob", build), (x, y, cw, ch))
    pg._mock_sprite(strip, (x + (cw - 70) // 2, y + 23, 70, 70), 101, round(par["default"] * 100))
    deck_value(pg, name, (x + 2, y + 97, cw - 4, 30))


def deck_time(pg, x, y, cw, ch):
    D, C = 46, 84
    strip = pg.skin.image("knob_time.png", lambda: fa.time_strip(D, C))
    kx = (cw - C) // 2

    def build():
        knob = {"version": 2, "knobType": "FilmStrip", "filmStrip": strip, "numFrames": 6, "invert": False, "handleName": "Data"}
        return component(touch_actions(), [focus_ring(cw, ch), entry("knob", "Knob", knob, (kx, 18, C, C)),
                                           entry("value", "Label", value_label(VALUE_DECK, 22), (2, 99, cw - 4, 28))])

    pg._place("Time", pg.skin.define("deck_time", build), (x, y, cw, ch))
    pg._mock_sprite(strip, (x + kx, y + 18, C, C), 6, pg.default_index("Time"))
    deck_value(pg, "Time", (x + 2, y + 99, cw - 4, 28))


def deck_switch(pg, name, x, y, cw, ch, colour):
    w, h = 96, 66
    on = pg.skin.image("deck_%s_on.png" % slug(name), lambda: key_img(w, h, "ON", True, colour, 17.0))
    off = pg.skin.image("deck_%s_off.png" % slug(name), lambda: key_img(w, h, "OFF", False, colour, 17.0))
    pg.toggle(name, (x, y, cw, ch), on, off, (w, h), ((cw - w) // 2, 34))


def deck_time_mode(pg, x, y, cw, ch):
    w, h = 108, 66

    def frame(k):
        im = blank(w, h)
        im.alpha_composite(key_img(52, h, "SUBDIV", k == 0, fa.ORANGE, 12.0), (1, 0))
        im.alpha_composite(key_img(52, h, "TEMPO", k == 1, fa.CYAN, 12.0), (55, 0))
        return im

    strip = pg.skin.image("deck_timemode.png", lambda: _strip([frame(0), frame(1)]))
    top = 36
    pg.radio("Time Mode", (x, y, cw, ch), strip, (w, h), (0, top), [(x + i * 54, y + top, 54, h) for i in range(2)])


def deck_variation(pg, x, y, cw, ch):
    w, h = 108, 104

    def frame(k):
        im = blank(w, h)
        for i, letter in enumerate("ABCD"):
            im.alpha_composite(key_img(52, 50, letter, k == i, (255, 196, 70), 17.0), (1 + (i % 2) * 54, (i // 2) * 53))
        return im

    strip = pg.skin.image("deck_variation.png", lambda: _strip([frame(i) for i in range(4)]))
    top = 24
    pg.radio("Variation", (x, y, cw, ch), strip, (w, h), (0, top),
             [(x + (i % 2) * 54, y + top + (i // 2) * 53, 54, 52) for i in range(4)])


def pedal_page(skin):
    pg = Page(skin, "bg_pedal.png")
    pg.margin = 5
    plate = Plate()
    face_parts(pg, plate)

    # ---- where the deck and the read-out lie, hung off the plate
    px = plate.right + GAP
    deck = (px, MARGIN_DESK, 1280 - MARGIN_DESK - px, 628 - 2 * MARGIN_DESK)
    cw, ch, pitch_x, pitch_y = 108, 130, 119, 134
    x0 = px + (deck[2] - (3 * pitch_x + cw)) // 2
    cx = [x0 + i * pitch_x for i in range(4)]
    cy = [MARGIN_DESK + 36 + i * pitch_y for i in range(4)]
    bottom = int(math.ceil(max(plate.pt(x, G.OY + G.FH, False)[1] for x in (G.OX, G.OX + G.FW))))
    end = 628 - MARGIN_DESK
    top = max(end - 96, bottom + 8)
    read = (plate.left + 2, top, plate.right - plate.left - 4, end - top)

    sheet = Sheet()
    print_ink = (222, 224, 228)
    soft = (146, 149, 156)
    sheet.text(deck[0] + deck[2] / 2, MARGIN_DESK + 19, "CONTROL DECK  \u2022  OURS, NOT ON THE PEDAL", 13.0, soft, "mm", 800, 1.2)

    def name_at(c, r, text):
        sheet.text(cx[c] + cw / 2, cy[r] + 12, text, 15.0, print_ink, "mm", 800, 0.7)

    # column 1
    deck_knob(pg, "Activity", cx[0], cy[0], cw, ch)
    name_at(0, 0, "ACTIVITY")
    slot(sheet, (cx[0] + 2, cy[0] + 97, cw - 4, 30))
    deck_time(pg, cx[0], cy[1], cw, ch)
    name_at(0, 1, "TIME")
    slot(sheet, (cx[0] + 2, cy[1] + 99, cw - 4, 28))
    deck_switch(pg, "Host Sync", cx[0], cy[2], cw, ch, fa.RED)
    name_at(0, 2, "MPC SYNC")
    deck_time_mode(pg, cx[0], cy[3], cw, ch)
    name_at(0, 3, "TIME MODE")
    # columns 2 and 3
    for c, names in ((1, ("Shape", "Repeats")), (2, ("Filter", "Space"))):
        for r, name in enumerate(names):
            deck_knob(pg, name, cx[c], cy[r], cw, ch)
            name_at(c, r, name.upper())
            slot(sheet, (cx[c] + 2, cy[r] + 97, cw - 4, 30))
    # column 4
    for r, name in enumerate(("Mix", "Loop Level")):
        deck_knob(pg, name, cx[3], cy[r], cw, ch)
        name_at(3, r, name.upper())
        slot(sheet, (cx[3] + 2, cy[r] + 97, cw - 4, 30))
    deck_variation(pg, cx[3], cy[2], cw, ch)
    name_at(3, 2, "VARIATION")
    deck_switch(pg, "Engage", cx[3], cy[3], cw, ch, (90, 214, 255))
    name_at(3, 3, "EFFECT ON")

    # ---- the nameplate under the two short columns, outside the Q-Link frames
    mid = (cx[1] + cx[2] + cw) / 2
    ny = cy[2] + 36
    sheet.text(mid, ny + 46, "MINICOSM", 30.0, (236, 237, 240), "mm", 900, 2.0)
    sheet.text(mid, ny + 74, "GRANULAR LOOPER  \u2022  GLITCH", 11.5, soft, "mm", 700, 0.8)
    s = sheet.S
    sheet.d.line([(mid - 84) * s, (ny + 94) * s, (mid + 84) * s, (ny + 94) * s], fill=(96, 98, 104, 255), width=s)
    for i in range(5):
        x, y = mid + (i - 2) * 18, ny + 114
        sheet.d.ellipse([(x - 4) * s, (y - 4) * s, (x + 4) * s, (y + 4) * s], fill=fa.STRIPES[i] + (255,))
    sheet.text(mid, ny + 144, "THE PEDAL'S OWN PARTS", 11.5, soft, "mm", 700, 0.8)
    sheet.text(mid, ny + 160, "ANSWER A FINGER TOO", 11.5, soft, "mm", 700, 0.8)

    # ---- the read-out under the pedal: what SHIFT hides
    rx, ry, rw, rh = read
    glass = (rx + 34, ry + 5, rw - 40, rh - 10)
    rows = (rh - 14) / 2.0
    widths = [1.34, 1.0, 1.0, 1.0, 1.0]
    unit = (glass[2] - 12) / sum(widths)
    xs = [glass[0] + 6 + unit * sum(widths[:i]) for i in range(5)]
    reads = Sheet()
    reads.box(glass, fa.GLASS + (255,), 8, (84, 88, 96, 255), 1.0)
    for r, row in enumerate(READ_ROWS):
        for i, (cap, par) in enumerate(row):
            x, w = xs[i], unit * widths[i]
            y = ry + 7 + r * rows
            reads.text(x + w / 2, y + 8, cap, 12.5, (112, 172, 192), "mm", 800, 0.9)
            pg.display(par, (int(x), int(y + 14), int(w), int(rows - 14)), 22, VALUE_DECK)
    stack = Image.new("RGBA", (int(rh) * 3, 30 * 3), (0, 0, 0, 0))
    fa.put_text(ImageDraw.Draw(stack), (stack.width / 2, stack.height / 2), "UNDER SHIFT", fa.font(12.0 * 3, 800),
                fa.LCD + (255,), "mm", 1.0 * 3)
    reads.im.alpha_composite(stack.rotate(90, expand=True), (int((rx + 3) * 3), int(ry * 3)))

    def compose():
        base = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
        lay_sheet(base, deck, 5)
        lay_sheet(base, read, 9, 10)
        sheet.onto(base)
        gc_mark.stamp(base, int(mid - 62), int(cy[2] - 2), 124, MARK_DECK)      # the maker's mark on the nameplate
        reads.onto(base)
        base.alpha_composite(plate.off)          # last: the pedal's shadow lies on the desk and across the sheets
        return base

    pg.compose = compose
    pg.q = [["Activity", "Time", "Host Sync", "Time Mode"], ["Shape", "Repeats", None, None],
            ["Filter", "Space", None, None], ["Mix", "Loop Level", "Variation", "Engage"]]
    pg.groups = [pg.group_rect(g) for g in pg.q]
    return pg


# --------------------------------------------------------------------------------------------
# The closer pages: the same hardware on the same white enamel, filling the screen
# --------------------------------------------------------------------------------------------

PANEL = (10, 6, 1260, 616)


def effect_page(skin):
    pg = Page(skin, "bg_effect.png")
    pg.bake(lambda cv: cv.box(PANEL))
    EX, EY, ED = 640, 262, 150
    names = skin.p("Effect")["choices"]
    lists = [("MICRO LOOP", (236, 40, 302, 196), "left", ["Mosaic", "Seq", "Glide"]),
             ("GRANULES", (742, 40, 302, 196), "right", ["Haze", "Tunnel", "Strum"]),
             ("GLITCH", (236, 288, 302, 196), "left", ["Blocks", "Interrupt", "Arp"]),
             ("MULTIDELAY", (742, 288, 302, 142), "right", ["Pattern", "Warp"])]
    for title, r, side, fx in lists:
        pg.bake(lambda cv, title=title, r=r, side=side: cv.frame(r, title, side, 19.0, 13.0, notch=(EX, EY, 126), width=1.8))
        for k, e in enumerate(fx):
            w = 250
            on, off = pg.led_pair(e.upper(), w, 48, side, size=21.0, led_d=23.0)
            x = r[0] + 14 if side == "left" else r[0] + r[2] - 14 - w
            pg.tap("Effect", (x, r[1] + 30 + k * 54, w, 48), on, off, names.index(e), len(names))

    # the selector column: direction, the knob with the live name on its bar, the four lights
    on, off = [skin.image("fwdrev_big_%s.png" % s, lambda s=s: fa.led(64, 50, 32, 25, fa.ORANGE, s == "on", 23.0)) for s in ("on", "off")]
    pg.display("FWD/REV", (562, 86, 156, 26), 22)          # before the button, so it takes no taps from it
    pg.toggle("FWD/REV", (562, 18, 156, 96), on, off, (64, 50), (46, 24))
    bar = (562, 360, 156, 34)
    pg.encoder("Effect", EX, EY, ED, value_rect=(bar[0] + 6, bar[1], bar[2] - 12, bar[3], 22), pad=3)
    pg.bars("Variation", EX, 456, 1.35, "VARIATION")

    def middle(cv):
        cv.text(EX, 36, "FWD/REV", 14.0, fa.GREY, "mm", 700, 0.5)
        cv.pill(bar)
        cv.text(EX, 556, "TURN, OR TAP A NAME OR A LIGHT", 12.5, fa.GREY, "mm", 700, 0.5)
    pg.bake(middle)

    # left: the expression pedal and the output; right: tempo
    pg.knob("Exp Target", "EXP TARGET", 122, 96, "small", 196)
    pg.knob("Expression", "EXPRESSION", 122, 282, "small", 196)
    pg.knob("Output", "OUTPUT", 122, 468, "small", 196)
    pg.knob("Tempo", "TEMPO", 1158, 96, "small", 196)
    pg.time_mode("Time Mode", 1158, 284, 40.0, 180, 86, 40, 15.5)
    on, off = pg.button_pair(84, 46, fa.RED)
    pg.toggle("Host Sync", (1088, 372, 140, 150), on, off, (84, 84), (28, 4))

    def right(cv):
        cv.line([(1158 - 45, 284), (1158 + 45, 284)], fa.INK, 2.4)
        cv.shadow(1158, 418, 23, 0.30, 4.0, 2.5, 4.0)
        cv.text(1158, 472, "MPC SYNC", 16.0)
        cv.text(1158, 492, "FOLLOWS THE MPC", 12.5, fa.GREY, "mm", 700, 0.4)
        em = fa.emblem(100)
        cv.paste(em, 893 - em.width / fa.PS / 2, 520 - em.height / fa.PS / 2)
    pg.bake(right)
    pg.display("Host Sync", (1088, 500, 140, 26), 22)

    pg.q = [["Exp Target", "Expression", "Output", None], ["FWD/REV", "Effect", "Variation", None],
            ["Tempo", "Time Mode", "Host Sync", None]]
    pg.groups = [pg.group_rect(g) for g in pg.q]
    return pg


COLS = [165, 485, 805, 1125]


def shift_page(skin):
    pg = Page(skin, "bg_shift.png")
    pg.bake(lambda cv: cv.box(PANEL))
    Y1, Y2 = 80, 268

    pg.knob("Tempo", "TEMPO", COLS[0], Y1, "big", 240, sub="TIME IN TEMPO MODE")
    pg.knob("Loop Speed", "LOOP SPEED", COLS[0], Y2, "big", 240, sub="SHIFT + TIME")
    pg.knob("Mod Freq", "MOD FREQ", COLS[1], Y1, "big", 240, sub="SHIFT + SHAPE")
    pg.knob("Mod Depth", "MOD DEPTH", COLS[1], Y2, "big", 240, sub="SHIFT + REPEATS")
    pg.knob("Resonance", "RESONANCE", COLS[2], Y1, "big", 240, sub="SHIFT + FILTER")
    pg.knob("Reverb Time", "REVERB TIME", COLS[2], Y2, "big", 240, sub="SHIFT + SPACE", stops=["ROOM", "DARK", "HALL", "AMBNT"])
    pg.knob("Effect Volume", "EFFECT VOLUME", COLS[3], Y1, "big", 240, sub="SHIFT + MIX")
    pg.knob("Fade Time", "FADE TIME", COLS[3], Y2, "big", 240, sub="SHIFT + LOOP LEVEL")

    # Global configuration, printed as the pedal prints its lists
    GC = (22, 398, 1236, 214)
    pg.bake(lambda cv: cv.frame(GC, "GLOBAL CONFIGURATION", "left", 15.5, 11.0, title_dx=14))
    ya, yb = 412, 510
    pg.led_list("Input Mode", "INPUT", (COLS[0] - 124, ya, 248, 90), ["MONO", "STEREO"])
    pg.led_list("Input Level", "LEVEL", (COLS[0] - 124, yb, 248, 90), ["INST", "LINE"])
    pg.led_list("Host Sync", "MPC SYNC", (COLS[1] - 124, ya, 248, 90), ["OFF", "ON"])
    pg.led_list("Looper Order", "LOOP ORDER", (COLS[1] - 124, yb, 248, 90), ["R>P>D", "R>D>P"])
    pg.led_list("Bypass Style", "BYPASS STYLE", (COLS[2] - 150, ya, 300, 90), ["BUFFER", "TRAILS", "TRUE"])
    pg.led_list("Looper Shape", "LOOPER FADES", (COLS[2] - 150, yb, 300, 90), ["IN/OUT", "IN", "OUT"])
    pg.knob("Output", "OUTPUT", COLS[3], 486, "small", 240)

    pg.q = [["Tempo", "Loop Speed", "Input Mode", "Input Level"], ["Mod Freq", "Mod Depth", "Host Sync", "Looper Order"],
            ["Resonance", "Reverb Time", "Bypass Style", "Looper Shape"], ["Effect Volume", "Fade Time", "Output", None]]
    pg.groups = [pg.group_rect(g) for g in pg.q]
    return pg


def looper_page(skin):
    pg = Page(skin, "bg_looper.png")
    pg.bake(lambda cv: cv.box(PANEL))

    # column 1: the footswitch presses, on their rail (stood on end)
    RX = 96
    ys = [92, 240, 388, 536]
    pg.bake(lambda cv: cv.d.rounded_rectangle([(RX - 4.5) * fa.PS, ys[0] * fa.PS, (RX + 4.5) * fa.PS, ys[3] * fa.PS],
                                              radius=4.5 * fa.PS, fill=fa.RAIL + (255,)))
    f, _ = pg.foot_pair(104, 80, None)
    steps = [("Rec/Play/Dub", "REC / PLAY / DUB", "ONE TAP IS ONE PRESS"), ("Stop", "STOP", "STOPS THE LOOP"),
             ("Erase", "ERASE", "CLEARS THE LOOP"), ("Undo", "UNDO", "REMOVES THE LAST DUB")]
    for y, (par, text, sub) in zip(ys, steps):
        pg.toggle(par, (30, y - 62, 320, 124), f, f, (104, 104), (RX - 30 - 52, 10))
        pg.bake(lambda cv, y=y, text=text, sub=sub: (cv.shadow(RX, y, 39, 0.42, 6.5, 3.5, 6.5),
                                                      cv.text(RX + 66, y - 9, text, 16.5, fa.INK, "lm"),
                                                      cv.text(RX + 66, y + 11, sub, 12.5, fa.GREY, "lm", 700, 0.4)))

    # column 2: the phrase looper's four lamps
    PL = (374, 40, 280, 546)
    pg.bake(lambda cv: cv.frame(PL, "PHRASE LOOPER", "centre", 17.0, 12.0, cut=34, width=1.8))
    lamps = [("Pre-FX", "PRE-FX", "RECORD BEFORE THE EFFECT"), ("Looper Only", "LOOPER ONLY", "THE EFFECT STEPS ASIDE"),
             ("Burst", "BURST", "RECORD WHILE IT IS ON"), ("Quantize", "QUANTIZE", "LOOPS SNAP TO THE TEMPO")]
    for k, (par, text, sub) in enumerate(lamps):
        on, off = pg.led_pair(text, 250, 48, "left", size=19.0, led_d=23.0)
        y = 28 + k * 140
        pg.toggle(par, (PL[0], y, PL[2], 138), on, off, (250, 48), (14, 40))
        pg.text(PL[0] + 14 + 41, y + 100, sub, 12.5, fa.GREY, "lm", 700, 0.4)

    # column 3: its three knobs, and REVERSE
    KX = 800
    pg.knob("Loop Level", "LOOP LEVEL", KX, 80, "small", 220)
    pg.knob("Loop Speed", "LOOP SPEED", KX, 244, "small", 220)
    pg.knob("Fade Time", "FADE TIME", KX, 408, "small", 220)
    on, off = pg.button_pair(72, 40, fa.CYAN)
    pg.toggle("Loop Reverse", (KX - 110, 520, 220, 80), on, off, (72, 72), (4, 4))
    rev = (KX - 70, 543, 166, 34)

    def reverse(cv):
        cv.pill(rev, round_left=False)
        cv.text(rev[0] + rev[2] / 2 + 8, rev[1] + rev[3] / 2, "REVERSE", 17.0, (255, 255, 255), "mm", 800, 0.8)
        cv.shadow(KX - 70, 560, 20, 0.30, 4.0, 2.5, 4.0)
    pg.bake(reverse)

    # column 4: the looper itself, and how it records
    SX = 1096
    on, off = pg.button_pair(104, 58, fa.RED)
    pg.toggle("Phrase Looper", (SX - 150, 28, 300, 164), on, off, (104, 104), (98, 4))
    pg.display("Phrase Looper", (SX - 150, 162, 300, 28), 22)

    def onoff(cv):
        cv.shadow(SX, 84, 29, 0.32, 5.0, 3.0, 5.0)
        cv.text(SX, 150, "LOOPER ON", 17.0)
    pg.bake(onoff)
    pg.led_list("Looper Order", "RECORD ORDER", (SX - 150, 208, 300, 126), ["REC > PLAY > DUB", "REC > DUB > PLAY"], cols=1)
    pg.led_list("Looper Shape", "FADES", (SX - 150, 350, 300, 76), ["IN/OUT", "IN", "OUT"])

    def tail(cv):
        em = fa.emblem(100)
        cv.paste(em, SX - em.width / fa.PS / 2, 502 - em.height / fa.PS / 2)
        cv.text(SX, 574, "60 SECONDS  \u2022  STEREO", 12.5, fa.GREY, "mm", 700, 0.8)
    pg.bake(tail)

    pg.q = [["Rec/Play/Dub", "Stop", "Erase", "Undo"], ["Pre-FX", "Looper Only", "Burst", "Quantize"],
            ["Loop Level", "Loop Speed", "Fade Time", "Loop Reverse"], ["Phrase Looper", "Looper Order", "Looper Shape", None]]
    pg.groups = [pg.group_rect(g) for g in pg.q]
    return pg


# --------------------------------------------------------------------------------------------

def qlink_map(skin, groups):
    """groups[g][i] is the i-th control, top to bottom, of the g-th column of four."""
    out = {}
    for g in range(4):
        for i in range(4):
            name = groups[g][i] if g < len(groups) and i < len(groups[g]) else None
            out[13 + g - 4 * i] = skin.index[name] if name else -1
    return {"Q-Link %d" % q: out[q] for q in range(1, 17)}


def build(params_path):
    with open(params_path, encoding="utf-8") as fh:
        skin = Skin(json.load(fh))

    pages = [("PEDAL", pedal_page(skin)), ("EFFECT", effect_page(skin)), ("SHIFT", shift_page(skin)), ("LOOPER", looper_page(skin))]

    tabs = []
    for i, (name, page) in enumerate(pages):
        tabs.append({"version": 1, "tabName": name, "fnKeyIndex": i, "fnKeySubIndex": 0,
                     "componentDefinition": component([], page.entries, BG),
                     "qlinkBoundsData": [rect_str(g) for g in page.groups]})

    # BENT: the shared circuit-bent board, in two columns of four (layout registered by tools/bent_spec.py)
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, lambda n: "Parameter %d" % skin.index[n])
    skin.defs.update(bdefs)
    bent_entries = [entry("background", "Image", {"version": 2, "imageType": "Regular", "colour": "0", "image": "bg_bent.png"},
                          (0, 0, 1280, 628))] + list(bchildren)
    tabs.append({"version": 1, "tabName": "BENT", "fnKeyIndex": len(pages), "fnKeySubIndex": 0,
                 "componentDefinition": component([], bent_entries, BG), "qlinkBoundsData": list(brects)})

    replacements = []
    for p in skin.params:
        if p["kind"] == "bool":
            replacements.append({"key": "Parameter %d" % p["index"], "value": ["Off", "On"]})
        elif p["kind"] == "choice":
            replacements.append({"key": "Parameter %d" % p["index"], "value": list(p["choices"])})

    tui = {"pageData": {"version": 1,
                        "componentDefinitions": {"version": 2, "importFiles": [], "localComponentDefinitions": skin.definitions()},
                        "replacementStrings": replacements,
                        "info": {"version": 1, "type": "CompleteDescription"},
                        "tabs": tabs}}

    qlinks = {"version": 4, "info": {"version": 1, "type": "CompleteDescription"},
              "Screen Mode Q-Links": {"version": 4, "map": [
                  {"Tab": t + 1, "SubTab": 1, "Bank Direction": "Column", "Q-Links": qlink_map(skin, page.q)}
                  for t, (_, page) in enumerate(pages)] + [
                  {"Tab": len(pages) + 1, "SubTab": 1, "Bank Direction": "Column",
                   "Q-Links": qlink_map(skin, bent_spec.qlink_columns(bent_spec.SPEC))}]},
              # the knobs' own "program" mode: the pedal face, in the same columns as the PEDAL page
              "Program Mode Q-Links": qlink_map(skin, pages[0][1].q)}
    return skin, tui, qlinks, pages


def draw_backgrounds(skin, pages):
    for t, (_, page) in enumerate(pages):
        if page.compose:
            skin.images[page.background] = page.compose()
            continue
        cv = fa.Canvas(seed=7 + t)
        for fn in page.art:
            fn(cv)
        skin.images[page.background] = cv.finish()


def write_skin(skin, tui, qlinks, pages, out):
    draw_backgrounds(skin, pages)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    with open(os.path.join(out, "TUI.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(emit(tui) + "\n")
    with open(os.path.join(out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(emit(qlinks) + "\n")
    for f in sorted(skin.images):
        im = skin.images[f]
        (im.convert("RGB") if f.startswith("bg_") else im).save(os.path.join(out, f), optimize=True)
    # BENT: the shared board
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(out, "bg_bent.png"), optimize=True)
    assets = bent_board.make_assets(bent_spec.SPEC)
    for n, im in assets.items():
        im.save(os.path.join(out, n), optimize=True)
    controls = sum(len(t["componentDefinition"]["componentsData"]) - 1 for t in tui["pageData"]["tabs"])
    size = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out))
    print("skin: %d controls on %d tabs, %d images, %.1f MB -> %s"
          % (controls, len(tui["pageData"]["tabs"]), len(skin.images) + 1 + len(assets), size / 1e6, out))
    return bg_bent, assets


# --------------------------------------------------------------------------------------------
# Offline previews (Pillow): background, every control at its default, value text, Q-Link frames
# --------------------------------------------------------------------------------------------

def render(skin, page, groups):
    from PIL import ImageDraw, ImageFont

    im = skin.images[page.background].convert("RGBA").copy()
    draw = ImageDraw.Draw(im, "RGBA")
    for m in page.mock:
        x, y, w, h = m["r"]
        if "sprite" in m:
            sheet = skin.images[m["sprite"]]
            frames = m.get("frames", 1)
            fh = sheet.height // frames
            k = min(max(int(m.get("frame", 0)), 0), frames - 1)
            im.alpha_composite(sheet.crop((0, k * fh, sheet.width, (k + 1) * fh)), (int(round(x)), int(round(y))))
        else:
            c = m["colour"]
            font = ImageFont.truetype(fa.F_VALUE, int(m["size"]))
            draw.text((x + w / 2, y + h / 2), m["text"], font=font, fill=tuple(int(c[i:i + 2], 16) for i in (2, 4, 6, 0)), anchor="mm")
    for g in groups:
        x, y, w, h = g
        draw.rounded_rectangle([x, y, x + w, y + h], radius=8, outline=(255, 162, 26, 255), width=3)
    return im


def main():
    ap = argparse.ArgumentParser(description="Write the skin of Minicosm.")
    ap.add_argument("params", help="build/params.json (host_sim dump)")
    ap.add_argument("out", help="skins folder to write (TUI.json, Q-Links.json, images)")
    ap.add_argument("--preview", help="folder for the page previews")
    ap.add_argument("--screenshot", help="1280 x 640 catalog screenshot of the PEDAL page")
    a = ap.parse_args()
    if not os.path.isfile(a.params):
        sys.exit("make_skin: %s is missing (run python tools/build_all.py)" % a.params)

    skin, tui, qlinks, pages = build(a.params)
    bg_bent, bent_assets = write_skin(skin, tui, qlinks, pages, a.out)

    if a.preview or a.screenshot:
        from PIL import Image, ImageDraw
        if a.preview:
            os.makedirs(a.preview, exist_ok=True)
            for name, page in pages:
                render(skin, page, page.groups).convert("RGB").save(os.path.join(a.preview, "Minicosm - %s.png" % name))
                render(skin, page, []).convert("RGB").save(os.path.join(a.preview, "Minicosm - %s (clean).png" % name))
            bent_im = bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, bent_assets, bent_spec.DEMO)
            bent_im.convert("RGB").save(os.path.join(a.preview, "Minicosm - BENT (clean).png"))
            draw = ImageDraw.Draw(bent_im)
            for r in bent_board.qlink_rects():      # the two Q-Link columns
                x, y, w, h = (float(v) for v in r.split())
                draw.rounded_rectangle([x, y, x + w, y + h], radius=8, outline=(255, 162, 26, 255), width=3)
            bent_im.convert("RGB").save(os.path.join(a.preview, "Minicosm - BENT.png"))
            print("previews -> %s" % a.preview)
        if a.screenshot:
            shot = Image.new("RGB", (1280, 640), tuple(int(BG[i:i + 2], 16) for i in (2, 4, 6)))
            shot.paste(render(skin, pages[0][1], []).convert("RGB"), (0, 6))
            os.makedirs(os.path.dirname(os.path.abspath(a.screenshot)), exist_ok=True)
            shot.save(a.screenshot)
            print("screenshot -> %s" % a.screenshot)


if __name__ == "__main__":
    main()
