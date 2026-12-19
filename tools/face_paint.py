"""The Minicosm face print (1.3.0): the flat artwork that tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py            writes tools/chassis/face.png (PS px per face pixel)

Lettering and lines only, on the satin pearl white: every part that stands (knobs, lamps, buttons, bar lights,
footswitches) is geometry in the render. Positions are tools/face_geom.py's. The Greasy.wtf mark sits under the four
lights, where the real box carries its maker's name. Fonts: Montserrat (OFL, tools/fonts/).
"""
import sys
from pathlib import Path

from PIL import Image

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_art as fa  # noqa: E402
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

PS = 5
fa.PS = PS
OUT = TOOLS / "chassis"
MARK_INK = (62, 62, 68)


def paint():
    cv = fa.Canvas(seed=7)
    grey = fa.GREY

    # ---- the eight knobs: ticks, names, the grey second legends (what SHIFT turns them into)
    for par, (x, y, label, sub) in G.KNOBS.items():
        if par != "Time":
            cv.ticks(x, y, G.TICK_R0, G.TICK_R1, 21, width=1.5)
            cv.text(x, y + 63, label, 19.0)
            if sub:
                cv.text(x, y + 81, sub, 12.5 if len(sub) > 11 else 13.5, grey, "mm", 700, 0.3)
        if par == "Shape":
            cv.waves(x, y, G.TICK_R1 + 10, 11.0)
    tx, ty = G.KNOBS["Time"][:2]
    for deg, s in zip(G.TIME_ANGLES, G.TIME_NAMES):
        cv.text_arc(tx, ty, 63.0, deg, s, 14.0)
    cv.text(tx, ty + 65, "TIME", 19.0)

    # ---- under TIME: MPC SYNC over SUBDIV / TEMPO
    a, sy, ty2 = G.A, G.SYNC_C[1], G.TMODE_Y
    cv.dotted([(a, ty + 78), (a, sy - 22)], grey, 2.0, 5.0)
    cv.line([(a, sy + 17), (a, ty2)], fa.INK, 2.6)
    cv.line([(G.TMODE_X[0], ty2), (G.TMODE_X[1], ty2)], fa.INK, 2.6)
    cv.text(a + 27, sy - 8, "MPC", 14.5, grey, "lm", 800, 0.3)
    cv.text(a + 27, sy + 9, "SYNC", 14.5, grey, "lm", 800, 0.3)
    cv.text(G.TMODE_X[0], ty2 + 29, "SUBDIV", 14.5, track=0.1)
    cv.text(G.TMODE_X[1], ty2 + 29, "TEMPO", 14.5, track=0.1)

    # ---- the four lists
    for i, (title, r, side, fx) in enumerate(G.LISTS):
        cv.frame(r, title, side, 17.0, 10.0, notch=(G.EX, G.EY, G.ED / 2 + 9), width=1.8, title_dx=0.0)
        for k, name in enumerate(fx):
            x, y = G.list_led(i, k)
            if side == "left":
                cv.text(x + G.LED_R + 7, y, name.upper(), 16.0, fa.INK, "lm", 800, 0.2)
            else:
                cv.text(x - G.LED_R - 7, y, name.upper(), 16.0, fa.INK, "rm", 800, 0.2)

    # ---- the selector column
    bar = G.USER_BAR
    cv.text(G.EX, 82, "FWD/REV", 11.5, grey, "mm", 700, 0.2)
    cv.pill(bar)
    cv.dotted([(G.EX, G.EY + G.ED / 2 + 10), (G.EX, bar[1] + bar[3] / 2), (bar[0] - 4, bar[1] + bar[3] / 2)], fa.INK, 2.0, 5.2)

    # ---- the phrase looper
    cv.frame(G.PL_BOX, "PHRASE LOOPER", "centre", 17.0, 10.0, cut=24, width=1.8)
    for name in ("Pre-FX", "Looper Only"):
        x, y, _ = G.LEDS[name]
        cv.text(x + G.LED_R + 7, y, name.upper(), 15.5, fa.INK, "lm", 800, 0.2)
    for name in ("Burst", "Quantize"):
        x, y, _ = G.LEDS[name]
        cv.text(x - G.LED_R - 7, y, name.upper(), 15.5, fa.INK, "rm", 800, 0.2)
    rev = G.REV_BAR
    cv.pill(rev, round_left=False)
    cv.text(rev[0] + rev[2] / 2 + 8, rev[1] + rev[3] / 2, "REVERSE", 16.0, (255, 255, 255), "mm", 800, 0.6)
    cv.dotted([(G.LOOP_X, 372), (G.LOOP_X, 428)], fa.INK, 2.0, 5.2)

    # ---- the rail, our emblem on it
    cv.rail(G.FL, G.FR, G.FY, 12.0)
    em = fa.emblem(G.EMBLEM[2])
    cv.paste(em, G.EMBLEM[0] - em.width / PS / 2, G.EMBLEM[1] - em.height / PS / 2)

    # ---- the footswitches' names
    cv.text(G.FL - 37, 487, "TAP", 19.0, fa.INK, "lm")
    cv.text(G.FL - 37, 506, "REC/PLAY/DUB", 14.0, grey, "lm", 700, 0.4)
    cv.text(G.FR + 37, 487, "HOLD", 19.0, fa.INK, "rm")
    cv.text(G.FR + 37, 506, "STOP/ERASE", 14.0, grey, "rm", 700, 0.4)
    return cv


def main():
    OUT.mkdir(exist_ok=True)
    cv = paint()
    base = Image.new("RGBA", cv.ink.size, fa.FACE + (255,))
    base.alpha_composite(cv.ink)
    # ---- the mark, where the maker's name sits under the lights (never redrawn or stretched)
    x, y, w = G.MARK
    gc_mark.stamp(base, x * PS, y * PS, w * PS, MARK_INK)
    ox, oy, fw, fh = G.BOX
    base.crop((ox * PS, oy * PS, (ox + fw) * PS, (oy + fh) * PS)).convert("RGB").save(OUT / "face.png", optimize=True)
    print("face.png %d x %d" % (fw * PS, fh * PS))


if __name__ == "__main__":
    main()
