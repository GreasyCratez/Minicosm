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

The look (1.2.0): the real pedal's face, part by part (docs/DESIGN.md, "Face"). PEDAL is the whole pedal, upright in
its own proportions, with a matte-black read-out box of ours beside it. EFFECT, SHIFT and LOOPER are the same
hardware seen closer: the selector, the knobs with SHIFT held, the phrase looper. BENT is the family's circuit-bent
board (tools/bent_board.py, MoodRing's copy is the master; tools/bent_spec.py: coral mask, snow globe, REV GC-25).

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
    "p":     ("knob76.png",    76,  101,    15.0,     16,       (42.5, 51.0)),     # the pedal's own size on PEDAL
    "big":   ("knob92.png",    92,  101,    17.0,     18,       (52.5, 60.5)),
    "small": ("knob84.png",    84,  101,    16.0,     17,       (48.0, 55.5)),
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

    def bake(self, fn):
        self.art.append(fn)

    def text(self, x, y, s, size, colour=fa.INK, anchor="mm", wght=800, track=0.25):
        self.bake(lambda cv: cv.text(x, y, s, size, colour, anchor, wght, track))

    def group_rect(self, names):
        rects = [self.cells[n] for n in names if n]
        x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
        x1, y1 = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
        return [x0 - MARGIN, y0 - MARGIN, x1 - x0 + 2 * MARGIN, y1 - y0 + 2 * MARGIN]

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
    def knob(self, name, label, cx, cy, style="p", cellw=92, sub="", stops=None, deco="", mapped=True):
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

    # ---- TIME: the knob inside its ring of blue segments
    def time_knob(self, name, label, cx, cy):
        D, C = 76, 132
        par = self.skin.p(name)
        names = ["1/4", "1/2", "TAP", "2X", "4X", "8X"]
        assert len(par["choices"]) == 6, name
        strip = self.skin.image("knob_time.png", lambda: fa.time_strip(D, C))
        cell = (cx - 74, cy - 78, 144, 173)
        kx, ky = 8, 12

        def build():
            knob = {"version": 2, "knobType": "FilmStrip", "filmStrip": strip, "numFrames": 6, "invert": False, "handleName": "Data"}
            return component(touch_actions(), [focus_ring(cell[2], cell[3]), entry("knob", "Knob", knob, (kx, ky, C, C)),
                                               entry("value", "Label", value_label(VALUE, 16), (28, 150, 92, 20))])

        self._place(name, self.skin.define("knob_time", build), cell)

        def art(cv):
            cv.shadow(cx, cy, D / 2 - 1, 0.44, 7.0, 4.0, 8.0)
            for deg, s in zip(fa.TIME_ANGLES, names):
                cv.text_arc(cx, cy, 61.5, deg, s, 11.5)
            cv.text(cx, cy + 63, label, 15.5)
        self.bake(art)
        self._mock_sprite(strip, (cell[0] + kx, cell[1] + ky, C, C), 6, self.default_index(name))
        self._mock_text(name, (cell[0] + 24, cell[1] + 150, 92, 20), 16, VALUE)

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

    def led_list(self, name, label, cell, names, cols=None, size=14.0, row_h=40, label_size=15.5):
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

    def bars(self, name, cx, cy, k=1.0, label=""):
        """The four bar lights: they show the variation, and a tap on one picks it."""
        w, h = int(round(112 * k)), int(round(64 * k))
        strip = self.skin.image("bars_%d.png" % w, lambda: _strip([fa.bars(w, h, i, False, k) for i in range(4)]))
        cell = (cx - w / 2, cy - h / 2, w, h + (26 if label else 0))
        if label:
            self.text(cx, cy + h / 2 + 11, label, 16.0)
        total = (4 * 19 + 3 * 6) * k
        bw = (19 + 6) * k
        hot = [(int(cx - total / 2 - 3 * k + i * bw), int(cy - h / 2), int(round(bw)), h) for i in range(4)]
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
# PEDAL: the whole pedal, and our read-out box
# --------------------------------------------------------------------------------------------

PEDAL = (12, 6, 926, 616)          # the enclosure, in its own proportions (about 3 : 2, as the real one)
SIDE = (956, 6, 312, 616)          # ours: the matte-black read-out box


def pedal_page(skin):
    pg = Page(skin, "bg_pedal.png")
    pg.bake(lambda cv: cv.box(PEDAL))
    pg.bake(lambda cv: cv.box(SIDE, fa.NIGHT, grain=0.7, sheen=0.5, shadow=0.5))

    A, B, C, D = 106, 242, 368, 492        # the four knob columns
    Y1, Y2 = 92, 256
    FY = 556                               # the footswitch rail
    FL, FC, FR = 116, 488, 850

    # ---- the eight knobs
    pg.knob("Activity", "ACTIVITY", A, Y1)
    pg.time_knob("Time", "TIME", A, Y2)
    pg.knob("Shape", "SHAPE", B, Y1, cellw=102, deco="shape")
    pg.knob("Repeats", "REPEATS", B, Y2)
    pg.knob("Filter", "FILTER", C, Y1)
    pg.knob("Space", "SPACE", C, Y2)
    pg.knob("Mix", "MIX", D, Y1)
    pg.knob("Loop Level", "LOOP LEVEL", D, Y2)

    # ---- under TIME: the three lit buttons. On the pedal the top one is SHIFT; ours locks the tempo to the MPC.
    on, off = pg.button_pair(58, 34, fa.RED)
    pg.toggle("Host Sync", (A - 29, 351, 58, 58), on, off, (58, 58), (0, 0))
    pg.time_mode("Time Mode", A, 436, 31.0, 120, 64, 30)

    def cluster(cv):
        cv.dotted([(A, Y2 + 98), (A, 360)], fa.GREY, 1.6, 4.6)
        cv.line([(A, 396), (A, 436)], fa.INK, 2.2)
        cv.line([(A - 30, 436), (A + 30, 436)], fa.INK, 2.2)
        cv.shadow(A, 380, 17, 0.30, 3.2, 2.0, 3.2)
        cv.dot(A + 28, 374, 2.4, fa.GREY)
        cv.text(A + 34, 374, "MPC", 11.5, fa.GREY, "lm", 700, 0.3)
        cv.text(A + 34, 387, "SYNC", 11.5, fa.GREY, "lm", 700, 0.3)
    pg.bake(cluster)

    # ---- the selector: four lists round the knob
    EX, EY, ED = 716, 160, 80
    LX0, LX1, RX0, RX1 = 562, 684, 750, 884
    names = skin.p("Effect")["choices"]
    lists = [("MICRO LOOP", (LX0, 34, LX1 - LX0, 112), "left", ["Mosaic", "Seq", "Glide"]),
             ("GRANULES", (RX0, 34, RX1 - RX0, 112), "right", ["Haze", "Tunnel", "Strum"]),
             ("GLITCH", (LX0, 174, LX1 - LX0, 112), "left", ["Blocks", "Interrupt", "Arp"]),
             ("MULTIDELAY", (RX0, 174, RX1 - RX0, 82), "right", ["Pattern", "Warp"])]
    for title, r, side, fx in lists:
        pg.bake(lambda cv, title=title, r=r, side=side: cv.frame(r, title, side, 14.0, 9.0, notch=(EX, EY, ED / 2 + 9)))
        for k, e in enumerate(fx):
            w = r[2] - 10
            on, off = pg.led_pair(e.upper(), w, 30, side)
            pg.tap("Effect", (r[0] + 5, r[1] + 14 + k * 30, w, 30), on, off, names.index(e), len(names))
    bar = (RX0 + 2, 266, RX1 - RX0 - 2, 24)
    pg.encoder("Effect", EX, EY, ED, mapped=False)
    pg.display("Effect", (bar[0] + 6, bar[1], bar[2] - 12, bar[3]), 16, VALUE_BAR)
    on, off = [skin.image("fwdrev_%s.png" % s, lambda s=s: fa.led(52, 26, 26, 13, fa.ORANGE, s == "on", 15.0)) for s in ("on", "off")]
    pg.tap("FWD/REV", (EX - 26, 90, 52, 26), on, off)

    def selector(cv):
        cv.text(EX, 82, "FWD/REV", 11.5, fa.GREY, "mm", 700, 0.2)
        cv.pill(bar)
        cv.dotted([(EX, EY + ED / 2 + 8), (EX, bar[1] + bar[3] / 2), (bar[0] - 4, bar[1] + bar[3] / 2)], fa.INK, 1.6, 4.6)
    pg.bake(selector)

    # ---- the phrase looper
    PL = (560, 322, 322, 118)
    pg.bake(lambda cv: cv.frame(PL, "PHRASE LOOPER", "centre", 14.5, 9.0, cut=22))
    for k, (par, text) in enumerate((("Pre-FX", "PRE-FX"), ("Looper Only", "LOOPER ONLY"))):
        on, off = pg.led_pair(text, 132, 28, "left")
        pg.tap(par, (PL[0] + 4, 338 + k * 28, 132, 28), on, off)
    for k, (par, text) in enumerate((("Burst", "BURST"), ("Quantize", "QUANTIZE"))):
        on, off = pg.led_pair(text, 118, 28, "right")
        pg.tap(par, (PL[0] + PL[2] - 122, 338 + k * 28, 118, 28), on, off)
    on, off = pg.button_pair(60, 34, fa.RED)
    pg.tap("Phrase Looper", (EX - 30, 328, 60, 60), on, off)
    on, off = pg.button_pair(52, 28, fa.CYAN)
    pg.tap("Loop Reverse", (EX - 26, 388, 52, 52), on, off)
    rev = (EX + 8, 402, 144, 24)

    def looper(cv):
        cv.pill(rev, round_left=False)
        cv.text(rev[0] + rev[2] / 2 + 4, rev[1] + rev[3] / 2, "REVERSE", 13.0, (255, 255, 255), "mm", 800, 0.5)
        cv.dotted([(EX, 376), (EX, 400)], fa.INK, 1.6, 4.6)
        cv.shadow(EX, 358, 17, 0.30, 3.2, 2.0, 3.2)
        cv.shadow(EX, 414, 14, 0.30, 3.0, 2.0, 3.0)
    pg.bake(looper)

    # ---- the four lights (variation) and our name where the maker's stands
    pg.bars("Variation", FC, 438)
    pg.text(FC, 479, "GREASYCRATEZ", 11.0, fa.GREY, "mm", 800, 0.9)

    # ---- the rail: three footswitches, our mark on it
    pg.bake(lambda cv: cv.rail(FL, FR, FY))

    def mark(cv):
        em = fa.emblem(96)
        cv.paste(em, 300 - em.width / fa.PS / 2, FY - em.height / fa.PS / 2)
    pg.bake(mark)
    f, _ = pg.foot_pair(96, 74, None)
    pg.tap("Tap", (FL - 48, FY - 48, 96, 96), f, f)
    on, off = pg.foot_pair(104, 74, True)
    pg.toggle("Engage", (FC - 52, FY - 52, 104, 104), on, off, (104, 104), (0, 0))
    pg.tap("Hold", (FR - 48, FY - 48, 96, 96), f, f)
    on, off = [skin.image("hold_%s.png" % s, lambda s=s: fa.led(40, 30, 20, 15, fa.ORANGE, s == "on", 15.0)) for s in ("on", "off")]
    pg.tap("Hold", (FR + 37 - 56 - 40, 473, 40, 30), on, off)

    def feet(cv):
        for x in (FL, FC, FR):
            cv.shadow(x, FY, 37, 0.50, 7.0, 4.0, 8.0)
        cv.text(FL - 37, 488, "TAP", 16.0, fa.INK, "lm")
        cv.text(FL - 37, 505, "REC/PLAY/DUB", 13.0, fa.GREY, "lm", 700, 0.4)
        cv.text(FR + 37, 488, "HOLD", 16.0, fa.INK, "rm")
        cv.text(FR + 37, 505, "STOP/ERASE", 13.0, fa.GREY, "rm", 700, 0.4)
    pg.bake(feet)

    # ---- ours: the read-out box. What SHIFT hides, in plain sight.
    sx, sy, sw, sh = SIDE
    win = (sx + 18, sy + 84, sw - 36, 322)
    rows = [("TEMPO", "Tempo"), ("OUTPUT", "Output"), ("MOD FREQ", "Mod Freq"), ("MOD DEPTH", "Mod Depth"),
            ("RESONANCE", "Resonance"), ("REVERB", "Reverb Time"), ("FX VOLUME", "Effect Volume"), ("FADE TIME", "Fade Time"),
            ("LOOP SPEED", "Loop Speed"), ("EXPRESSION", "Expression")]
    cw, rh, top = (win[2] - 20) / 2, 56, 40

    def side(cv):
        cr = fa.crate(21, (214, 215, 219))
        cv.paste(cr, sx + 18, sy + 17)
        cv.text(sx + 58, sy + 31, "GREASYCRATEZ", 15.0, (224, 225, 228), "lm", 800, 1.4)
        cv.text(sx + 19, sy + 62, "OURS  •  NOT ON THE PEDAL", 12.5, (132, 134, 140), "lm", 700, 0.9)
        cv.recess(win)
        cv.text(win[0] + 14, win[1] + 20, "UNDER SHIFT", 12.5, fa.LCD, "lm", 800, 1.6)
        cv.line([(win[0] + 14, win[1] + 33), (win[0] + win[2] - 14, win[1] + 33)], fa.LCD_DIM, 1.0, 150)
        for i, (cap, _) in enumerate(rows):
            x = win[0] + 10 + (i % 2) * cw
            y = win[1] + top + (i // 2) * rh
            cv.text(x + cw / 2, y + 11, cap, 12.5, fa.LCD_DIM, "mm", 700, 0.9)
        y = win[1] + win[3] + 44
        cv.text(sx + sw / 2, y, "MINICOSM", 31.0, (236, 237, 240), "mm", 900, 2.2)
        cv.text(sx + sw / 2, y + 30, "GRANULAR LOOPER  •  GLITCH", 12.5, (150, 152, 158), "mm", 700, 1.1)
        cv.line([(sx + 44, y + 54), (sx + sw - 44, y + 54)], (86, 88, 94), 1.0)
        dots = [fa.STRIPES[i % 5] for i in range(5)]
        for i, c in enumerate(dots):
            cv.dot(sx + sw / 2 + (i - 2) * 17, y + 78, 3.6, c)
        cv.text(sx + sw / 2, y + 108, "CRATE-DUG FILTH  •  MADE FOR MPC", 12.5, (132, 134, 140), "mm", 700, 0.9)
    pg.bake(side)
    for i, (_, par) in enumerate(rows):
        x = win[0] + 10 + (i % 2) * cw
        y = win[1] + top + (i // 2) * rh
        pg.display(par, (x, y + 21, cw, 26), 19, VALUE_LCD)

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
            on, off = pg.led_pair(e.upper(), w, 46, side, size=21.0, led_d=23.0)
            x = r[0] + 14 if side == "left" else r[0] + r[2] - 14 - w
            pg.tap("Effect", (x, r[1] + 30 + k * 54, w, 46), on, off, names.index(e), len(names))

    # the selector column: direction, the knob with the live name on its bar, the four lights
    on, off = [skin.image("fwdrev_big_%s.png" % s, lambda s=s: fa.led(60, 40, 30, 20, fa.ORANGE, s == "on", 23.0)) for s in ("on", "off")]
    pg.toggle("FWD/REV", (562, 18, 156, 96), on, off, (60, 40), (48, 30))
    pg.display("FWD/REV", (562, 88, 156, 22), 17)
    bar = (562, 362, 156, 30)
    pg.encoder("Effect", EX, EY, ED, value_rect=(bar[0] + 6, bar[1], bar[2] - 12, bar[3], 18), pad=3)
    pg.bars("Variation", EX, 452, 1.35, "VARIATION")

    def middle(cv):
        cv.text(EX, 36, "FWD/REV", 14.0, fa.GREY, "mm", 700, 0.5)
        cv.pill(bar)
        cv.text(EX, 548, "TURN, OR TAP A NAME OR A LIGHT", 12.5, fa.GREY, "mm", 700, 0.5)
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
    pg.display("Host Sync", (1088, 500, 140, 20), 16)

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
    ya, yb = 416, 512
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
        on, off = pg.led_pair(text, 250, 46, "left", size=19.0, led_d=23.0)
        y = 28 + k * 140
        pg.toggle(par, (PL[0], y, PL[2], 138), on, off, (250, 46), (14, 40))
        pg.text(PL[0] + 14 + 41, y + 100, sub, 12.5, fa.GREY, "lm", 700, 0.4)

    # column 3: its three knobs, and REVERSE
    KX = 800
    pg.knob("Loop Level", "LOOP LEVEL", KX, 88, "small", 220)
    pg.knob("Loop Speed", "LOOP SPEED", KX, 242, "small", 220)
    pg.knob("Fade Time", "FADE TIME", KX, 396, "small", 220)
    on, off = pg.button_pair(72, 40, fa.CYAN)
    pg.toggle("Loop Reverse", (KX - 110, 500, 220, 92), on, off, (72, 72), (4, 10))
    rev = (KX - 70, 529, 166, 34)

    def reverse(cv):
        cv.pill(rev, round_left=False)
        cv.text(rev[0] + rev[2] / 2 + 8, rev[1] + rev[3] / 2, "REVERSE", 17.0, (255, 255, 255), "mm", 800, 0.8)
        cv.shadow(KX - 70, 546, 20, 0.30, 4.0, 2.5, 4.0)
    pg.bake(reverse)

    # column 4: the looper itself, and how it records
    SX = 1096
    on, off = pg.button_pair(104, 58, fa.RED)
    pg.toggle("Phrase Looper", (SX - 150, 28, 300, 164), on, off, (104, 104), (98, 4))
    pg.display("Phrase Looper", (SX - 150, 164, 300, 24), 17)

    def onoff(cv):
        cv.shadow(SX, 84, 29, 0.32, 5.0, 3.0, 5.0)
        cv.text(SX, 150, "LOOPER ON", 17.0)
    pg.bake(onoff)
    pg.led_list("Looper Order", "RECORD ORDER", (SX - 150, 214, 300, 110), ["REC > PLAY > DUB", "REC > DUB > PLAY"], cols=1)
    pg.led_list("Looper Shape", "FADES", (SX - 150, 346, 300, 70), ["IN/OUT", "IN", "OUT"])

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
