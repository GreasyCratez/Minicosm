# Minicosm: design notes

## Face

The 1.2.0 skin (2026-12-10) is drawn after the real pedal's face, by the house pedal-face process.

* **Reference:** three photos of the real pedal, kept outside the plugin in `<sdk>/briefs/Minicosm-ref/` (front,
  detail, angle; `SOURCE.txt` says where they are from). Reference only: nothing is traced, copied or shipped.
* **How it is drawn:** from code. `tools/face_art.py` draws every part (supersampled 4x, lit from the top left, with
  contact shadows and fixed random seeds); `tools/make_skin.py` lays the pages out and writes the skin. No image files
  are kept in the project.
* **The spin, in one sentence:** a mini cosmos pressed on wax: where the maker's striped ball sits on the rail, ours is
  a small striped world with a record for a ring, and GREASYCRATEZ stands under the four lights.

### Part by part

| Part | The real pedal | Ours |
|---|---|---|
| Enclosure | wide white box, satin enamel, soft top-left light | the same proportions (926 x 616 of the screen), same enamel and light |
| Knobs (8) | pale aluminium caps, a narrow knurled side, a short dark notch at the rim, 21 fine ticks | the same; the ticks and the notch are drawn to the photo |
| Knob names | bold black capitals, a grey second legend under each (the SHIFT function) | the same lettering (Montserrat, OFL); under each name stands the **live value** in the same grey |
| SHAPE | four wave glyphs at the corners of the tick ring | the same four glyphs |
| TIME | a ring of cyan segments, legends 1/4 1/2 TAP 2X 4X 8X on the arc | the same ring; the segments of the chosen value burn white-cyan |
| Buttons under TIME | a red-lit SHIFT button over an orange SUBDIV and a cyan-ringed TEMPO, joined by a black T | the same three; the top one is ours: **MPC SYNC** (a plugin has no SHIFT) |
| Selector | a big encoder between four outlined lists (MICRO LOOP, GRANULES, GLITCH, MULTIDELAY), one LED per effect, FWD/REV LED above, a dotted line down to the cyan USER bar | the same; the cyan bar shows the **live effect name**; the boxes are a little taller so a finger hits a name |
| Phrase looper | an outlined box with a cut corner: PRE-FX, LOOPER ONLY, BURST, QUANTIZE lamps, a red button, a cyan REVERSE bar with its button | the same box and parts; asleep, the two buttons keep a breath of their colour |
| Four bar lights | one warm white, three ice blue, the maker's name under them | the same lights (they show the variation; touch one to pick it), **GREASYCRATEZ** under them |
| Footswitches | three chrome switches with hex nuts on a grey rail; TAP / REC-PLAY-DUB at the left, HOLD / STOP-ERASE at the right | the same; the centre one (bypass) wears a ring of light while the effect is on; a small lamp beside HOLD |
| Maker's mark | a striped ball on the rail with the pedal's name across it | our emblem: the striped world with a record ring, MINICOSM across it |
| Outside the pedal | nothing | a matte-black box of ours, marked OURS / NOT ON THE PEDAL: a read-out of what the pedal hides under SHIFT |

EFFECT, SHIFT and LOOPER are the same hardware seen closer on the same enamel. BENT keeps its board (REV GC-25).

### Look-and-fix rounds (photo left, ours right: `briefs/Minicosm-ref/compare.png`)

1. First render. Layout and lettering matched; the frames cut the SHAPE glyphs, LOOP LEVEL and the SYNC legend; a
   strip frame bled under TEMPO. Fixed.
2. Knobs had a dark, wide rim and the footswitches were pale. Redrew the caps (narrow light skirt, bright chamfer) and
   the switches (polished nut with six chamfers, dark bushing, domed button), darker rail.
3. SHIFT and LOOPER: stop names ran into the knob name, texts were cut by frames, RECORD ORDER showed the wrong list
   (two images shared a name). Re-spaced, unique image names.
4. Independent review (a second reader with the photo and every page): glyphs 1 px from a frame, MULTIDELAY touching
   the encoder, the phrase looper's button reading as plain grey, the TIME ring too chunky, pointers too heavy, a
   glow clipped to a square, uneven frame tops on LOOPER. All fixed.

What still differs, on purpose: the read-out box beside the pedal, taller lists, live values in place of the second
legends, our emblem and name. What still differs, not on purpose: the photo's hardware is softer and glossier than
ours, and the real TIME ring is a finer band.

### Not seen on the MPC

Checked offline only: the previews in `docs/skin-preview/`, the SDK validator (0 errors, 0 warnings) and the SDK's
desktop editor (`build/desktop-snap/`). The colours, the size of the lettering and the touch targets have not been
seen on an MPC screen.
