// Minicosm.cpp - Minicosm, a granular looper and glitch effect for standalone Akai MPC hardware (MPC Plugin SDK).
// Copyright (c) 2026 GreasyCratez. MIT licence (see LICENSE).
//
// This file is the glue: it declares the parameters, the built-in programs and the value text, and hands the
// audio to mz::Engine (src/dsp/, plain C++ with no framework dependency).
//
// Signal path (see src/dsp/Engine.h):
//
//   IN -> [+ loop if PRE-FX] -> (HOLD) -> capture buffer -> EFFECT -> MODULATION -> REVERB -> FILTER
//      -> MIX with the dry signal -> [+ loop if POST-FX] -> OUT
//
// BENT (1.1.0, the last page): eight b_* parameters appended at the end. With Bend off, Engine::chunk() runs the
// 1.0.0 code path untouched (tests/bent_test.cpp checks it is bit-identical); with Bend on, the bends act on the
// capture memory writes (Bit Rot, Ghost, RAM), the DSP clock (Xtal, Finger) and the wet path (Loopback, Starve).
//
// Never reorder or remove parameters: projects and the MPC Sample knob mapping refer to them by index.
//
// Footswitch actions (Tap, Rec/Play/Dub, Stop, Erase, Undo) are switches: every flip is one press.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "dsp/Engine.h"

#include <initializer_list>
#include <utility>

class Minicosm : public mpc::Plugin
{
public:
    enum Params
    {
        // ---- page 1: the pedal face
        kActivity, kTime, kEffect, kTempo,
        kShape, kRepeats, kVariation, kTimeMode,
        kFilter, kSpace, kFxReverse, kLooper,
        kMix, kLoopLevel, kHold, kEngage,
        // ---- page 2: SHIFT functions and looper configuration
        kExpression, kLoopSpeed, kExpTarget, kOutput,
        kModFreq, kModDepth, kPreFx, kLooperOnly,
        kResonance, kReverbMode, kBurst, kQuantize,
        kEffectVolume, kFadeTime, kLoopReverse, kHostSync,
        // ---- page 3: footswitch actions and Global Configuration
        kTap, kRecPlayDub, kStop, kErase,
        kUndo, kInputMode, kInputLevel, kLooperShape,
        kBypassStyle, kLooperOp,
        // ---- BENT page (1.1.0, appended): the circuit bends, all inert while Bend is off
        kBXtal, kBRot, kBGhost, kBLoop,
        kBFinger, kBStarve, kBRam, kBend,
        kNumParams
    };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Minicosm";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('G', 'c', 'M', 'c');   // == "uid" in plugin.json
        i.version = 12010;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.latencySamples = 0;
        i.tailSamples = 0;   // unknown: the looper, hold and the long reverbs can ring indefinitely
        return i;
    }

    Minicosm() : mpc::Plugin (makeInfo())
    {
        using namespace mpc;

        // ---- page 1 ------------------------------------------------------------------------
        // Parameter 0 is nudged by the MPC on every load; ACTIVITY is only read per block, so that is harmless.
        addParam (floatParam  ("activity", "Activity", 0, 100, 50, "%", 0));           // density / complexity
        addParam (choiceParam ("subdiv",   "Time", { "1/4", "1/2", "Tap", "2X", "4X", "8X" }, 2));
        addParam (choiceParam ("effect",   "Effect", { "Mosaic", "Seq", "Glide", "Haze", "Tunnel", "Strum",
                                                      "Blocks", "Interrupt", "Arp", "Pattern", "Warp" }, 0));
        addParam (floatParam  ("tempo",    "Tempo", 30, 300, 120, "BPM", 1, 0.5f));      // TIME in TEMPO mode

        addParam (floatParam  ("shape",    "Shape", 0, 100, 0, "%", 0));               // square, ramp up, triangle, ramp down
        addParam (floatParam  ("repeats",  "Repeats", 0, 100, 50, "%", 0));            // how long the effect goes on
        addParam (choiceParam ("variation","Variation", { "A", "B", "C", "D" }, 0));
        addParam (choiceParam ("timeMode", "Time Mode", { "Subdiv", "Tempo" }, 0));    // the SELECT button

        addParam (floatParam  ("filter",   "Filter", 0, 100, 100, "%", 0));            // resonant low-pass, fully up = open
        addParam (floatParam  ("space",    "Space", 0, 100, 30, "%", 0));              // reverb amount
        addParam (choiceParam ("fxReverse","FWD/REV", { "Forward", "Reverse" }, 0));
        addParam (boolParam   ("looper",   "Phrase Looper", false));

        addParam (floatParam  ("mix",      "Mix", 0, 100, 50, "%", 0));                // fully up = no dry
        addParam (floatParam  ("loopLevel","Loop Level", 0, 100, 75, "%", 0));
        addParam (boolParam   ("hold",     "Hold", false));                           // hold sampler
        addParam (boolParam   ("engage",   "Engage", true));                          // the bypass footswitch

        // ---- page 2 ------------------------------------------------------------------------
        addParam (floatParam  ("expression", "Expression", 0, 100, 0, "%", 0));        // a virtual expression pedal
        addParam (logParam    ("loopSpeed",  "Loop Speed", 0.25f, 4.0f, 1.0f, "x", 2));
        addParam (choiceParam ("expTarget",  "Exp Target", { "Off", "Activity", "Shape", "Filter", "Mix", "Repeats", "Space", "Loop Level" }, 0));
        addParam (floatParam  ("output",     "Output", -24, 12, 0, "dB", 1));

        addParam (floatParam  ("modFreq",    "Mod Freq", 0, 100, 35, "%", 0));
        addParam (floatParam  ("modDepth",   "Mod Depth", 0, 100, 0, "%", 0));
        addParam (boolParam   ("preFx",      "Pre-FX", false));
        addParam (boolParam   ("looperOnly", "Looper Only", false));

        addParam (floatParam  ("resonance",  "Resonance", 0, 100, 20, "%", 0));
        addParam (choiceParam ("reverbMode", "Reverb Time", { "A Bright Room", "B Dark Medium", "C Large Hall", "D Ambient" }, 1));
        addParam (boolParam   ("burst",      "Burst", false));
        addParam (boolParam   ("quantize",   "Quantize", false));

        addParam (floatParam  ("effectVolume", "Effect Volume", 0, 100, 75, "%", 0));
        addParam (floatParam  ("fadeTime",   "Fade Time", 0, 10, 0, "s", 2, 0.4f));
        addParam (boolParam   ("loopReverse","Loop Reverse", false));
        addParam (boolParam   ("hostSync",   "Host Sync", true));

        // ---- page 3 ------------------------------------------------------------------------
        addParam (boolParam   ("tap",        "Tap", false));
        addParam (boolParam   ("recPlayDub", "Rec/Play/Dub", false));
        addParam (boolParam   ("stop",       "Stop", false));
        addParam (boolParam   ("erase",      "Erase", false));
        addParam (boolParam   ("undo",       "Undo", false));
        addParam (choiceParam ("inputMode",  "Input Mode", { "Mono", "Stereo" }, 0));
        addParam (choiceParam ("inputLevel", "Input Level", { "Instrument", "Line" }, 1));
        addParam (choiceParam ("looperShape","Looper Shape", { "Fade In/Out", "Fade In", "Fade Out" }, 0));
        addParam (choiceParam ("bypassStyle","Bypass Style", { "Buffered", "Trails", "True Bypass" }, 0));
        addParam (choiceParam ("looperOp",   "Looper Order", { "Rec>Play>Dub", "Rec>Dub>Play" }, 0));

        // ---- BENT page (1.1.0) -----------------------------------------------------------------
        // The board inside the pedal after a circuit bender got to it. Bend is the master: while it is off the
        // output is bit-identical to 1.0.0, whatever the bend knobs say. Each knob at 0 does nothing.
        addParam (floatParam  ("b_xtal",     "Xtal", 0, 100, 0, "%", 0));        // crystal pot: the DSP clock runs slow
        addParam (floatParam  ("b_bitrot",   "Bit Rot", 0, 100, 0, "%", 0));     // random bit flips in the capture memory
        addParam (floatParam  ("b_ghost",    "Ghost", 0, 100, 0, "%", 0));       // lifted address line: stale memory
        addParam (floatParam  ("b_loopback", "Loopback", 0, 100, 0, "%", 0));    // wet output bodged into the memory
        addParam (floatParam  ("b_finger",   "Finger", 0, 100, 0, "%", 0));      // finger on the clock's timing cap
        addParam (floatParam  ("b_starve",   "Starve", 0, 100, 0, "%", 0));      // starved supply: sag and sputter
        addParam (choiceParam ("b_ram",      "RAM", { "16 bit", "12 bit", "8 bit" }, 0));   // capture word size
        addParam (boolParam   ("b_bend",     "Bend", false));                    // the master toggle (off = stock)

        if (numParams() != kNumParams) mpc::log ("Minicosm: parameter count mismatch");

        // ---- built-in programs -------------------------------------------------------------
        addPreset ("Init", {});
        addPreset ("Glass Garden",  { { kEffect, 3 }, { kVariation, 1 }, { kActivity, 66 }, { kRepeats, 72 }, { kShape, 67 }, { kSpace, 55 },
                                      { kReverbMode, 3 }, { kMix, 55 }, { kFilter, 86 }, { kModDepth, 20 }, { kModFreq, 30 } });
        addPreset ("Octave Rain",   { { kEffect, 0 }, { kVariation, 3 }, { kActivity, 62 }, { kShape, 33 }, { kSpace, 40 }, { kReverbMode, 2 }, { kModDepth, 25 } });
        addPreset ("Broken Clock",  { { kEffect, 6 }, { kVariation, 3 }, { kActivity, 70 }, { kRepeats, 40 }, { kTime, 4 }, { kSpace, 20 },
                                      { kReverbMode, 0 }, { kMix, 60 } });
        addPreset ("Tape Taps",     { { kEffect, 10 }, { kVariation, 2 }, { kRepeats, 55 }, { kSpace, 35 }, { kModDepth, 35 }, { kModFreq, 25 },
                                      { kFilter, 80 }, { kResonance, 40 } });
        addPreset ("Shuffle Seq",   { { kEffect, 1 }, { kVariation, 0 }, { kActivity, 75 }, { kRepeats, 65 }, { kShape, 15 }, { kSpace, 20 } });
        addPreset ("Slow Glide",    { { kEffect, 2 }, { kVariation, 1 }, { kActivity, 30 }, { kShape, 67 }, { kTime, 1 }, { kSpace, 45 }, { kReverbMode, 2 } });
        addPreset ("Sub Tunnel",    { { kEffect, 4 }, { kVariation, 1 }, { kActivity, 55 }, { kRepeats, 75 }, { kSpace, 50 }, { kReverbMode, 3 }, { kMix, 60 } });
        addPreset ("Pointillist",   { { kEffect, 5 }, { kVariation, 2 }, { kActivity, 70 }, { kRepeats, 60 }, { kShape, 100 }, { kTime, 3 }, { kSpace, 35 } });
        addPreset ("Interrupted",   { { kEffect, 7 }, { kVariation, 0 }, { kActivity, 60 }, { kRepeats, 45 }, { kMix, 100 }, { kSpace, 15 } });
        addPreset ("Crushed Arp",   { { kEffect, 8 }, { kVariation, 3 }, { kActivity, 80 }, { kRepeats, 55 }, { kShape, 100 }, { kTime, 3 }, { kSpace, 25 } });
        addPreset ("Dotted Pattern",{ { kEffect, 9 }, { kVariation, 1 }, { kActivity, 70 }, { kRepeats, 60 }, { kSpace, 30 }, { kFilter, 75 } });
        // ---- BENT programs (1.1.0, appended)
        addPreset ("Bent: Snow Globe",  { { kEffect, 3 }, { kVariation, 0 }, { kActivity, 55 }, { kRepeats, 50 }, { kSpace, 50 }, { kReverbMode, 3 },
                                          { kMix, 50 }, { kBend, 1 }, { kBXtal, 25 }, { kBFinger, 55 } });
        addPreset ("Bent: Bit Blizzard",{ { kEffect, 6 }, { kVariation, 3 }, { kActivity, 65 }, { kRepeats, 50 }, { kSpace, 20 }, { kMix, 55 },
                                          { kBend, 1 }, { kBRot, 55 }, { kBRam, 2 }, { kBGhost, 25 } });
        addPreset ("Bent: Flurry Loop", { { kEffect, 0 }, { kVariation, 1 }, { kActivity, 55 }, { kRepeats, 45 }, { kSpace, 35 }, { kMix, 50 },
                                          { kBend, 1 }, { kBLoop, 45 }, { kBStarve, 30 } });
        addPreset ("Bent: Dead Battery",{ { kEffect, 8 }, { kVariation, 2 }, { kActivity, 70 }, { kRepeats, 55 }, { kSpace, 25 }, { kMix, 60 },
                                          { kBend, 1 }, { kBStarve, 70 }, { kBXtal, 55 }, { kBRam, 1 } });
        addPreset ("Bent: Stale Memory",{ { kEffect, 4 }, { kVariation, 0 }, { kActivity, 55 }, { kRepeats, 70 }, { kSpace, 45 }, { kReverbMode, 2 },
                                          { kMix, 55 }, { kBend, 1 }, { kBGhost, 60 }, { kBFinger, 30 } });
    }

    //==============================================================================
    void prepare (double sampleRate, int /*maxBlockSize*/) override
    {
        // All allocation happens here. 32 voices keeps the 32-bit MPCs comfortable.
        engine.prepare (sampleRate, 32);
    }

    /** After a program or state load: take the switches as they now are, without acting on them. */
    void reset() override { engine.primeTriggers(); }

    void process (mpc::ProcessContext& ctx) override
    {
        const mz::Params p = readParams();
        mz::HostInfo h;
        if (ctx.transport.valid)
        {
            h.playing = ctx.transport.playing;
            h.hasBpm = ctx.transport.tempoValid;  h.bpm = ctx.transport.bpm;
            h.hasPpq = ctx.transport.ppqValid;    h.ppq = ctx.transport.ppqPos;
        }

        const float* inL = ctx.inputs != nullptr ? ctx.inputs[0] : nullptr;
        const float* inR = (ctx.inputs != nullptr && ctx.numInputs > 1) ? ctx.inputs[1] : inL;
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : nullptr;

        // The host processes in place; working through scratch buffers keeps this correct
        // however the buffers alias each other.
        int done = 0;
        while (done < ctx.numFrames)
        {
            const int n = std::min ((int) kScratch, ctx.numFrames - done);
            if (inL != nullptr) std::memcpy (bufL, inL + done, sizeof (float) * (size_t) n); else std::memset (bufL, 0, sizeof (float) * (size_t) n);
            if (inR != nullptr) std::memcpy (bufR, inR + done, sizeof (float) * (size_t) n); else std::memset (bufR, 0, sizeof (float) * (size_t) n);

            engine.process (bufL, bufR, n, p, h);

            if (outR != nullptr)
            {
                std::memcpy (outL + done, bufL, sizeof (float) * (size_t) n);
                std::memcpy (outR + done, bufR, sizeof (float) * (size_t) n);
            }
            else for (int i = 0; i < n; ++i) outL[done + i] = 0.5f * (bufL[i] + bufR[i]);
            done += n;
            h.hasPpq = false;   // the next piece continues from the engine's own clock
        }
    }

    //==============================================================================
    /** Value text as shown on the MPC. */
    bool formatValue (int index, float v, std::string& out) override
    {
        char buf[40];
        switch (index)
        {
            case kActivity: case kRepeats: case kSpace: case kMix: case kModFreq: case kResonance:
            case kBXtal: case kBRot: case kBGhost: case kBLoop: case kBFinger: case kBStarve:
            case kExpression:
                std::snprintf (buf, sizeof (buf), "%d %%", (int) std::lround (v));
                break;

            case kShape:
            {
                static const char* names[4] = { "Square", "Ramp Up", "Triangle", "Ramp Down" };
                const float u = v * 0.03f;
                const int z = std::max (0, std::min (3, (int) std::lround (u)));
                if (std::abs (u - (float) z) < 0.2f) std::snprintf (buf, sizeof (buf), "%s", names[z]);
                else std::snprintf (buf, sizeof (buf), "%d %%", (int) std::lround (v));
                break;
            }
            case kFilter:
                if (v >= 99.0f) std::snprintf (buf, sizeof (buf), "Open");
                else if (v <= 0.5f) std::snprintf (buf, sizeof (buf), "Closed");
                else
                {
                    const float hz = 20.0f * std::pow (1000.0f, v * 0.01f);
                    if (hz >= 1000.0f) std::snprintf (buf, sizeof (buf), "%.1f kHz", (double) hz / 1000.0);
                    else               std::snprintf (buf, sizeof (buf), "%d Hz", (int) std::lround (hz));
                }
                break;
            case kModDepth:
                if (v < 0.2f) std::snprintf (buf, sizeof (buf), "Off");
                else std::snprintf (buf, sizeof (buf), "+-%d ct", (int) std::lround (v * v * 0.007f));
                break;
            case kEffectVolume: case kLoopLevel:
            {
                const float db = index == kEffectVolume ? mz::Engine::effectVolumeDb (v * 0.01f) : mz::Engine::loopLevelDb (v * 0.01f);
                if (db <= -100.0f) std::snprintf (buf, sizeof (buf), "-inf dB");
                else std::snprintf (buf, sizeof (buf), "%+.1f dB", (double) db);
                break;
            }
            case kOutput:
                if (std::abs (v) < 0.05f) std::snprintf (buf, sizeof (buf), "0.0 dB");
                else std::snprintf (buf, sizeof (buf), "%+.1f dB", (double) v);
                break;
            case kTempo:     std::snprintf (buf, sizeof (buf), "%.1f BPM", (double) v); break;
            case kLoopSpeed: std::snprintf (buf, sizeof (buf), v < 0.3f ? "1/4 x" : (v < 0.6f && v > 0.45f ? "1/2 x" : "%.2f x"), (double) v); break;
            case kFadeTime:
                if (v < 0.01f) std::snprintf (buf, sizeof (buf), "Instant");
                else std::snprintf (buf, sizeof (buf), "%.2f s", (double) v);
                break;
            default:
                return false;   // switches and choices: the framework's own text
        }
        out = buf;
        return true;
    }

private:
    void addPreset (const char* name, std::initializer_list<std::pair<int, float>> changes)
    {
        std::vector<float> values ((size_t) kNumParams);
        for (int i = 0; i < kNumParams; ++i) values[(size_t) i] = param (i).def;
        for (const auto& c : changes) values[(size_t) c.first] = c.second;
        addProgram (name, std::move (values));
    }

    mz::Params readParams() const
    {
        mz::Params p;
        p.activity = get (kActivity) * 0.01f;   p.subdiv = getInt (kTime);         p.effect = getInt (kEffect);       p.tempo = get (kTempo);
        p.shape = get (kShape) * 0.01f;         p.repeats = get (kRepeats) * 0.01f; p.variation = getInt (kVariation); p.timeMode = getInt (kTimeMode);
        p.filter = get (kFilter) * 0.01f;       p.space = get (kSpace) * 0.01f;     p.fxReverse = getInt (kFxReverse) == 1; p.looperOn = getBool (kLooper);
        p.mix = get (kMix) * 0.01f;             p.loopLevel = get (kLoopLevel) * 0.01f; p.hold = getBool (kHold);      p.engage = getBool (kEngage);
        p.expression = get (kExpression) * 0.01f; p.loopSpeed = get (kLoopSpeed);  p.expTarget = getInt (kExpTarget); p.outputDb = get (kOutput);
        p.modFreq = get (kModFreq) * 0.01f;     p.modDepth = get (kModDepth) * 0.01f; p.preFx = getBool (kPreFx);     p.looperOnly = getBool (kLooperOnly);
        p.resonance = get (kResonance) * 0.01f; p.reverbMode = getInt (kReverbMode); p.burst = getBool (kBurst);      p.quantize = getBool (kQuantize);
        p.effectVolume = get (kEffectVolume) * 0.01f; p.fadeTime = get (kFadeTime); p.loopReverse = getBool (kLoopReverse); p.hostSync = getBool (kHostSync);
        p.tap = getBool (kTap);                 p.recPlayDub = getBool (kRecPlayDub); p.stop = getBool (kStop);       p.erase = getBool (kErase);
        p.undo = getBool (kUndo);               p.inputMode = getInt (kInputMode);  p.inputLevel = getInt (kInputLevel); p.looperShape = getInt (kLooperShape);
        p.bypassStyle = getInt (kBypassStyle);  p.looperOp = getInt (kLooperOp);
        p.bend = getBool (kBend);
        p.bXtal = get (kBXtal) * 0.01f;         p.bRot = get (kBRot) * 0.01f;       p.bGhost = get (kBGhost) * 0.01f;  p.bLoop = get (kBLoop) * 0.01f;
        p.bFinger = get (kBFinger) * 0.01f;     p.bStarve = get (kBStarve) * 0.01f; p.bRam = getInt (kBRam);
        return p;
    }

    static constexpr int kScratch = 512;
    mz::Engine engine;
    float bufL[kScratch] = {};
    float bufR[kScratch] = {};
};

GC_PLUGIN_ENTRY(Minicosm)
