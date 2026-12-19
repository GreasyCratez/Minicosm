# Minicosm for MPC

A granular looper and glitch insert effect for standalone Akai MPCs. Its screen is the pedal itself: white enamel,
aluminium knobs, lit buttons, three footswitches on a rail.

![PEDAL page](docs/screenshots/minicosm.png)

* **Eleven effects, four variations each**, in four groups: micro loop (Mosaic, Seq, Glide), granules (Haze, Tunnel,
  Strum), glitch (Blocks, Interrupt, Arp) and multidelay (Pattern, Warp).
* **Wet path:** pitch modulation, a reverb with four modes and a resonant low-pass filter.
* **Hold sampler** and a **60-second stereo phrase looper** with overdub, undo, reverse and speed.
* **BENT page** (1.1.0): the pedal's circuit board after a circuit bender got to it: a slowed and touched crystal,
  rotting memory bits, a lifted address pin, a loopback wire, a starved supply and cut data lines.
* 50 parameters, 17 programs, five pages. The full manual is [docs/MANUAL.md](docs/MANUAL.md).

The controls follow the layout of a granular pedal ("Microcosm-style"). Not affiliated with or endorsed by the makers
of the original hardware.

## Requirements

* MPC OS 3.10.1 or later.
* On the MPC: **Menu > Preferences > Enhancements (Beta)**. Turn on **Enable Enhancements**, then
  **External Plugin Support**. Restart the MPC.

## Install

**With the OpenMPC Plugin Manager.** The [OpenMPC catalog](https://open-mpc.github.io/) lists Minicosm (id `minicosm`).

1. Install the Plugin Manager on the MPC once. Follow [Install the Plugin Manager](https://open-mpc.github.io/install.html).
2. Open the Plugin Manager on a Plugin track: **External VST Plugins > OpenMPC > Plugin Manager**.
3. Select Minicosm, push **Apply**, and let the MPC restart.

**By hand.**

1. Download `Minicosm-<version>-mpc-sdk.zip` from the [Releases](../../releases) page and unzip it.
2. Copy the folder `GreasyCratez - VST - Minicosm` into the folder `VST2 Plugins` at the root of an MPC drive.
3. Restart the MPC.
4. On a track, add an insert effect: **External VST Plugins > GreasyCratez > Minicosm**.

One folder works on all 32-bit and 64-bit MPCs. To remove the plugin, delete the folder.

## MPC Sample (Knob FX)

Minicosm also runs on the MPC Sample as Knob FX. This was not tested on an MPC Sample.

1. Use firmware 1.4.0 or later.
2. Go to **MIDI Config > Dev Enhancements (Beta)** and turn on **Custom Plug-In Support**.
3. Put the MPC Sample in **SD Card Access** mode. Copy the plugin folder into `VST2 Plugins` on its microSD card.
4. Eject the card on the computer and leave SD Card Access mode. The effect is at the end of the **FX Select** list.

| Knob | Without SHIFT | With SHIFT |
|---|---|---|
| 1 | Activity | Effect |
| 2 | Repeats | Shape |
| 3 | Mix | Space |

All other parameters stay at their default values (the program "Init").

## Look

1.3.0 makes the pedal a 3D object: a ray-traced render of our own model of the box, standing on a butcher-block desk,
with a control deck of ours beside it. The face is the one of 1.2.0 (reference photos and the study are in
[docs/DESIGN.md](docs/DESIGN.md)). Everything is made from code (`tools/face_paint.py`, `tools/render_pedal.py`,
`tools/face_art.py`); nothing is photographed or traced.

* **PEDAL** is the whole pedal in its own proportions: eight machined knobs, TIME in its ring of blue segments, the
  three lit buttons under it, the selector with its four lists, the phrase looper box, the four bar lights and the
  three chrome footswitches on the grey rail. The knobs carry the pedal's grey second legends again. Under it a
  read-out shows everything the pedal hides under SHIFT; beside it the matte-black deck holds the Q-Link columns with
  their values.
* **EFFECT**, **SHIFT** and **LOOPER** are the same hardware seen closer, on the same white enamel, with the same
  knobs and footswitches. Live text is 22 px and touch targets are 48 px or more.
* What is ours on the face: the emblem on the rail (a small striped world with a record for a ring) with the name,
  the Greasy.wtf mark under the bar lights, MPC SYNC on the top button under TIME (the pedal's SHIFT), the live effect
  name on the cyan bar (the pedal's USER slot), and a lamp beside HOLD.
* Lamps show state at a glance: the lit effect name, the bar light of the chosen variation, the ring round the
  bypass footswitch (lit = effect on).

Skin only: the sound, the parameters, the programs and the Knob FX mapping are those of 1.1.0. Built and checked
offline (validator, host_sim, the SDK's desktop editor). Installed on an MPC Key 61 on 2026-12-10; 1.3.0 was
tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-19.

## Pages and Q-Links

Five pages. Each Q-Link bank of four is one frame on the screen. Touch a control to select its bank.
Every page uses columns: the top Q-Link turns the top control of the column.

**PEDAL** (the deck beside the pedal; Program Mode Q-Links use the same banks)

| Bank 1 | Bank 2 | Bank 3 | Bank 4 |
|---|---|---|---|
| Activity | Shape | Filter | Mix |
| Time | Repeats | Space | Loop Level |
| Host Sync (MPC SYNC) | - | - | Variation |
| Time Mode | - | - | Engage (bypass footswitch) |

The pedal itself answers a finger too: drag a knob, tap a lamp button or a footswitch. To pick an effect there, drag
the selector or either pair of lists, or double tap them (since 1.3.0 a single effect name is tapped on the EFFECT
page). Touch only on this page: the selector, FWD/REV and the phrase looper (their Q-Links are on EFFECT and LOOPER),
and the TAP and HOLD footswitches (touch only on every page since 1.2.0; in 1.1.0 they sat on PEDAL banks 1 and 4).

**EFFECT** (the selector, close up)

| Bank 1 | Bank 2 | Bank 3 |
|---|---|---|
| Exp Target | FWD/REV | Tempo |
| Expression | Effect | Time Mode |
| Output | Variation | Host Sync |

**SHIFT** (the second functions of the knobs, then the global configuration)

| Bank 1 | Bank 2 | Bank 3 | Bank 4 |
|---|---|---|---|
| Tempo | Mod Freq | Resonance | Effect Volume |
| Loop Speed | Mod Depth | Reverb Time | Fade Time |
| Input Mode | Host Sync | Bypass Style | Output |
| Input Level | Looper Order | Looper Shape | - |

**LOOPER** (columns since 1.2.0)

| Bank 1 | Bank 2 | Bank 3 | Bank 4 |
|---|---|---|---|
| Rec/Play/Dub | Pre-FX | Loop Level | Phrase Looper |
| Stop | Looper Only | Loop Speed | Looper Order |
| Erase | Burst | Fade Time | Looper Shape |
| Undo | Quantize | Loop Reverse | - |

**BENT** (the circuit-bent board, REV GC-25: one column of panels on each side of the board)

| Bank 1 | Bank 2 |
|---|---|
| Xtal | Finger |
| Bit Rot | Starve |
| Ghost | RAM |
| Loopback | Bend |

| PEDAL | EFFECT | SHIFT |
|---|---|---|
| ![](docs/skin-preview/Minicosm%20-%20PEDAL.png) | ![](docs/skin-preview/Minicosm%20-%20EFFECT.png) | ![](docs/skin-preview/Minicosm%20-%20SHIFT.png) |

| LOOPER | BENT |
|---|---|
| ![](docs/skin-preview/Minicosm%20-%20LOOPER.png) | ![](docs/skin-preview/Minicosm%20-%20BENT.png) |

## BENT

The last page is the pedal's board with bends wired in. **Bend** is the master toggle: down, the plugin is the stock
pedal, sample for sample (tested against the 1.0.0 engine); up, the six knobs and the RAM switch act. Each is 0 at 0 %.

| Control | The bend | What you hear |
|---|---|---|
| Xtal | a pot across the DSP's crystal | everything runs slower: grains drop up to an octave, steps stretch, the wet path aliases |
| Bit Rot | a memory data line bridged to a noisy pad | random bit flips in the capture memory: crackle and glints |
| Ghost | an address pin lifted on a clip | for moments nothing new is recorded: grains replay stale memory |
| Loopback | a wire from the codec output back to its input | the wet signal goes round into the memory again: flurries |
| Finger | brass contacts on the crystal's load caps | the clock wanders as if touched: pitch and timing drift |
| Starve | a pot in the 3.3 V supply | the wet path sags with level, then sputters out |
| RAM | cut data lines | the capture memory's word size: 16 bit (stock), 12 bit, 8 bit |

The five "Bent: ..." programs (13-17) start from these.
While Bend is on and a bend is set, a gentle soft limiter keeps the output under full scale (untouched below
about -2 dB); it never runs with Bend off.

## Tested on

| Version | Device | MPC OS | Date |
|---|---|---|---|
| 1.0.0 | MPC Key 61 | 3.10.1.12 | 2026-12-05 |

The same list is in [tested.json](tested.json). It was not tested on a 64-bit MPC or on an MPC Sample.
1.2.1 was tested on 2026-12-14 and 1.3.0 (3D skin) on 2026-12-19, both on an MPC Key 61.

## CPU

Measured on the build PC (x86-64, 48 kHz, 256-frame blocks, tests/bent_test.cpp): about 1-1.5 % of one core on
average over the 17 programs, 2-3.5 % for the heaviest (Bent: Snow Globe). Expect several times that on an MPC's ARM
cores; check the MPC's CPU meter on 32-bit devices.

## Build from source

Put this folder in `<sdk>/plugins/` of Akai's MPC Plugin SDK, then run `python tools/build_all.py`.
It runs the DSP tests (`tools/run_tests.py`: engine tests, BENT bit-identity and program checks), builds native +
arm32 + arm64 with Zig, draws the skin (`tools/make_skin.py` lays the pages out, `tools/face_art.py` draws them; the BENT board comes from
`tools/bent_board.py` + `tools/bent_spec.py`), validates and runs host_sim. Needs Python with Pillow, numpy and scipy.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT, Copyright (c) 2026 GreasyCratez ([LICENSE](LICENSE)).

* MPC Plugin SDK framework by inMusic: MIT licence. The plugin folder carries this licence in `Content/LICENSES.txt`.
* Fonts Montserrat, Barlow Semi Condensed and Sedgwick Ave / Sedgwick Ave Display: SIL Open Font License
  ([tools/fonts/OFL-Montserrat.txt](tools/fonts/OFL-Montserrat.txt), [tools/fonts/OFL.txt](tools/fonts/OFL.txt),
  [tools/fonts/OFL-SedgwickAve.txt](tools/fonts/OFL-SedgwickAve.txt)).
  They are baked into the page images and the offline previews; no font file ships in the plugin.
* The DSP, artwork and programs are original work. They use no code, graphics or data from another product.

## Changes

* **1.3.0** (2026-12-18): new 3D skin. PEDAL is a rendered pedal on a butcher-block desk with a control deck beside it
  and a read-out under it; EFFECT, SHIFT and LOOPER use the same knobs and footswitches, with larger text and touch
  targets; the Greasy.wtf mark. On PEDAL the effect names are no longer separate tap targets (drag or double tap; tap
  them on EFFECT). No change to the sound, the parameters, the programs, the Q-Links or the Knob FX mapping. Built and
  checked offline; tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-19.
* **1.2.1** (2026-12-13): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **1.2.0** (2026-12-10): new skin. PEDAL, EFFECT, SHIFT and LOOPER redrawn after the real pedal's face, from code
  (`tools/face_art.py`); a read-out box of ours beside the pedal. Q-Links: PEDAL bank 1 is now Activity, Time, Host
  Sync, Time Mode; FWD/REV and Phrase Looper are touch-only on PEDAL (Q-Links on EFFECT and LOOPER); Tap and Hold are
  touch-only everywhere; LOOPER moved from rows to columns.
  No change to the sound, the parameters, the programs or the Knob FX mapping. Not seen on an MPC yet.
* **1.1.0** (2026-12-05): BENT page (REV GC-25, two Q-Link columns): eight `b_*` parameters appended (Xtal, Bit Rot, Ghost, Loopback,
  Finger, Starve, RAM, Bend), five "Bent: ..." programs (13-17); Bend Off is bit-identical to 1.0.0. Choice controls
  open the knob overlay instead of the menu overlay. Existing parameters, programs, Knob FX mapping and the look of the
  four pages are unchanged.
* **1.0.0** (2026-12-05): first release. Four pages (PEDAL, EFFECT, SHIFT, LOOPER), 42 parameters, 12 programs.
