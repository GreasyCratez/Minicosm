# Minicosm manual

Minicosm is a granular looper and glitch insert effect for standalone Akai MPCs. It records the last 20 seconds of
its input into a capture buffer. The selected effect plays short parts of this buffer back as loops, grains, glitches
or delay taps. The wet signal then goes through pitch modulation, a reverb and a resonant low-pass filter. A phrase
looper of 60 seconds sits before or after the effect.

## Signal flow

```
IN --+--> [+ loop if PRE-FX] -> (HOLD) -> capture buffer -> EFFECT -> MODULATION -> REVERB -> FILTER
     |                                                                                      |
     +--> dry ------------------------------------------------------------------------> MIX
                                                                                            |
                                                                      [+ loop if POST-FX] -> OUT
```

The effect, the modulation, the reverb and the filter change the wet path only. The dry signal goes to MIX directly.

## Switches that act as footswitches

Tap, Rec/Play/Dub, Stop, Erase and Undo are switches. **Each change of the switch is one press.** On or off has no
meaning of its own. Example: to tap the tempo four times, touch TAP four times.

## Page PEDAL

The whole pedal as a 3D object, with our control deck beside it. The deck's four columns are the Q-Links (Program Mode
uses the same): Activity, Time, MPC SYNC and Time Mode; Shape and Repeats; Filter and Space; Mix, Loop Level,
Variation and the effect on / off key. The pedal answers a finger too: drag a knob, tap a button, lamp or footswitch.
To pick an effect on this page, drag the selector or either pair of lists, or double tap them; a single name is tapped
on the EFFECT page. FWD/REV and the phrase looper have their Q-Links on the EFFECT and LOOPER pages; the TAP and HOLD
footswitches are touch only. The read-out under the pedal shows the values the pedal keeps under SHIFT (change them on
the SHIFT page).

| Control | Range | Default | Function |
|---|---|---|---|
| Activity | 0-100 % | 50 % | How much happens: density, number of layers, variety. The meaning changes with the effect (see "Effects"). |
| Time | 1/4, 1/2, Tap, 2X, 4X, 8X | Tap | In SUBDIV mode: the step length as a part or a multiple of the tapped quarter note. Small values give long loops; 8X gives fast blips. |
| Time Mode | Subdiv, Tempo | Subdiv | Subdiv: TIME selects a subdivision. Tempo: the Tempo control (page SHIFT or EFFECT) sets the tempo. |
| Tap | switch | - | Tap tempo (the left footswitch). Each change is one tap. The plugin ignores taps while Host Sync follows the MPC. |
| Host Sync | Off, On | On | The red button above SUBDIV and TEMPO (MPC SYNC). On: the plugin follows the MPC's tempo. Same as on SHIFT. |
| Shape | 0-100 % | Square | The volume contour of each event: Square, Ramp Up, Triangle, Ramp Down, with smooth steps between them. In GLIDE it sets the pitch glide pattern. |
| Repeats | 0-100 % | 50 % | How long the effect continues: loop life, feedback, chain length. |
| FWD/REV | Forward, Reverse | Forward | Plays the effect material forward or in reverse. |
| Filter | Closed, 20 Hz-20 kHz, Open | Open | Resonant 24 dB low-pass filter on the wet signal. Fully down closes the wet path. |
| Space | 0-100 % | 30 % | Reverb amount. At 100 % the wet path is reverb only. |
| Phrase Looper | Off, On | Off | Turns the phrase looper on. Turning it on clears the hold buffer. Turning it off fades the loop out and stops it. |
| Engage | Off, On | On | The bypass footswitch (the centre one). Its ring of light is lit while the effect is on. Bypass Style sets what bypass does. |
| Mix | 0-100 % | 50 % | Dry and wet level. At 50 % both are at full level. At 100 % only the wet signal is heard. |
| Loop Level | -inf to +5.0 dB | +0.0 dB (75 %) | Playback level of the phrase looper. |
| Variation | A, B, C, D | A | The variation of the selected effect. The four bar lights show it. Touch a light to select it. |
| Hold | Off, On | Off | Hold sampler (the right footswitch; the lamp beside HOLD is lit while it holds). It freezes the last part of the audio and feeds it to the effect again and again. Live audio passes dry on top. Not available while the phrase looper is on. |

The cyan bar under the selector shows the name of the selected effect.

## Page EFFECT

The effect selector. Touch an effect name to select it, or turn the Effect control.

| Control | Range | Default | Function |
|---|---|---|---|
| Exp Target | Off, Activity, Shape, Filter, Mix, Repeats, Space, Loop Level | Off | The control that Expression moves. |
| Expression | 0-100 % | 0 % | A virtual expression pedal. It moves the target control across its full range. |
| Output | -24 to +12 dB | 0.0 dB | Output level after everything. |
| FWD/REV | Forward, Reverse | Forward | Same as on PEDAL. |
| Effect | 11 effects | Mosaic | The effect. |
| Variation | A, B, C, D | A | Same as on PEDAL. |
| Tempo | 30-300 BPM | 120.0 BPM | The tempo in TEMPO mode. Tap and the MPC transport also set the tempo. |
| Time Mode | Subdiv, Tempo | Subdiv | Same as on PEDAL. |
| Host Sync | Off, On | On | On: while the MPC plays, the plugin follows the MPC tempo and beat. Tap has no effect then. |

## Page SHIFT

The second functions of the pedal knobs (top two rows), then the global configuration (bottom).

| Control | Range | Default | Function |
|---|---|---|---|
| Tempo | 30-300 BPM | 120.0 BPM | The tempo in TEMPO mode. |
| Loop Speed | 1/4 x to 4 x | 1.00 x | Phrase looper speed. The pitch follows the speed, as on tape. |
| Mod Freq | 0-100 % | 35 % | Rate of the pitch modulation, about 0.08 Hz to 12.6 Hz. |
| Mod Depth | Off to +-70 cents | Off | Depth of the pitch modulation. |
| Resonance | 0-100 % | 20 % | Resonance of the low-pass filter. |
| Reverb Time | A Bright Room, B Dark Medium, C Large Hall, D Ambient | B Dark Medium | Reverb mode. |
| Effect Volume | -inf to +9 dB | +0.0 dB (75 %) | Level of the wet signal. |
| Fade Time | Instant to 10 s | Instant | Fade in and fade out time of the phrase looper. |
| Input Mode | Mono, Stereo | Mono | Mono: left and right are added before the effect. Stereo: the effect keeps the two channels. |
| Input Level | Instrument, Line | Line | Instrument adds 6 dB before the effect. |
| Host Sync | Off, On | On | Same as on EFFECT. |
| Looper Order | Rec>Play>Dub, Rec>Dub>Play | Rec>Play>Dub | What the second press of Rec/Play/Dub does after a recording. |
| Bypass Style | Buffered, Trails, True Bypass | Buffered | Buffered: bypass stops the effect and the loop with a short fade. Trails: the effect tails ring out and the loop fades out. True Bypass: a hard switch with no fade. |
| Looper Shape | Fade In/Out, Fade In, Fade Out | Fade In/Out | Which fades the looper applies (length: Fade Time). |
| Output | -24 to +12 dB | 0.0 dB | Same as on EFFECT. |

## Page LOOPER

The phrase looper: 60 seconds, stereo, one base loop and one overdub layer. Turn on Phrase Looper first.

| Control | Range | Default | Function |
|---|---|---|---|
| Rec/Play/Dub | switch | - | Each press: record, then play or overdub (Looper Order sets which comes second). |
| Stop | switch | - | Stops the loop. |
| Erase | switch | - | Erases the loop. |
| Undo | switch | - | Clears all overdubs. |
| Pre-FX | Off, On | Off | On: the loop plays into the effect like live input. Off: the looper records the output of the effect. |
| Looper Only | Off, On | Off | Mutes the granular and delay effects. Modulation, reverb and filter stay on. |
| Burst | Off, On | Off | On: Rec/Play/Dub records while the switch is on and plays when you turn it off. Each new burst replaces the loop. |
| Quantize | Off, On | Off | Rounds the loop length to the nearest beat. The effect clock restarts with the recording. |
| Loop Level | -inf to +5.0 dB | +0.0 dB | Same as on PEDAL. |
| Loop Speed | 1/4 x to 4 x | 1.00 x | Same as on SHIFT. |
| Fade Time | Instant to 10 s | Instant | Same as on SHIFT. |
| Loop Reverse | Off, On | Off | Plays the loop in reverse. |
| Phrase Looper | Off, On | Off | Same as on PEDAL (LOOPER ON). |
| Looper Order | Rec>Play>Dub, Rec>Dub>Play | Rec>Play>Dub | Same as on SHIFT (RECORD ORDER). |
| Looper Shape | Fade In/Out, Fade In, Fade Out | Fade In/Out | Same as on SHIFT (FADES). |

## Effects

| Effect | What it does | A | B | C | D |
|---|---|---|---|---|---|
| Mosaic | Overlapping loops at different speeds. Activity sets the number of loops. | 1x + 2x | 1x + 1/2x | all 2x | 1/2x, 1x, 2x, 4x |
| Seq | Short samples put in a new order as rhythms. | shuffled | normal and half speed | layers with filter sweeps | interlocking layers |
| Glide | Loops that change in pitch. Activity sets the glide rate, Shape the glide pattern. | 1/2x to 1x | 1/2x to 2x | 1x to 2x | both directions |
| Haze | Clusters of grains. Activity sets density and spread. | stretched, diffused | many random grains | 1x + 2x grains | 1x + 1/2x grains |
| Tunnel | Micro-loops that become drones. Activity sets the modifier depth, Repeats the decay. | loop length moves | sub-octave and filter sweep | resonant band-pass filters | notes compress the loop |
| Strum | Chains of recent notes. Activity sets the density. | repeats the last note | phasing copies | cascading chains | chains + 2x grains |
| Blocks | Your playing starts glitches. Activity sets the variation. | new order + note bursts | pitch-shifted | filtered, overlapping, softer | pitch + bit reduction |
| Interrupt | Glitches cut into your playing. Repeats sets how often. | stutters in a new order | pitch-shifted samples | filter sweeps + echoes | bit reduction, strong |
| Arp | Notes played as arpeggios. Activity sets the number of steps. | recent notes in turn | pitch patterns | random filter per step | bit reduction |
| Pattern | Delay taps. Activity sets the number of taps, Repeats the feedback, Shape the contour across the taps. | straight | syncopated | triplets | dotted, irregular |
| Warp | Delay taps with processing. | envelope filter per tap | resonant band-pass per tap | pitch-shifted taps | taps fade into 2x grains |

## Page BENT

The pedal's circuit board, with bends wired in (REV GC-25). Q-Links in two columns: Xtal, Bit Rot, Ghost, Loopback
(left) / Finger, Starve, RAM, Bend (right). With Bend off the plugin is the stock pedal, sample for sample; the bend knobs then do
nothing. With Bend on, each bend at 0 % (and RAM at 16 bit) also leaves the sound unchanged.

| Control | Range | Default | Function |
|---|---|---|---|
| Xtal | 0-100 % | 0 % | Slows the DSP's clock: grains and loops drop by up to an octave, rhythmic steps stretch, the wet path sample-and-holds (aliasing). |
| Bit Rot | 0-100 % | 0 % | Random bit flips in the 20 s capture memory: crackles and bright glints in what the grains read. |
| Ghost | 0-100 % | 0 % | For random stretches nothing new is written to the capture memory: the grains replay older audio. |
| Loopback | 0-100 % | 0 % | Feeds the wet output back into the capture memory (soft-limited): flurries that build up. |
| Finger | 0-100 % | 0 % | A wandering clock, as if a finger were on the crystal: pitch and timing drift up to about 90 cents. |
| Starve | 0-100 % | 0 % | A starved supply: the wet path sags when it is loud, then sputters and cuts out briefly. |
| RAM | 16 bit / 12 bit / 8 bit | 16 bit | Word size of the capture memory. 16 bit is stock. |
| Bend | Off / On | Off | Switches all bends in. Off = stock. |

## Programs

| # | Name | Effect |
|---|---|---|
| 1 | Init | Mosaic A, all controls at default |
| 2 | Glass Garden | Haze B |
| 3 | Octave Rain | Mosaic D |
| 4 | Broken Clock | Blocks D |
| 5 | Tape Taps | Warp C |
| 6 | Shuffle Seq | Seq A |
| 7 | Slow Glide | Glide B |
| 8 | Sub Tunnel | Tunnel B |
| 9 | Pointillist | Strum C |
| 10 | Interrupted | Interrupt A |
| 11 | Crushed Arp | Arp D |
| 12 | Dotted Pattern | Pattern B |
| 13 | Bent: Snow Globe | Haze A, Bend on: Xtal 25 %, Finger 55 % |
| 14 | Bent: Bit Blizzard | Blocks D, Bend on: Bit Rot 55 %, Ghost 25 %, RAM 8 bit |
| 15 | Bent: Flurry Loop | Mosaic B, Bend on: Loopback 45 %, Starve 30 % |
| 16 | Bent: Dead Battery | Arp C, Bend on: Starve 70 %, Xtal 55 %, RAM 12 bit |
| 17 | Bent: Stale Memory | Tunnel A, Bend on: Ghost 60 %, Finger 30 % |

## Procedures

**Set the tempo by tapping**

1. Make sure that Host Sync is off, or that the MPC does not play.
2. Set Time Mode to Subdiv.
3. Touch TAP on the beat four times. The tempo moves to the tapped tempo.

**Freeze a sound and play over it**

1. Make sure that Phrase Looper is off.
2. Play the sound into the effect.
3. Turn on HOLD. The effect now uses only the held audio.
4. Play on top. Your live playing passes dry.
5. Turn off HOLD to release the held audio.

**Record a loop and add an overdub**

1. Turn on Phrase Looper.
2. Touch REC / PLAY / DUB to start recording.
3. Touch REC / PLAY / DUB again at the end of the phrase. The loop plays (with Rec>Play>Dub).
4. Touch REC / PLAY / DUB to overdub. Touch it again to stop the overdub.
5. Touch UNDO to remove all overdubs. Touch ERASE to remove the loop.

**Use the effect on a loop**

1. Turn on Pre-FX on page LOOPER.
2. Record a loop. The loop now plays into the effect like live input.

## Limits and CPU

* Effects receive no MIDI on the MPC. Use the Q-Links and the screen.
* At most 32 grains or voices play at the same time.
* Each instance uses about 55 MB of memory at 48 kHz: 20 s of capture buffer and 60 s x 2 layers of looper.
  Use few instances on one project.
* CPU: in the SDK's host simulator on a desktop computer, about 0.9 % of one core on average (1.1.0's BENT test: about
  1-1.5 % average over the 17 programs, up to 3.5 % for Bent: Snow Globe). The CPU load on an MPC was not measured. Haze B and Warp D use the most CPU; the micro-loop and glitch effects use the least.
* The plugin reports no tail length: the looper, Hold and long reverbs can continue without end.
