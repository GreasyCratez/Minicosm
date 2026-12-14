"""face_art.py - everything Minicosm's skin is drawn with (1.2.0). Pillow + numpy + scipy, no image files.

The face follows the real pedal part by part (briefs/Minicosm-ref/photo_front.jpg; study in docs/DESIGN.md):
a satin pearl-white box, eight machined-aluminium knobs with a knurled skirt and a notch pointer, a ring of fine
ticks round each, round lit buttons in a silver bezel, small LED lenses with their names, cyan pill bars, four bar
lights, three chrome footswitches on a printed grey rail, heavy geometric lettering with grey second legends.

Two kinds of drawing:
  * sprites  (knob film strips, LEDs, buttons, footswitches): drawn at 4x and reduced, lit from the top left;
  * Canvas   a page background: lit surfaces (the enclosure) in numpy, print (lines, lettering) on a 3x layer,
             contact shadows laid over both at the end.
Fixed random seeds, so every build draws the same face. MIT, (c) 2026 GreasyCratez.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
F_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")                    # OFL (fonts/OFL-Montserrat.txt)
F_VALUE = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")    # previews only (the MPC draws values)

SS = 4            # sprites
PS = 3            # print layer of a page

# ---- palette (sampled from the photo, then calmed a little) ---------------------------------------------------
DESK = (20, 22, 26)
FACE = (230, 229, 226)        # satin pearl white
INK = (24, 24, 27)
GREY = (114, 115, 121)        # the second (shift) legends
RAIL = (150, 151, 157)
CYAN = (18, 166, 220)
ORANGE = (250, 130, 26)
RED = (244, 70, 58)
WARM = (255, 232, 160)
ICE = (196, 240, 255)
NIGHT = (31, 32, 35)          # the sidecar: the matte-black finish
GLASS = (9, 11, 13)
LCD = (150, 226, 250)         # read-out ink
LCD_DIM = (78, 132, 152)

LIGHT = (-0.60, -0.80)        # where the light comes from (top left), unit vector


# ---------------------------------------------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------------------------------------------
_fonts = {}


def font(px, wght=800):
    key = (round(px * 8), wght)
    if key not in _fonts:
        f = ImageFont.truetype(F_MONT, px)
        f.set_variation_by_axes([wght])
        _fonts[key] = f
    return _fonts[key]


def text_w(s, f, track=0.0):
    if not track:
        return f.getlength(s)
    return sum(f.getlength(ch) for ch in s) + track * (len(s) - 1)


def put_text(d, xy, s, f, fill, anchor="mm", track=0.0, stroke=0, stroke_fill=None):
    """Text with optional letter spacing. anchor: l/m/r + m (middle) or s (baseline) or a (top)."""
    if not track:
        d.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=stroke_fill)
        return
    w = text_w(s, f, track)
    x = xy[0] - (w / 2 if anchor[0] == "m" else w if anchor[0] == "r" else 0)
    for ch in s:
        d.text((x, xy[1]), ch, font=f, fill=fill, anchor="l" + anchor[1], stroke_width=stroke, stroke_fill=stroke_fill)
        x += f.getlength(ch) + track


def _grid(w, h=None, cx=None, cy=None):
    h = w if h is None else h
    cx = (w - 1) / 2 if cx is None else cx
    cy = (h - 1) / 2 if cy is None else cy
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.hypot(dx, dy)
    return dx, dy, rr, np.arctan2(dy, dx)


def _inside(edge, x, soft):
    """1 where x < edge, with a soft step `soft` wide."""
    return np.clip((edge - x) / soft + 0.5, 0.0, 1.0)


def _img(rgb, a):
    arr = np.dstack([np.clip(rgb, 0, 255), np.clip(a, 0, 1)[..., None] * 255.0])
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def _grey(v, tint=(1.0, 0.996, 0.988)):
    return np.dstack([v * tint[0], v * tint[1], v * tint[2]])


def _over(dst_rgb, dst_a, src_rgb, src_a):
    """Porter-Duff 'over' on float arrays (rgb 0..255, alpha 0..1)."""
    out_a = src_a + dst_a * (1 - src_a)
    safe = np.maximum(out_a, 1e-6)
    out = (src_rgb * src_a[..., None] + dst_rgb * (dst_a * (1 - src_a))[..., None]) / safe[..., None]
    return out, out_a


def _down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def _facing(dx, dy, rr):
    """How much a rim normal faces the light: 1 top left, -1 bottom right."""
    return (dx * LIGHT[0] + dy * LIGHT[1]) / np.maximum(rr, 1e-6)


def chrome(e):
    """Brightness of polished metal whose normal leans e (-1..1) towards the light: sky, dark horizon band, floor."""
    return np.interp(e, [-1.0, -0.55, -0.28, -0.08, 0.25, 0.62, 1.0], [206, 150, 48, 92, 196, 246, 255])


def satin(th, base, amount):
    """Spun / brushed aluminium seen from above: two bright lobes along the light axis."""
    a = th - math.atan2(LIGHT[1], LIGHT[0])
    return base + amount * (np.cos(2 * a) + 0.32 * np.cos(4 * a + 0.5))


def halo(rr, r0, reach, colour, strength):
    """A glow outside radius r0 fading over `reach`: returns (rgb, alpha)."""
    t = np.clip((rr - r0) / reach, 0.0, 1.0)
    a = strength * (1 - t) ** 2.2 * (rr >= r0 - 1)
    rgb = np.empty(rr.shape + (3,), np.float32)
    rgb[...] = colour
    return rgb, a.astype(np.float32)


# ---------------------------------------------------------------------------------------------------------------
# knobs
# ---------------------------------------------------------------------------------------------------------------
def knob_body(D, cell=None):
    """The machined knob from above, at SS. D = diameter in final px; cell = frame size (>= D), knob centred."""
    cell = cell or D
    n = cell * SS
    dx, dy, rr, th = _grid(n)
    R = D * SS / 2 - 1.0 * SS
    Rt = R * 0.885
    l = _facing(dx, dy, rr)
    # the knurled side, seen as a narrow ring: light where it faces the lamp, grey where it turns away
    teeth = max(40, int(round(D * 1.05)))
    t = np.clip((rr - Rt) / (R - Rt), 0, 1)
    skirt = (158 + 9 * np.cos(th * teeth) + 50 * l) * (1 - 0.20 * t ** 2)
    # the flat top: satin aluminium with the faintest turning rings, a bright chamfer where it meets the side
    radial = np.clip(rr / Rt, 0, 1)
    top = satin(th, 224, 6.5 * radial ** 0.7) + 3 * (1 - radial ** 2) + 1.1 * np.cos(rr / SS * 2.3)
    top += np.exp(-((rr - Rt) / (1.2 * SS)) ** 2) * (26 * l - 10)
    w = _inside(Rt, rr, SS * 0.9)
    v = top * w + skirt * (1 - w)
    v *= 1 - 0.34 * np.exp(-((rr - R) / (0.9 * SS)) ** 2)         # a fine edge, so it reads on the white face
    return _grey(v), _inside(R, rr, SS * 0.9), R


def _pointer(im, n, R, deg, dot=False):
    """The notch: a dark line from the rim inwards (deg clockwise from 12 o'clock), or the encoder's dot."""
    d = ImageDraw.Draw(im)
    c = (n - 1) / 2
    a = math.radians(deg - 90)
    ux, uy = math.cos(a), math.sin(a)
    if dot:
        r = R * 0.62
        k = R * 0.085
        d.ellipse([c + ux * r - k, c + uy * r - k, c + ux * r + k, c + uy * r + k], fill=INK + (255,))
        return
    w = max(2, int(round(R * 0.078)))
    p0 = 0.67                                                     # a short notch, out at the rim
    d.line([c + ux * R * p0, c + uy * R * p0, c + ux * R * 0.995, c + uy * R * 0.995], fill=INK + (255,), width=w)
    k = w / 2
    d.ellipse([c + ux * R * p0 - k, c + uy * R * p0 - k, c + ux * R * p0 + k, c + uy * R * p0 + k], fill=INK + (255,))


def knob_strip(D, frames=101, sweep=150.0, dot=False):
    """Vertical film strip of a knob: frame 0 fully left."""
    rgb, a, R = knob_body(D)
    body = _img(rgb, a)
    out = Image.new("RGBA", (D, D * frames), (0, 0, 0, 0))
    for k in range(frames):
        im = body.copy()
        _pointer(im, D * SS, R, -sweep + 2 * sweep * k / max(1, frames - 1), dot)
        out.paste(_down(im, D, D), (0, k * D))
    return out


TIME_ANGLES = [-92.0, -46.0, 0.0, 46.0, 92.0, 138.0]      # 1/4, 1/2, Tap, 2X, 4X, 8X (Tap at the top, as printed)
TIME_SPAN = (-115.0, 161.0)


def time_strip(D, cell):
    """The TIME knob with its ring of blue segments: six frames, the segments of the chosen value burn white-cyan."""
    n = cell * SS
    krgb, ka, R = knob_body(D, cell)
    dx, dy, rr, th = _grid(n)
    deg = (np.degrees(th) + 90.0 + 180.0) % 360.0 - 180.0       # clockwise from 12 o'clock, -180..180
    deg = np.where(deg < TIME_SPAN[0] - 40, deg + 360.0, deg)   # the ring runs past 6 o'clock on the right
    r0, r1 = R + 6.0 * SS, R + 13.0 * SS
    band = _inside(r1, rr, SS) * (1 - _inside(r0, rr, SS))
    nseg = 24
    pos = (deg - TIME_SPAN[0]) / (TIME_SPAN[1] - TIME_SPAN[0]) * nseg
    in_arc = (pos >= 0) & (pos <= nseg)
    gap = np.abs(pos - np.round(pos)) * (TIME_SPAN[1] - TIME_SPAN[0]) / nseg        # degrees to the nearest joint
    seg_a = band * in_arc * np.clip((gap - 0.75) / 0.7, 0, 1)
    zone = np.clip(np.floor(pos / 4.0), 0, 5)
    out = Image.new("RGBA", (cell, cell * 6), (0, 0, 0, 0))
    mid = (rr - r0) / (r1 - r0)
    for k in range(6):
        on = (zone == k)
        col = np.empty((n, n, 3), np.float32)
        col[...] = (20, 150, 216)                                # the idle segments: the pedal's cyan
        col[..., 0] += 22 * (1 - mid)
        col[..., 1] += 26 * (1 - mid)
        hot = np.array([206, 246, 255], np.float32) - np.abs(mid - 0.5)[..., None] * np.array([150, 60, 10], np.float32)
        col = np.where(on[..., None], hot, col)
        # the glow of the lit segments, on the face around them
        lit_mask = ndimage.gaussian_filter((seg_a * on).astype(np.float32), 3.2 * SS)
        g_rgb = np.empty((n, n, 3), np.float32)
        g_rgb[...] = (40, 190, 250)
        rgb, a = _over(g_rgb, np.clip(lit_mask * 1.15, 0, 0.50), col, seg_a)
        rgb, a = _over(rgb, a, krgb, ka)
        im = _img(rgb, a)
        _pointer(im, n, R, TIME_ANGLES[k])
        out.paste(_down(im, cell, cell), (0, k * cell))
    return out


# ---------------------------------------------------------------------------------------------------------------
# lamps: LED lenses, round lit buttons, bar lights
# ---------------------------------------------------------------------------------------------------------------
def _lens(rr, dx, dy, r, colour, lit, tint=0.0):
    """A domed lens of radius r: (rgb, alpha). Unlit: frosted white; lit: hot centre, coloured body."""
    l = _facing(dx, dy, rr)
    t = np.clip(rr / r, 0, 1)
    rgb = np.empty(rr.shape + (3,), np.float32)
    if lit:
        c = np.array(colour, np.float32)
        hot = np.array([255, 250, 238], np.float32)
        k = np.clip(1.15 - t * 1.25, 0, 1)[..., None] ** 1.4       # white heart
        rgb[...] = c * (1 - k) + hot * k
        rgb *= (1 - 0.16 * t ** 3)[..., None]
    else:
        v = 236 + 8 * l * t - 20 * t ** 4
        rgb[...] = _grey(v, (1.0, 0.998, 0.99))
        if tint:                                                   # asleep, a button still says which one it is
            rgb[...] = rgb * (1 - tint) + np.array(colour, np.float32) * tint
        rgb += (np.exp(-(((dx / r + 0.34) ** 2 + (dy / r + 0.38) ** 2) / 0.05)) * 14)[..., None]     # a small catch light
    return rgb, _inside(r, rr, SS * 0.8)


def _bezel(rr, dx, dy, r_in, r_out, tone=1.0, colour=None):
    """A turned metal ring between r_in and r_out: (rgb, alpha)."""
    l = _facing(dx, dy, rr)
    t = np.clip((rr - r_in) / max(r_out - r_in, 1e-6), 0, 1)
    v = (150 + 78 * l * (0.35 + 0.65 * np.sin(t * math.pi))) * tone
    v = v * (1 - 0.42 * np.exp(-((rr - r_out) / (0.8 * SS)) ** 2)) * (1 - 0.5 * np.exp(-((rr - r_in) / (0.8 * SS)) ** 2))
    rgb = _grey(v, (0.985, 0.992, 1.0))
    if colour is not None:
        c = np.array(colour, np.float32)
        rgb = rgb * 0.25 + c * (0.62 + 0.38 * (0.5 + 0.5 * l))[..., None]
    a = _inside(r_out, rr, SS * 0.8) * (1 - _inside(r_in, rr, SS * 0.8))
    return rgb, a


def led(w, h, cx, cy, colour=ORANGE, lit=False, d=17.0, glow=1.0):
    """An LED in its thin ring on a transparent w x h image, centred at (cx, cy). Lit: with its halo on the face."""
    dx, dy, rr, _ = _grid(w * SS, h * SS, cx * SS, cy * SS)
    r_out, r_len = d / 2 * SS, (d / 2 - 2.6) * SS
    rgb, a = _bezel(rr, dx, dy, r_len - 0.5 * SS, r_out, tone=0.86)
    if lit:
        hrgb, ha = halo(rr, r_len, d * 0.95 * SS, colour, 0.58 * glow)
        rgb, a = _over(hrgb, ha, rgb, a)
    lrgb, la = _lens(rr, dx, dy, r_len, colour, lit)
    rgb, a = _over(rgb, a, lrgb, la)
    return _down(_img(rgb, a), w, h)


def button(size, colour=RED, lit=False, d=36.0, ring=None, glow=1.0):
    """A round lit push button in a silver bezel (`ring` colours the bezel, as on the pedal's TEMPO button)."""
    dx, dy, rr, _ = _grid(size * SS)
    R = d / 2 * SS
    rgb, a = _bezel(rr, dx, dy, R * 0.70, R, colour=ring)
    # the dark well between bezel and cap
    well = _inside(R * 0.74, rr, SS * 0.8)
    wrgb = np.empty(rr.shape + (3,), np.float32)
    wrgb[...] = (74, 75, 80) if not lit else tuple(0.45 * np.array(colour) + 30)
    rgb, a = _over(rgb, a, wrgb, well)
    if lit:
        hrgb, ha = halo(rr, R * 0.9, d * 0.62 * SS, colour, 0.60 * glow)
        ha = ha * np.clip((size * SS / 2 - rr) / (5.0 * SS), 0, 1)      # the glow dies before the sprite's edge: no square
        rgb, a = _over(hrgb, ha, rgb, a)
    lrgb, la = _lens(rr, dx, dy, R * 0.63, colour, lit, tint=0.20)
    rgb, a = _over(rgb, a, lrgb, la)
    return _down(_img(rgb, a), size, size)


def bars(w, h, lit_index, dark=False, k=1.0):
    """The four bar lights. The chosen one burns warm white, the others ice blue (all dark when `dark`). k = scale."""
    BAR_W, BAR_H, BAR_GAP = 19 * k, 44 * k, 6 * k
    n_w, n_h = w * SS, h * SS
    yy, xx = np.mgrid[0:n_h, 0:n_w].astype(np.float32)
    rgb = np.zeros((n_h, n_w, 3), np.float32)
    a = np.zeros((n_h, n_w), np.float32)
    total = 4 * BAR_W + 3 * BAR_GAP
    x0 = (w - total) / 2
    y0 = (h - BAR_H) / 2
    order = [i for i in range(4) if i != lit_index] + [lit_index]
    for i in order:
        bx, by = (x0 + i * (BAR_W + BAR_GAP)) * SS, y0 * SS
        bw, bh, r = BAR_W * SS, BAR_H * SS, 5.5 * k * SS
        # signed distance to the rounded rectangle
        qx = np.abs(xx - (bx + bw / 2)) - (bw / 2 - r)
        qy = np.abs(yy - (by + bh / 2)) - (bh / 2 - r)
        sd = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
        on = (i == lit_index) and not dark
        if dark:
            body = np.array([206, 212, 216], np.float32)
        else:
            body = np.array(WARM if on else ICE, np.float32)
        col = np.empty((n_h, n_w, 3), np.float32)
        depth = np.clip(-sd / (7.0 * k * SS), 0, 1)
        white = np.array([255, 254, 248], np.float32)
        mixw = (depth ** 0.8)[..., None] * (0.86 if on else 0.60 if not dark else 0.25)
        col[...] = body * (1 - mixw) + white * mixw
        if not dark:
            g = np.array([255, 206, 92] if on else [92, 206, 246], np.float32)
            t = np.clip(sd / ((11.0 if on else 8.0) * k * SS), 0, 1)
            ga = (0.60 if on else 0.36) * (1 - t) ** 2.0 * (sd > -SS)
            grgb = np.empty((n_h, n_w, 3), np.float32)
            grgb[...] = g
            rgb, a = _over(rgb, a, grgb, ga.astype(np.float32))
        # a fine frame round each light
        frame = np.exp(-((sd + 0.2 * SS) / (0.75 * SS)) ** 2) * (0.55 if dark else 0.34)
        col = col * (1 - frame[..., None]) + np.array([120, 132, 140], np.float32) * frame[..., None]
        rgb, a = _over(rgb, a, col, np.clip(-sd / (0.8 * SS) + 0.5, 0, 1))
    return _down(_img(rgb, a), w, h)


# ---------------------------------------------------------------------------------------------------------------
# footswitch
# ---------------------------------------------------------------------------------------------------------------
def footswitch(size, ring=None, d=74.0):
    """A chrome footswitch from above: washer, hex nut, bushing, domed button.
    ring: None = no light ring; False = the light ring, dark; True = lit."""
    n = size * SS
    dx, dy, rr, th = _grid(n)
    l = _facing(dx, dy, rr)
    Rw = d / 2 * SS
    rgb = np.zeros((n, n, 3), np.float32)
    a = np.zeros((n, n), np.float32)
    if ring is not None:
        r0, r1 = Rw + 2.0 * SS, Rw + 7.5 * SS
        band = _inside(r1, rr, SS) * (1 - _inside(r0, rr, SS))
        col = np.empty((n, n, 3), np.float32)
        if ring:
            hrgb, ha = halo(rr, r0, 15 * SS, (120, 220, 255), 0.62)
            rgb, a = _over(rgb, a, hrgb, ha)
            m = (rr - r0) / (r1 - r0)
            col[...] = np.array([236, 252, 255], np.float32) - (np.abs(m - 0.5) * 2)[..., None] ** 2 * np.array([120, 40, 6], np.float32)
        else:
            col[...] = _grey(112 + 20 * l, (0.97, 0.985, 1.0))
        rgb, a = _over(rgb, a, col, band)
    # washer: a flat turned disc
    v = satin(th, 188, 30) + np.exp(-((rr - Rw) / (1.3 * SS)) ** 2) * (30 * l - 60)
    rgb, a = _over(rgb, a, _grey(v, (0.985, 0.992, 1.0)), _inside(Rw, rr, SS * 0.9))
    # hex nut: a polished top, six chamfers that each catch the light differently
    Rh = Rw * 0.86
    k = np.round(th / (math.pi / 3))
    fa_ = k * (math.pi / 3)
    apo = (dx * np.cos(fa_) + dy * np.sin(fa_)) / (Rh * math.cos(math.pi / 6))       # 1 on the flat's edge
    e_facet = np.cos(fa_) * LIGHT[0] + np.sin(fa_) * LIGHT[1]
    flat_top = chrome(0.52 * l * np.clip(rr / Rh, 0, 1) + 0.30) - 14
    chamfer = chrome(e_facet)
    wch = np.clip((apo - 0.80) / 0.05, 0, 1)
    v = flat_top * (1 - wch) + chamfer * wch
    v *= 1 - 0.55 * np.exp(-((apo - 1.0) / 0.035) ** 2)
    v *= 1 - 0.30 * np.exp(-((apo - 0.80) / 0.02) ** 2)
    near_nut = (apo >= 1.0) & (apo < 1.16)
    rgb *= (1 - 0.34 * np.clip(1 - (apo - 1.0) / 0.16, 0, 1) * near_nut)[..., None]   # the nut's shadow on the washer
    rgb, a = _over(rgb, a, _grey(v, (0.985, 0.992, 1.0)), np.clip((1.0 - apo) / 0.02 + 0.5, 0, 1))
    # bushing and the domed button
    Rb, Rd = Rw * 0.50, Rw * 0.41
    vb = 46 + 46 * l * np.clip((rr - Rd) / (Rb - Rd), 0, 1)
    rgb, a = _over(rgb, a, _grey(vb), _inside(Rb, rr, SS * 0.9))
    t = np.clip(rr / Rd, 0, 1)
    e = (dx * LIGHT[0] + dy * LIGHT[1]) / Rd * 1.0
    vd = chrome(e) * (1 - 0.14 * t ** 6)
    vd += np.exp(-(((dx / Rd + 0.36) ** 2 + (dy / Rd + 0.42) ** 2) / 0.03)) * 70
    vd *= 1 - 0.6 * np.exp(-((rr - Rd) / (0.9 * SS)) ** 2)
    rgb, a = _over(rgb, a, _grey(vd, (0.98, 0.99, 1.0)), _inside(Rd, rr, SS * 0.9))
    return _down(_img(rgb, a), size, size)


# ---------------------------------------------------------------------------------------------------------------
# small composed images (a lamp with its printed name, a cyan bar)
# ---------------------------------------------------------------------------------------------------------------
def led_row(w, h, text, lit, side="left", colour=ORANGE, size=14.0, led_d=17.0, ink=INK, pad=4):
    """One line of a list as on the pedal: an LED and its name. side = where the LED sits."""
    cx = pad + led_d / 2 + 2 if side == "left" else w - pad - led_d / 2 - 2
    im = led(w, h, cx, h / 2, colour, lit, led_d)
    lay = Image.new("RGBA", (w * PS, h * PS), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    f = font(size * PS, 800)
    if side == "left":
        put_text(d, ((cx + led_d / 2 + 7) * PS, h / 2 * PS), text, f, ink + (255,), "lm", track=0.2 * PS)
    else:
        put_text(d, ((cx - led_d / 2 - 7) * PS, h / 2 * PS), text, f, ink + (255,), "rm", track=0.2 * PS)
    im.alpha_composite(_down(lay, w, h))
    return im


def led_radio_strip(w, h, names, cols=None, colour=ORANGE, size=14.0, led_d=17.0, ink=INK):
    """A list of LED + name options, one frame per choice (vertical film strip). cols = options per line."""
    n = len(names)
    cols = cols or n
    rows = -(-n // cols)
    cw, ch = w // cols, h // rows
    out = Image.new("RGBA", (w, h * n), (0, 0, 0, 0))
    for k in range(n):
        for i, name in enumerate(names):
            out.alpha_composite(led_row(cw, ch, name, i == k, "left", colour, size, led_d, ink), ((i % cols) * cw, k * h + (i // cols) * ch))
    return out


def clear(w, h):
    return Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))


def time_mode_strip(w, h, d=31.0, cy=None):
    """SUBDIV (amber) and TEMPO (cyan, in its cyan ring): two frames. The buttons sit at w/4 and 3w/4, centre cy."""
    out = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    bs = int(d * 1.84)
    cy = h / 2 if cy is None else cy
    for k in range(2):
        out.alpha_composite(button(bs, ORANGE, k == 0, d), (int(w / 4 - bs / 2), int(k * h + cy - bs / 2)))
        out.alpha_composite(button(bs, CYAN, k == 1, d, ring=CYAN), (int(3 * w / 4 - bs / 2), int(k * h + cy - bs / 2)))
    return out


# ---------------------------------------------------------------------------------------------------------------
# a page background
# ---------------------------------------------------------------------------------------------------------------
class Canvas:
    W, H = 1280, 628

    def __init__(self, seed=7):
        self.rgb = np.empty((self.H, self.W, 3), np.float32)
        self.rgb[...] = DESK
        yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        self.rgb *= (1.0 + 0.16 * np.exp(-(((xx - 470) / 760) ** 2 + ((yy - 200) / 520) ** 2)))[..., None]   # a soft pool of light
        self.ink = Image.new("RGBA", (self.W * PS, self.H * PS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.ink)
        self.shade = np.zeros((self.H, self.W), np.float32)
        self.rng = np.random.default_rng(seed)

    # ---- lit surfaces -------------------------------------------------------------------------------------
    def _rr_mask(self, r, radius):
        x, y, w, h = r
        m = Image.new("L", (self.W * 2, self.H * 2), 0)
        ImageDraw.Draw(m).rounded_rectangle([x * 2, y * 2, (x + w) * 2 - 1, (y + h) * 2 - 1], radius=radius * 2, fill=255)
        return np.asarray(m.resize((self.W, self.H), Image.LANCZOS), np.float32) / 255.0

    def box(self, r, colour=FACE, radius=9, grain=1.1, lift=5.0, bevel=3.5, gloss=0.03, shadow=0.62, sheen=1.0):
        """An enamelled metal box seen from above: drop shadow on the desk, lit edge, satin grain."""
        m = self._rr_mask(r, radius)
        sh = ndimage.gaussian_filter(ndimage.shift(m, (9, 6), order=1), 11) * shadow
        self.rgb *= (1 - sh * (1 - m))[..., None]
        d = ndimage.distance_transform_edt(m > 0.5)
        t = np.clip(d / bevel, 0, 1)
        Hm = lift * np.sqrt(1 - (1 - t) ** 2)
        gy, gx = np.gradient(Hm.astype(np.float32))
        inv = 1 / np.sqrt(gx * gx + gy * gy + 1)
        L3 = np.array([LIGHT[0] * 0.62, LIGHT[1] * 0.62, 0.78])
        L3 /= np.linalg.norm(L3)
        diff = np.clip(-gx * inv * L3[0] - gy * inv * L3[1] + inv * L3[2], 0, None) / L3[2]
        yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        u, v = (xx - r[0]) / r[2], (yy - r[1]) / r[3]
        lightfall = 1.0 + sheen * (0.022 - 0.034 * u - 0.040 * v)                    # brighter towards the light
        g = ndimage.gaussian_filter(self.rng.normal(0, 1, (self.H, self.W)).astype(np.float32), 0.6) * grain
        col = (np.array(colour, np.float32)[None, None, :] + g[..., None]) * (0.55 + 0.45 * diff)[..., None] * lightfall[..., None]
        self.rgb = self.rgb * (1 - m[..., None]) + np.clip(col, 0, 255) * m[..., None]
        return m

    def recess(self, r, colour=GLASS, radius=8, depth=0.55):
        """A window let into a box (the sidecar's display): dark glass, shadowed top-left edge, a faint reflection."""
        m = self._rr_mask(r, radius)
        yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        col = np.empty((self.H, self.W, 3), np.float32)
        col[...] = colour
        col *= (1.0 + 0.9 * np.clip(1 - (yy - r[1]) / (r[3] * 0.9) - (xx - r[0]) / (r[2] * 2.4), 0, 1) ** 2)[..., None]
        inner = ndimage.gaussian_filter(ndimage.shift(1 - m, (5, 4), order=1), 4)
        col *= (1 - depth * inner)[..., None]
        self.rgb = self.rgb * (1 - m[..., None]) + col * m[..., None]
        rim = np.clip(ndimage.gaussian_filter(m, 1.2) - m, 0, 1)                      # a lit lip below / right of the window
        self.rgb += (rim * 60 * (ndimage.shift(m, (-2, -2), order=1) > 0.5))[..., None]

    def shadow(self, cx, cy, r, strength=0.34, blur=5.0, dx=3.0, dy=5.0, rect=None):
        """Contact shadow of a round part (or of a rounded rect `rect` = (w, h, radius)) standing on the face."""
        pad = int(r + blur * 3 + max(abs(dx), abs(dy)) + 4) if rect is None else int(max(rect[0], rect[1]) / 2 + blur * 3 + 8)
        x0, y0 = int(cx) - pad, int(cy) - pad
        x1, y1 = x0 + 2 * pad, y0 + 2 * pad
        X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x1, self.W), min(y1, self.H)
        if X1 <= X0 or Y1 <= Y0:
            return
        yy, xx = np.mgrid[Y0:Y1, X0:X1].astype(np.float32)
        if rect is None:
            m = (np.hypot(xx - cx - dx, yy - cy - dy) <= r).astype(np.float32)
        else:
            m = ((np.abs(xx - cx - dx) <= rect[0] / 2) & (np.abs(yy - cy - dy) <= rect[1] / 2)).astype(np.float32)
        m = ndimage.gaussian_filter(m, blur) * strength
        self.shade[Y0:Y1, X0:X1] = 1 - (1 - self.shade[Y0:Y1, X0:X1]) * (1 - m)

    # ---- print --------------------------------------------------------------------------------------------
    def text(self, x, y, s, size, colour=INK, anchor="mm", wght=800, track=0.25, stroke=0, stroke_fill=None, alpha=255):
        put_text(self.d, (x * PS, y * PS), s, font(size * PS, wght), tuple(colour) + (alpha,), anchor, track * PS,
                 int(round(stroke * PS)), None if stroke_fill is None else tuple(stroke_fill) + (255,))

    def text_arc(self, cx, cy, radius, deg, s, size, colour=INK, wght=800):
        """A short word set on a circle, upright towards the outside (deg clockwise from 12 o'clock)."""
        f = font(size * PS, wght)
        w, h = int(text_w(s, f) + 8 * PS), int(size * PS * 1.5)
        tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((w / 2, h / 2), s, font=f, fill=tuple(colour) + (255,), anchor="mm")
        rot = deg if abs(deg) <= 100 else deg - 180 if deg > 0 else deg + 180        # never upside down
        tile = tile.rotate(-rot, resample=Image.BICUBIC, expand=True)
        a = math.radians(deg - 90)
        px, py = (cx + radius * math.cos(a)) * PS, (cy + radius * math.sin(a)) * PS
        self.ink.alpha_composite(tile, (int(px - tile.width / 2), int(py - tile.height / 2)))

    def line(self, pts, colour=INK, width=1.6, alpha=255):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=tuple(colour) + (alpha,), width=max(1, int(round(width * PS))), joint="curve")

    def dotted(self, pts, colour=INK, dot=1.5, step=5.0):
        """A dotted connector, as between the pedal's buttons."""
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            n = max(1, int(round(math.hypot(xb - xa, yb - ya) / step)))
            for i in range(n + 1):
                x, y = xa + (xb - xa) * i / n, ya + (yb - ya) * i / n
                self.d.ellipse([(x - dot / 2) * PS, (y - dot / 2) * PS, (x + dot / 2) * PS, (y + dot / 2) * PS], fill=tuple(colour) + (255,))

    def dot(self, x, y, r, colour=INK):
        self.d.ellipse([(x - r) * PS, (y - r) * PS, (x + r) * PS, (y + r) * PS], fill=tuple(colour) + (255,))

    def ticks(self, cx, cy, r0, r1, n=21, sweep=150.0, colour=(44, 44, 48), width=1.25):
        for i in range(n):
            a = math.radians(-sweep + 2 * sweep * i / (n - 1) - 90)
            self.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + r1 * math.cos(a), cy + r1 * math.sin(a))], colour, width)

    def stops(self, cx, cy, radius, names, size=12.5, sweep=150.0, r0=None, r1=None):
        """A stepped knob: a tick and a name at each of its positions."""
        n = len(names)
        for i, s in enumerate(names):
            deg = -sweep + 2 * sweep * i / (n - 1)
            a = math.radians(deg - 90)
            if r0:
                self.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + r1 * math.cos(a), cy + r1 * math.sin(a))], (44, 44, 48), 1.5)
            side = "rm" if math.cos(a) < -0.05 else "lm" if math.cos(a) > 0.05 else "mm"
            lift = -7 if abs(deg) > 120 else 0                      # the end stops' names clear the knob's own name
            self.text(cx + radius * math.cos(a), cy + radius * math.sin(a) + lift, s, size, INK, side, 800, 0.1)

    def waves(self, cx, cy, r, s=13.0):
        """The four wave shapes at the corners of SHAPE, as printed on the pedal: ramp, triangle, square, reverse ramp."""
        def at(deg):
            a = math.radians(deg - 90)
            return cx + r * math.cos(a), cy + r * math.sin(a)
        x, y = at(-45)
        self.line([(x - s / 2, y + s / 2), (x + s / 2, y - s / 2), (x + s / 2, y + s / 2)], INK, 1.5)          # ramp up
        x, y = at(45)
        self.line([(x - s / 2, y + s / 2), (x, y - s / 2), (x + s / 2, y + s / 2)], INK, 1.5)                    # triangle
        x, y = at(-135)
        self.line([(x - s / 2, y + s / 2), (x - s / 2, y - s / 2), (x + s / 2, y - s / 2), (x + s / 2, y + s / 2)], INK, 1.5)   # square
        x, y = at(135)
        self.line([(x - s / 2, y + s / 2), (x - s / 2, y - s / 2), (x + s / 2, y + s / 2)], INK, 1.5)          # ramp down

    def rail(self, x0, x1, y, width=11.0):
        self.d.rounded_rectangle([x0 * PS, (y - width / 2) * PS, x1 * PS, (y + width / 2) * PS], radius=width / 2 * PS, fill=RAIL + (255,))

    def pill(self, r, colour=CYAN, round_left=True, round_right=True):
        """A cyan bar (REVERSE on the pedal): flat colour, printed."""
        x, y, w, h = r
        rad = h / 2
        self.d.rounded_rectangle([x * PS, y * PS, (x + w) * PS, (y + h) * PS], radius=rad * PS, fill=tuple(colour) + (255,))
        if not round_left:
            self.d.rectangle([x * PS, y * PS, (x + rad) * PS, (y + h) * PS], fill=tuple(colour) + (255,))
        if not round_right:
            self.d.rectangle([(x + w - rad) * PS, y * PS, (x + w) * PS, (y + h) * PS], fill=tuple(colour) + (255,))

    def frame(self, r, title="", align="left", size=15.0, radius=9.0, notch=None, cut=None, colour=INK, width=1.5, title_dx=0.0):
        """An outlined box whose title sits in a gap of its top line, as round the pedal's effect lists.
        notch = (cx, cy, radius): the box gives way to the selector knob in a concave arc.
        cut = size of a chamfered bottom-left corner (the phrase looper's box)."""
        x, y, w, h = r
        S = PS
        m = Image.new("L", self.ink.size, 0)
        md = ImageDraw.Draw(m)
        lw = max(1, int(round(width * S)))
        md.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=radius * S, outline=255, width=lw)
        if cut:
            md.rectangle([(x - 2) * S, (y + h - cut) * S, (x + cut) * S, (y + h + 2) * S], fill=0)
            md.line([(x * S + lw / 2, (y + h - cut) * S), ((x + cut) * S, (y + h) * S - lw / 2)], fill=255, width=lw)
        if notch:
            nx, ny, nr = notch
            md.ellipse([(nx - nr) * S, (ny - nr) * S, (nx + nr) * S, (ny + nr) * S], fill=0)
            arc = Image.new("L", self.ink.size, 0)
            ImageDraw.Draw(arc).ellipse([(nx - nr) * S, (ny - nr) * S, (nx + nr) * S, (ny + nr) * S], outline=255, width=lw)
            inside = Image.new("L", self.ink.size, 0)
            ImageDraw.Draw(inside).rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=radius * S, fill=255)
            m = Image.composite(arc, m, Image.fromarray((np.asarray(arc) > 0).astype(np.uint8) * np.asarray(inside)))
            md = ImageDraw.Draw(m)
        if title:
            f = font(size * S, 800)
            tw = text_w(title, f, 0.3 * S) / S
            tx = x + 16 + title_dx if align == "left" else x + w - 16 - tw + title_dx if align == "right" else x + (w - tw) / 2 + title_dx
            md.rectangle([(tx - 6) * S, (y - 4) * S, (tx + tw + 6) * S, (y + 4) * S], fill=0)
        self.ink.paste(Image.new("RGBA", self.ink.size, tuple(colour) + (255,)), (0, 0), m)
        self.d = ImageDraw.Draw(self.ink)
        if title:
            self.text(tx, y - 0.5, title, size, colour, "lm", 800, 0.3)

    def paste(self, im, x, y):
        """Print a ready-made RGBA picture (drawn at PS) at 1x position (x, y)."""
        self.ink.alpha_composite(im, (int(round(x * PS)), int(round(y * PS))))
        self.d = ImageDraw.Draw(self.ink)

    def finish(self):
        base = Image.fromarray(np.clip(self.rgb, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        base.alpha_composite(self.ink.resize((self.W, self.H), Image.LANCZOS))
        arr = np.asarray(base, np.float32)
        arr[..., :3] *= (1 - self.shade)[..., None]
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


# ---------------------------------------------------------------------------------------------------------------
# our marks
# ---------------------------------------------------------------------------------------------------------------
STRIPES = [(232, 92, 66), (246, 160, 44), (250, 208, 84), (44, 178, 170), (40, 122, 194)]     # coral, amber, yellow, teal, blue


def emblem(size, wordmark="MINICOSM", ground=FACE, word_px=23.0):
    """Our mark, standing where the maker's striped ball stands on the rail: a small striped world with a record for a
    ring (grooves for orbits) shedding a few grains, the name across it. Drawn at PS; returns an RGBA picture
    (size*2.2 x size*1.3 at 1x) whose centre is the planet's centre."""
    S = PS * 2
    W, H = int(size * 2.2 * S), int(size * 1.3 * S)
    cx, cy = W / 2, H / 2
    R = size * 0.42 * S
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.hypot(dx, dy)
    tilt = math.radians(-18)
    u = dx * math.cos(tilt) + dy * math.sin(tilt)
    v = -dx * math.sin(tilt) + dy * math.cos(tilt)
    # the world: latitude bands, bowed like lines on a ball, with a hair of ground colour between them
    lat = (v + 0.22 * (u * u) / R) / R                                # -1..1 down the ball
    band = (lat + 1.02) / 2.04 * 7.0
    idx = np.clip(np.floor(band), 0, 6).astype(int)
    pal = np.array(STRIPES + STRIPES[:2], np.float32)
    col = pal[idx]
    gapw = np.abs(band - np.round(band))
    col = np.where((gapw < 0.085)[..., None], np.array(ground, np.float32), col)
    shade_ = 1.0 + 0.10 * (-(dx * 0.6 + dy * 0.8) / R)
    rgb = col * shade_[..., None]
    a = np.clip((R - rr) / (0.8 * S) + 0.5, 0, 1)
    # the record: a tilted ring. Behind the world on the far side, in front on the near side.
    ax, bx = R * 1.86, R * 0.50
    e_out = np.hypot(u / ax, v / bx)
    e_in = np.hypot(u / (ax * 0.60), v / (bx * 0.60))
    ring = np.clip((1 - e_out) / 0.02 + 0.5, 0, 1) * np.clip((e_in - 1) / 0.03 + 0.5, 0, 1)
    groove = 0.5 + 0.5 * np.cos(e_out * 58.0)
    rc = np.empty((H, W, 3), np.float32)
    rc[...] = (30, 30, 34)
    rc += (groove ** 6 * 46)[..., None]
    rc += (np.clip(1 - np.abs(np.arctan2(v / bx, u / ax) + 0.9) / 0.5, 0, 1) * 70 * ring)[..., None]      # the sheen across the wax
    near = v > 0
    out_rgb, out_a = _over(rc, ring * (~near), rgb, a)                 # far half of the ring, then the world over it
    out_rgb, out_a = _over(out_rgb, out_a, rc, ring * near)           # near half over the world
    im = _img(out_rgb, out_a)
    d = ImageDraw.Draw(im)
    # grains leaving the groove
    for i in range(5):                                                 # a short trail off the ring's tip
        gx = cx + R * (1.93 + 0.105 * i)
        gy = cy - R * (0.66 + 0.13 * i + 0.012 * i * i)
        g = R * (0.092 - 0.011 * i)
        d.rounded_rectangle([gx - g, gy - g, gx + g, gy + g], radius=g * 0.45, fill=STRIPES[(i + 1) % 5] + (255,))
    im = im.resize((W // 2, H // 2), Image.LANCZOS)                    # now at PS
    d = ImageDraw.Draw(im)
    f = font(word_px * PS, 900)
    put_text(d, (W / 4, H / 4 + 0.5 * PS), wordmark, f, INK + (255,), "mm", 0.9 * PS, int(round(2.6 * PS)), tuple(ground) + (255,))
    put_text(d, (W / 4, H / 4 + 0.5 * PS), wordmark, f, INK + (255,), "mm", 0.9 * PS)
    return im


def crate(size, colour=(200, 202, 206)):
    """The record crate, as a line icon (drawn at PS)."""
    S = PS
    w, h = int(size * 1.5 * S), int(size * 1.2 * S)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = tuple(colour) + (255,)
    lw = max(1, int(round(size * 0.07 * S)))
    x0, x1, y0, y1 = w * 0.08, w * 0.92, h * 0.40, h * 0.94
    d.rounded_rectangle([x0, y0, x1, y1], radius=lw * 1.5, outline=c, width=lw)
    for k in (1, 2):
        yk = y0 + (y1 - y0) * k / 3
        d.line([x0 + lw, yk, x1 - lw, yk], fill=c, width=lw)
    d.rounded_rectangle([w * 0.40, y0 + (y1 - y0) * 0.10, w * 0.60, y0 + (y1 - y0) * 0.24], radius=lw, fill=c)   # the hand hole
    n = 7                                                                                                         # records standing in it
    for i in range(n):
        xr = x0 + lw * 2 + (x1 - x0 - lw * 4) * i / (n - 1)
        top = h * (0.10 + 0.07 * ((i * 5) % 3))
        d.line([xr, top, xr, y0 - lw * 0.5], fill=c, width=lw)
    return im
