// Engine.h - Minicosm, the whole effect. Plain C++17 with no framework dependency; src/Minicosm.cpp wraps it.
//
// Signal flow:
//
//   IN --+--> [+ loop if PRE-FX] -> (HOLD sampler) -> capture buffer -> EFFECT -> MODULATION -> REVERB -> FILTER
//        |                                                     ^           |
//        |                                                     +-feedback--+
//        +--> dry ------------------------------------------------> MIX <--------+
//                                                                      |
//                                                    [+ loop if POST-FX] -> OUT
//
// The effect, the modulation, the reverb and the filter act on the wet path only. Tempo comes
// from tap tempo, the TEMPO knob, or the host transport (Host Sync). Footswitch actions arrive as
// parameter changes: any change of a trigger parameter counts as one press.
#pragma once

#include "Effects.h"
#include "Looper.h"
#include "Space.h"

namespace mz
{
enum EffectId { mosaic, seq, glide, haze, tunnel, strum, blocks, interrupt, arp, pattern, warp, kNumEffects };

inline const char* effectName (int e)
{
    static const char* names[kNumEffects] = { "Mosaic", "Seq", "Glide", "Haze", "Tunnel", "Strum",
                                              "Blocks", "Interrupt", "Arp", "Pattern", "Warp" };
    return names[std::max (0, std::min (kNumEffects - 1, e))];
}
inline int effectGroup (int e) { return e < 3 ? 0 : e < 6 ? 1 : e < 9 ? 2 : 3; }
inline const char* groupName (int g)
{
    static const char* names[4] = { "Micro Loop", "Granules", "Glitch", "Multidelay" };
    return names[std::max (0, std::min (3, g))];
}

/** TIME in SUBDIV mode: multiples of the tapped quarter note. */
inline float subdivMultiplier (int i)
{
    static const float m[6] = { 0.25f, 0.5f, 1.0f, 2.0f, 4.0f, 8.0f };
    return m[std::max (0, std::min (5, i))];
}

enum ExpTarget { expOff, expActivity, expShape, expFilter, expMix, expRepeats, expSpace, expLoopLevel };
enum BypassStyle { bypassBuffered, bypassTrails, bypassTrue };

struct Params
{
    // ---- the eight knobs and their SHIFT functions
    float activity = 0.5f, shape = 0.0f, filter = 1.0f, mix = 0.5f;
    float repeats = 0.5f, space = 0.3f, loopLevel = 0.75f;
    int   subdiv = 2;            // TIME in SUBDIV mode: 1/4, 1/2, TAP, 2X, 4X, 8X
    float tempo = 120.0f;        // TIME in TEMPO mode (BPM)
    int   timeMode = 0;          // 0 = Subdiv, 1 = Tempo (the SELECT button)
    float modFreq = 0.35f, modDepth = 0.0f, resonance = 0.2f, effectVolume = 0.75f;
    float loopSpeed = 1.0f, fadeTime = 0.0f;
    int   reverbMode = 1;        // A Bright Room, B Dark Medium, C Large Hall, D Ambient

    // ---- effect selection
    int  effect = mosaic, variation = 0;
    bool fxReverse = false;      // FWD/REV (press the selector)

    // ---- footswitches and buttons
    bool hold = false, looperOn = false, engage = true;
    bool loopReverse = false, preFx = false, looperOnly = false, burst = false, quantize = false;
    bool tap = false, recPlayDub = false, stop = false, erase = false, undo = false;   // triggers: any change = a press

    // ---- expression pedal
    float expression = 0.0f;
    int   expTarget = expOff;

    // ---- global configuration
    int  inputMode = 0;          // 0 = Mono, 1 = Stereo
    int  inputLevel = 1;         // 0 = Instrument (+6 dB into the effect), 1 = Line
    int  looperShape = Looper::fadeInOut;
    int  bypassStyle = bypassBuffered;
    int  looperOp = 0;           // 0 = Rec > Play > Dub, 1 = Rec > Dub > Play
    bool hostSync = true;
    float outputDb = 0.0f;

    // ---- BENT: the circuit bends (1.1.0). While `bend` is false none of them is read and the output is
    //      bit-identical to 1.0.0; at 0 (RAM at 16 bit) they do nothing even with `bend` on.
    bool  bend = false;
    float bXtal = 0.0f;      // crystal pot: the DSP clock runs slow (pitch down to -1 oct, slower steps, aliasing)
    float bRot = 0.0f;       // bit rot: random bit flips in the capture memory
    float bGhost = 0.0f;     // lifted address line: the capture stops being written for a while (stale memory)
    float bLoop = 0.0f;      // bodge wire from the wet output back into the capture memory
    float bFinger = 0.0f;    // finger on the clock's timing cap: the clock wanders
    float bStarve = 0.0f;    // starved supply: the wet path sags and sputters on loud passages
    int   bRam = 0;          // capture word size: 0 = 16 bit (stock), 1 = 12 bit, 2 = 8 bit
};

struct HostInfo
{
    bool playing = false, hasBpm = false, hasPpq = false;
    double bpm = 120.0, ppq = 0.0;
};

/** Read by the editors (UI thread). Written once per block. */
struct Status
{
    std::atomic<int> looperState { 0 }, voices { 0 }, effect { 0 }, variation { 0 };
    std::atomic<float> loopPos { 0 }, loopSeconds { 0 }, recSecondsLeft { 60 }, bpm { 120 }, beat { 0 };
    std::atomic<float> inLevel { 0 }, outLevel { 0 }, wetLevel { 0 };
    std::atomic<bool> holdActive { false }, engaged { true }, synced { false }, reverse { false }, loopFading { false };
    std::atomic<uint32_t> onsets { 0 }, taps { 0 }, steps { 0 };
};

/** A loop being loaded from a user preset. Owned by the caller until `finished` is set. */
struct LoopImport
{
    const float* l = nullptr;
    const float* r = nullptr;
    int length = 0;
    int copied = 0;
    std::atomic<bool> finished { false };
};

class Engine
{
public:
    static constexpr int kSub = 32;

    /** MIDI looper / tap commands. Call from the audio thread, before process(). */
    enum Command : uint32_t { cmdTap = 1, cmdRecord = 2, cmdPlay = 4, cmdOverdub = 8, cmdStop = 16, cmdErase = 32, cmdUndo = 64 };
    void command (uint32_t c) { pendingCmds |= c; }

    /** Hands a loop to the looper; it is copied in over the next blocks. */
    void importLoop (LoopImport* imp) { pendingImport.store (imp); }
    const Looper& getLooper() const { return looper; }

    Engine()
    {
        fx[mosaic] = &fxMosaic; fx[seq] = &fxSeq; fx[glide] = &fxGlide;
        fx[haze] = &fxHaze; fx[tunnel] = &fxTunnel; fx[strum] = &fxStrum;
        fx[blocks] = &fxBlocks; fx[interrupt] = &fxInterrupt; fx[arp] = &fxArp;
        fx[pattern] = &fxPattern; fx[warp] = &fxWarp;
        for (int e = 0; e < kNumEffects; ++e) { fx[e]->ownerBase = e * 16; fx[e]->group = effectGroup (e); }
    }

    /** Allocates everything. voiceLimit: fewer voices on slow hardware. */
    void prepare (double sampleRate, int voiceLimit = VoicePool::kMaxVoices)
    {
        sr = (float) sampleRate;
        cap.allocate ((int) (20.0f * sr));
        holdL.assign ((size_t) (8.2f * sr) + 64, 0.0f);
        holdR.assign ((size_t) (8.2f * sr) + 64, 0.0f);
        pool.prepare (sr);
        pool.setLimit (voiceLimit);
        mod.prepare (sr);
        rev.prepare (sr);
        filt.prepare (sr);
        looper.prepare (sr);
        for (auto* s : { &mixS, &evS, &loopLvlS, &outS, &holdMixS }) s->setTime (0.02f, sr);
        engS.setTime (0.008f, sr);
        reset();
    }

    void reset()
    {
        cap.clear(); write = 0;
        pool.resetAll();
        for (auto* e : fx) e->reset();
        mod.reset(); rev.reset(); filt.reset();
        looper.reset();
        onsets.clear();
        std::memset (fbL, 0, sizeof (fbL)); std::memset (fbR, 0, sizeof (fbR));
        holdActive = false; holdLen = 0; holdPos = 0;
        beatPhase = 0.0; bpm = 120.0; internalBpm = 120.0; lastTempoParam = -1.0f;
        numTaps = 0; samplesSinceTap = 1 << 30; sampleCount = 0;
        envFast = envSlow = 0.0f; refractory = 0; sinceOnset = 0;
        cur = -1; prev = -1; prevFade = 0.0f;
        engS.reset (1.0f); mixS.reset (0.5f); evS.reset (1.0f); loopLvlS.reset (1.0f); outS.reset (1.0f); holdMixS.reset (0.0f);
        triggersPrimed = false;
        seconds = 0.0f;
        // BENT state (never read on the stock path)
        bendRng.seed (0x6E35A7C1u);
        fingerWalk = fingerTarget = 0.0f;
        ghostLeft = 0; starveEnv = 0.0f; starveGate = 1.0f; starveMute = 0;
        xtalCnt = 0; xtalL = xtalR = 0.0f;
        pool.rateScale = 1.0f;
    }

    /** Re-reads the trigger parameters without acting on them (after loading a preset or state). */
    void primeTriggers() { triggersPrimed = false; }

    void process (float* L, float* R, int n, Params p, const HostInfo& host)
    {
        applyExpression (p);
        handleTriggers (p);
        runCommands (p);
        runImport();
        updateTempo (p, host, n);
        selectEffect (p);

        rev.setMode (p.reverbMode);

        for (int off = 0; off < n; off += kSub)
            chunk (L + off, R + off, std::min (kSub, n - off), p);

        // ---- status for the editors
        status.looperState.store ((int) looper.getState());
        status.loopPos.store (looper.positionFraction());
        status.loopSeconds.store (looper.lengthSeconds());
        status.recSecondsLeft.store (looper.recordSecondsLeft());
        status.loopFading.store (looper.fadingOut());
        status.voices.store (pool.activeCount());
        status.effect.store (cur);
        status.variation.store (p.variation);
        status.bpm.store ((float) bpm);
        status.beat.store ((float) (beatPhase - std::floor (beatPhase)));
        status.holdActive.store (holdActive);
        status.engaged.store (p.engage);
        status.synced.store (synced);
        status.reverse.store (p.fxReverse);
    }

    Status status;
    VoicePool pool;   // public for the editor's particle feed (pool.events / pool.eventWrite)
    int latencySamples() const { return 0; }

private:
    // ---- the effects
    Mosaic fxMosaic; Seq fxSeq; Glide fxGlide;
    Haze fxHaze; Tunnel fxTunnel; Strum fxStrum;
    Blocks fxBlocks; Interrupt fxInterrupt; Arp fxArp;
    MultiDelay fxPattern { false }, fxWarp { true };
    Effect* fx[kNumEffects] {};
    int cur = -1, curVar = -1, prev = -1;
    float prevFade = 0.0f;

    float sr = 48000.0f;
    StereoRing cap;
    int write = 0;
    float fbL[kSub] {}, fbR[kSub] {};
    Rng rng;
    Onsets onsets;
    PitchMod mod;
    Reverb rev;
    WetFilter filt;
    Looper looper;
    Looper::Settings loopSettings;

    // ---- hold sampler
    std::vector<float> holdL, holdR;
    bool holdActive = false;
    int holdLen = 0, holdPos = 0, holdXf = 0;
    Smooth holdMixS;

    // ---- clock
    double beatPhase = 0.0, bpm = 120.0, internalBpm = 120.0;
    float lastTempoParam = -1.0f;
    float mult = 1.0f;
    double P = 24000.0;
    int64_t sampleCount = 0;
    int samplesSinceTap = 1 << 30;
    int tapIntervals[4] {};
    int numTaps = 0;
    bool synced = false;
    float seconds = 0.0f;

    // ---- onset detector
    float envFast = 0, envSlow = 0;
    int refractory = 0, sinceOnset = 0;

    // ---- BENT (own random numbers, so a bend never changes the stock path's random sequence)
    Rng bendRng;
    float fingerWalk = 0.0f, fingerTarget = 0.0f;
    int ghostLeft = 0;
    float starveEnv = 0.0f, starveGate = 1.0f;
    int starveMute = 0;
    int xtalCnt = 0;
    float xtalL = 0.0f, xtalR = 0.0f;

    // ---- MIDI commands and loop import
    uint32_t pendingCmds = 0;
    std::atomic<LoopImport*> pendingImport { nullptr };
    LoopImport* importing = nullptr;

    void runCommands (const Params& p)
    {
        const uint32_t c = pendingCmds;
        pendingCmds = 0;
        if (c == 0) return;
        if (c & cmdTap) tapTempo();
        if (! p.looperOn) return;
        if (c & cmdRecord)  looper.cmdRecord (loopSettings);
        if (c & cmdPlay)    looper.cmdPlay (loopSettings);
        if (c & cmdOverdub) looper.cmdOverdub (loopSettings);
        if (c & cmdStop)    looper.pressStop (loopSettings);
        if (c & cmdErase)   looper.erase();
        if (c & cmdUndo)    looper.undo();
    }

    void runImport()
    {
        if (importing == nullptr)
        {
            importing = pendingImport.exchange (nullptr);
            if (importing == nullptr) return;
            looper.beginImport();
            importing->copied = 0;
        }
        const int n = std::min (65536, importing->length - importing->copied);
        if (n > 0)
        {
            looper.importChunk (importing->l + importing->copied, importing->r + importing->copied, importing->copied, n);
            importing->copied += n;
        }
        if (importing->copied >= importing->length)
        {
            looper.finishImport (importing->length);
            importing->finished.store (true);
            importing = nullptr;
        }
    }

    // ---- triggers and switches
    bool triggersPrimed = false;
    Params last;
    bool wasEngaged = true;

    Smooth engS, mixS, evS, loopLvlS, outS;

    //==============================================================================
    static void applyExpression (Params& p)
    {
        const float e = clamp01 (p.expression);
        switch (p.expTarget)
        {
            case expActivity:  p.activity = e; break;
            case expShape:     p.shape = e; break;
            case expFilter:    p.filter = e; break;
            case expMix:       p.mix = e; break;
            case expRepeats:   p.repeats = e; break;
            case expSpace:     p.space = e; break;
            case expLoopLevel: p.loopLevel = e; break;
            default: break;
        }
    }

    void fillLoopSettings (const Params& p)
    {
        Looper::Settings& s = loopSettings;
        s.reverse = p.loopReverse;
        float sp = clampf (p.loopSpeed, 0.25f, 4.0f);
        if (p.timeMode == 0) sp = std::exp2 (std::round (std::log2 (sp)));   // SUBDIV mode: stepped 1/4 .. 4X
        s.speed = sp;
        s.level = loopLvlS.y;
        s.fadeSeconds = p.fadeTime;
        s.fadeShape = p.looperShape;
        s.burst = p.burst;
        s.quantize = p.quantize;
        s.recDubPlay = p.looperOp == 1;
        s.quarterSamples = (float) (60.0 / bpm * sr);
    }

    void handleTriggers (Params& p)
    {
        if (! triggersPrimed) { last = p; triggersPrimed = true; wasEngaged = p.engage; }
        fillLoopSettings (p);

        // looper on/off: switching it on clears the hold buffer; off fades the loop out and stops it
        if (p.looperOn && ! last.looperOn) { holdActive = false; }
        if (! p.looperOn && last.looperOn) looper.stopForOff (std::max (0.05f, p.fadeTime));

        if (p.tap != last.tap) tapTempo();

        if (p.looperOn)
        {
            if (p.recPlayDub != last.recPlayDub)
            {
                if (p.burst) { if (p.recPlayDub) pressRec (p); else looper.releaseRecPlayDub (loopSettings); }
                else pressRec (p);
            }
            if (p.stop != last.stop) looper.pressStop (loopSettings);
            if (p.erase != last.erase) looper.erase();
            if (p.undo != last.undo) looper.undo();
        }

        // HOLD is unavailable while the looper is on
        const bool wantHold = p.hold && ! p.looperOn && p.engage;
        if (wantHold && ! holdActive) startHold (p);
        if (! wantHold) holdActive = false;

        // bypass: the looper stops; with trails it fades out instead
        if (wasEngaged && ! p.engage)
        {
            if (p.bypassStyle == bypassTrails) looper.stopForOff (std::max (0.3f, p.fadeTime));
            else { looper.stopForOff (0.01f); pool.releaseAll (8.0f); }
        }
        wasEngaged = p.engage;
        last = p;
    }

    void pressRec (const Params& p)
    {
        const bool wasEmpty = ! looper.hasLoop() && looper.getState() == Looper::empty;
        looper.pressRecPlayDub (loopSettings);
        // QUANTIZE: starting a recording restarts the effect clock with it
        if (p.quantize && wasEmpty && looper.getState() == Looper::recording && ! synced) beatPhase = 0.0;
    }

    void tapTempo()
    {
        status.taps.fetch_add (1);
        if (synced) return;   // like MIDI clock on the pedal: tap is ignored while following the host
        if (samplesSinceTap < (int) (2.5f * sr) && samplesSinceTap > (int) (0.15f * sr))
        {
            for (int i = 3; i > 0; --i) tapIntervals[i] = tapIntervals[i - 1];
            tapIntervals[0] = samplesSinceTap;
            numTaps = std::min (4, numTaps + 1);
            double sum = 0.0;
            for (int i = 0; i < numTaps; ++i) sum += tapIntervals[i];
            internalBpm = clampf ((float) (60.0 * sr * numTaps / sum), 30.0f, 300.0f);
            beatPhase = std::floor (beatPhase + 0.5);   // the tap lands on the beat
        }
        else numTaps = 0;
        samplesSinceTap = 0;
    }

    void updateTempo (const Params& p, const HostInfo& host, int n)
    {
        if (std::abs (p.tempo - lastTempoParam) > 0.001f) { if (lastTempoParam >= 0.0f) internalBpm = p.tempo; else internalBpm = p.tempo; lastTempoParam = p.tempo; }

        synced = p.hostSync && host.playing && host.hasBpm && host.bpm > 1.0;
        if (synced)
        {
            bpm = clampf ((float) host.bpm, 20.0f, 400.0f);
            if (host.hasPpq) beatPhase = host.ppq;
        }
        else
        {
            const double k = 1.0 - std::exp (-(double) n / (0.35 * sr));   // tempo glides, never jumps
            bpm = bpm * std::pow (internalBpm / bpm, k);
        }
        mult = p.timeMode == 1 ? 1.0f : subdivMultiplier (p.subdiv);
        P = 60.0 / bpm * sr / mult;
        samplesSinceTap = std::min (samplesSinceTap + n, 1 << 30);
    }

    void selectEffect (const Params& p)
    {
        const int want = std::max (0, std::min (kNumEffects - 1, p.effect));
        if (want != cur)
        {
            if (cur >= 0) { prev = cur; prevFade = 1.0f; }
            cur = want;
            if (prev == cur) prevFade = 0.0f;
            fx[cur]->reset();
        }
        else if (p.variation != curVar && cur == seq)
            fx[cur]->reset();
        curVar = p.variation;
    }

    void startHold (const Params&)
    {
        const float quarter = (float) (60.0 / bpm * sr);
        const float len = clampf (quarter * std::max (1.0f, 1.0f / mult), 0.25f * sr, 8.0f * sr);
        holdXf = (int) (0.02f * sr);
        holdLen = (int) len;
        const int total = holdLen + holdXf;
        const int start = write - total;
        for (int k = 0; k < total; ++k)
        {
            const int idx = (start + k) & cap.mask;
            holdL[(size_t) k] = cap.l[(size_t) idx];
            holdR[(size_t) k] = cap.r[(size_t) idx];
        }
        holdPos = 0;
        holdActive = true;
    }

    inline void holdSample (float& l, float& r)
    {
        const int pos = holdPos;
        l = holdL[(size_t) (holdXf + pos)];
        r = holdR[(size_t) (holdXf + pos)];
        const int fadeStart = holdLen - holdXf;
        if (pos >= fadeStart)
        {
            const float f = (float) (pos - fadeStart) / (float) holdXf;
            l += f * (holdL[(size_t) (pos - fadeStart)] - l);
            r += f * (holdR[(size_t) (pos - fadeStart)] - r);
        }
        if (++holdPos >= holdLen) holdPos = 0;
    }

    //==============================================================================
    // Output soft limiter for the bent path (as in Sway): untouched below the knee, never above knee + room (0.99).
    static float bentLimit (float x)
    {
        constexpr float kKnee = 0.8f, kRoom = 0.19f;
        const float a = std::abs (x);
        if (a <= kKnee) return x;
        const float over = a - kKnee;
        const float y = kKnee + kRoom * over / (kRoom + over);
        return x < 0.0f ? -y : y;
    }

    void chunk (float* L, float* R, int n, const Params& p)
    {
        float dryL[kSub], dryR[kSub], eL[kSub], eR[kSub], wL[kSub], wR[kSub], loopL[kSub], loopR[kSub];
        float nfbL[kSub], nfbR[kSub];

        const bool engaged = p.engage;
        const bool trails = p.bypassStyle == bypassTrails;
        const float inGain = p.inputLevel == 0 ? 2.0f : 1.0f;
        const bool mono = p.inputMode == 0;

        // ---- 1. input stage
        float inPeak = 0.0f;
        for (int i = 0; i < n; ++i)
        {
            dryL[i] = L[i]; dryR[i] = R[i];
            inPeak = std::max (inPeak, std::max (std::abs (L[i]), std::abs (R[i])));
            if (mono) { eL[i] = eR[i] = 0.5f * (L[i] + R[i]) * inGain; }
            else      { eL[i] = L[i] * inGain; eR[i] = R[i] * inGain; }
            loopL[i] = loopR[i] = 0.0f;
        }

        // PRE-FX looper: the loop is played into the effects like live input
        const bool loopOn = p.looperOn || looper.fadingOut();
        if (loopOn && p.preFx)
        {
            looper.process (eL, eR, loopL, loopR, n, loopSettings);
            for (int i = 0; i < n; ++i) { eL[i] += loopL[i]; eR[i] += loopR[i]; dryL[i] += loopL[i]; dryR[i] += loopR[i]; }
        }

        // HOLD: the held segment feeds the effects; live input goes through dry only
        for (int i = 0; i < n; ++i)
        {
            const float h = holdMixS.next (holdActive ? 1.0f : 0.0f);
            if (h > 0.0f)
            {
                float hl = 0.0f, hr = 0.0f;
                if (holdActive || holdLen > 0) holdSample (hl, hr);
                eL[i] += h * (hl - eL[i]);
                eR[i] += h * (hr - eR[i]);
            }
            if (! engaged) { eL[i] = 0.0f; eR[i] = 0.0f; }
        }

        // ---- onsets (STRUM, ARP, BLOCKS and TUNNEL D listen for notes)
        int onsetAt = -1;
        const float aF = 1.0f - std::exp (-1.0f / (0.0008f * sr)), rF = 1.0f - std::exp (-1.0f / (0.012f * sr));
        const float aS = 1.0f - std::exp (-1.0f / (0.06f * sr)),  rS = 1.0f - std::exp (-1.0f / (0.25f * sr));
        for (int i = 0; i < n; ++i)
        {
            const float x = std::abs (eL[i]) + std::abs (eR[i]);
            envFast += (x > envFast ? aF : rF) * (x - envFast);
            envSlow += (x > envSlow ? aS : rS) * (x - envSlow);
            if (refractory > 0) --refractory;
            ++sinceOnset;
            const bool hit = refractory <= 0 && envFast > envSlow * 1.8f + 0.002f && envFast > 0.006f;
            const bool sustained = sinceOnset > (int) (1.5f * sr) && envSlow > 0.02f;   // pads and drones still count
            if (hit || sustained)
            {
                onsets.push ((write + i) & cap.mask, envFast);
                refractory = (int) (0.06f * sr);
                sinceOnset = 0;
                if (onsetAt < 0) onsetAt = i;
                status.onsets.fetch_add (1);
            }
        }

        // ---- 2. capture buffer: input plus the effect's feedback from the previous sub-block
        if (! p.bend)
        {
            for (int i = 0; i < n; ++i)
            {
                const int idx = (write + i) & cap.mask;
                cap.l[(size_t) idx] = eL[i] + fbL[i];
                cap.r[(size_t) idx] = eR[i] + fbR[i];
            }
        }
        else bentCapture (eL, eR, n, p);

        // BENT clock: XTAL pulls it down (to an octave below), FINGER makes it wander. rs == 1 on the stock path.
        float rs = 1.0f;
        if (p.bend) rs = bentClock (p, n);
        pool.rateScale = rs;

        // ---- 3. clock ticks for this sub-block
        double bps = bpm / 60.0 / sr;
        if (p.bend) bps *= (double) rs;
        const double s0 = beatPhase * mult, s1 = (beatPhase + bps * n) * mult;
        int tickAt = -1, halfAt = -1;
        int64_t stepIdx = (int64_t) std::floor (s1);
        if (std::floor (s1) > std::floor (s0))
            tickAt = std::max (0, std::min (n - 1, (int) ((std::floor (s0) + 1.0 - s0) / (bps * mult))));
        if (std::floor (s1 * 2.0) > std::floor (s0 * 2.0) && tickAt < 0)
            halfAt = std::max (0, std::min (n - 1, (int) ((std::floor (s0 * 2.0) + 1.0 - s0 * 2.0) / (bps * mult * 2.0))));
        beatPhase += bps * n;
        if (tickAt >= 0) status.steps.fetch_add (1);

        // ---- 4. the effect
        for (int i = 0; i < n; ++i) { wL[i] = wR[i] = 0.0f; nfbL[i] = nfbR[i] = 0.0f; }

        FxCtx c;
        c.sr = sr; c.n = n; c.write = write; c.mask = cap.mask;
        c.P = (float) P;
        if (p.bend) c.P = (float) (P / (double) rs);
        c.activity = p.activity; c.repeats = p.repeats; c.shape = p.shape;
        c.variation = p.variation & 3; c.reverse = p.fxReverse;
        c.tick = tickAt; c.step = stepIdx; c.half = halfAt; c.onset = onsetAt;
        c.onsets = &onsets; c.env = envSlow; c.rng = &rng; c.pool = &pool;
        c.spawn = engaged && ! p.looperOnly;
        c.seconds = seconds;
        c.fbL = nfbL; c.fbR = nfbR;

        Effect& e = *fx[cur];
        e.control (c);
        pool.render (cap, wL, wR, n);
        if (! p.looperOnly) e.render (c, cap, wL, wR);

        // the previous effect's continuous part fades out over ~40 ms after a change
        if (prevFade > 0.0f && prev >= 0)
        {
            float tL[kSub] {}, tR[kSub] {}, dL[kSub] {}, dR[kSub] {};
            FxCtx pc = c; pc.spawn = false; pc.tick = pc.half = pc.onset = -1; pc.fbL = dL; pc.fbR = dR;
            fx[prev]->render (pc, cap, tL, tR);
            const float step = (float) n / (0.04f * sr);
            for (int i = 0; i < n; ++i) { const float g = prevFade * (1.0f - (float) i / (float) n * std::min (1.0f, step)); wL[i] += tL[i] * g; wR[i] += tR[i] * g; }
            prevFade = std::max (0.0f, prevFade - step);
        }

        // LOOPER ONLY: no granular / delay effects, the wet path carries the input
        if (p.looperOnly)
            for (int i = 0; i < n; ++i) { wL[i] += eL[i]; wR[i] += eR[i]; }

        // ---- 5. feedback for the next sub-block
        const bool fbLive = engaged || trails;
        if (e.customFeedback (c) && ! p.looperOnly)
            for (int i = 0; i < n; ++i) { fbL[i] = fbLive ? nfbL[i] : 0.0f; fbR[i] = fbLive ? nfbR[i] : 0.0f; }
        else
        {
            const float g = p.looperOnly || ! fbLive ? 0.0f : e.feedback (c);
            for (int i = 0; i < n; ++i) { fbL[i] = softClip (wL[i] * g); fbR[i] = softClip (wR[i] * g); }
        }
        for (int i = 0; i < n; ++i) { if (std::abs (fbL[i]) < 1e-20f) fbL[i] = 0; if (std::abs (fbR[i]) < 1e-20f) fbR[i] = 0; }

        // ---- 6. modulation -> reverb -> filter (wet only)
        mod.process (wL, wR, n, p.modFreq, p.modDepth);
        rev.process (wL, wR, n, p.space);
        filt.process (wL, wR, n, p.filter, p.resonance);
        if (p.bend) bentWet (wL, wR, n, p);

        // ---- 7. effect volume and MIX
        const bool linear = e.linearMix();
        float outPeak = 0.0f, wetPeak = 0.0f;
        const float evTarget = effectVolumeGain (p.effectVolume);
        const float outTarget = dbToGain (p.outputDb);
        for (int i = 0; i < n; ++i)
        {
            const float m = mixS.next (p.mix);
            const float ev = evS.next (evTarget);
            float dg, wg;
            if (linear) { dg = 1.0f - m; wg = m; }
            else
            {
                // both at full level at noon, then each fades out towards its end (fully CW = kill dry)
                dg = std::min (1.0f, std::cos (m * kPi * 0.5f) * 1.41421356f);
                wg = std::min (1.0f, std::sin (m * kPi * 0.5f) * 1.41421356f);
            }
            const float wl = wL[i] * ev * wg, wr = wR[i] * ev * wg;
            wetPeak = std::max (wetPeak, std::abs (wl) + std::abs (wr));
            wL[i] = wl; wR[i] = wr;
            L[i] = dryL[i] * dg + wl;
            R[i] = dryR[i] * dg + wr;
        }

        // ---- 8. POST-FX looper: records what comes out, plays back on top
        for (int i = 0; i < n; ++i) loopLvlS.next (loopLevelGain (p.loopLevel));
        loopSettings.level = loopLvlS.y;
        if (loopOn && ! p.preFx)
        {
            float recL[kSub], recR[kSub];
            std::memcpy (recL, L, sizeof (float) * (size_t) n);
            std::memcpy (recR, R, sizeof (float) * (size_t) n);
            for (int i = 0; i < n; ++i) { loopL[i] = loopR[i] = 0.0f; }
            looper.process (recL, recR, loopL, loopR, n, loopSettings);
            for (int i = 0; i < n; ++i) { L[i] += loopL[i]; R[i] += loopR[i]; }
        }

        // ---- 9. bypass: buffered (cut), trails (tails ring out), or true bypass (hard)
        // BENT: a soft limiter on the output, only while Bend is on and a bend is actually set, so Bend Off (and Bend
        // On with every bend at 0) stays bit-identical to 1.0.0.
        const bool bentOut = p.bend && (p.bXtal > 0.0f || p.bRot > 0.0f || p.bGhost > 0.0f || p.bLoop > 0.0f
                                        || p.bFinger > 0.0f || p.bStarve > 0.0f || p.bRam != 0);
        for (int i = 0; i < n; ++i)
        {
            const float target = engaged ? 1.0f : 0.0f;
            float g = p.bypassStyle == bypassTrue ? (engS.y = target) : engS.next (target);
            const float bl = dryL[i] + (trails ? wL[i] + loopL[i] : 0.0f);
            const float br = dryR[i] + (trails ? wR[i] + loopR[i] : 0.0f);
            const float o = outS.next (outTarget);
            L[i] = (L[i] * g + bl * (1.0f - g)) * o;
            R[i] = (R[i] * g + br * (1.0f - g)) * o;
            if (bentOut) { L[i] = bentLimit (L[i]); R[i] = bentLimit (R[i]); }
            if (std::abs (L[i]) < kSilence) L[i] = 0.0f;
            if (std::abs (R[i]) < kSilence) R[i] = 0.0f;
            outPeak = std::max (outPeak, std::max (std::abs (L[i]), std::abs (R[i])));
        }

        // meters (peak with a slow fall, read by the editors)
        auto fall = [] (std::atomic<float>& a, float v) { const float o = a.load (std::memory_order_relaxed); a.store (v > o ? v : o * 0.97f, std::memory_order_relaxed); };
        fall (status.inLevel, inPeak);
        fall (status.outLevel, outPeak);
        fall (status.wetLevel, wetPeak * 0.5f);

        write = (write + n) & cap.mask;
        sampleCount += n;
        seconds += (float) n / sr;
        if (seconds > 3600.0f) seconds -= 3600.0f;
    }

    //==============================================================================
    // BENT: the circuit bends. Called only while Params::bend is on.

    /** The capture memory write with RAM word size, BIT ROT and GHOST. */
    void bentCapture (const float* eL, const float* eR, int n, const Params& p)
    {
        // GHOST: a lifted address line; for a while nothing new is written, the grains read stale memory
        if (ghostLeft > 0) --ghostLeft;
        else if (p.bGhost > 0.0f && bendRng.chance (p.bGhost * p.bGhost * 0.03f))
            ghostLeft = 2 + bendRng.below (2 + (int) (p.bGhost * 160.0f));   // up to ~0.1 s at 48 kHz
        const bool stale = ghostLeft > 0;

        const float q = p.bRam == 1 ? 2047.0f : (p.bRam == 2 ? 127.0f : 0.0f);
        const float rot = p.bRot * p.bRot * 0.004f;
        for (int i = 0; i < n; ++i)
        {
            float l = eL[i] + fbL[i], r = eR[i] + fbR[i];
            if (stale) continue;
            if (q > 0.0f)
            {
                l = std::round (clampf (l, -1.0f, 1.0f) * q) / q;
                r = std::round (clampf (r, -1.0f, 1.0f) * q) / q;
            }
            if (rot > 0.0f)
            {
                if (bendRng.chance (rot)) l = flipBit (l, 3 + bendRng.below (11));
                if (bendRng.chance (rot)) r = flipBit (r, 3 + bendRng.below (11));
            }
            const int idx = (write + i) & cap.mask;
            cap.l[(size_t) idx] = l;
            cap.r[(size_t) idx] = r;
        }
    }

    static float flipBit (float x, int bit)
    {
        int s = (int) (clampf (x, -1.0f, 1.0f) * 32767.0f);
        s ^= 1 << bit;
        return clampf ((float) s * (1.0f / 32767.0f), -1.0f, 1.0f);
    }

    /** XTAL and FINGER: the rate the whole DSP runs at, relative to stock (control rate, once per sub-block). */
    float bentClock (const Params& p, int n)
    {
        if (bendRng.chance (0.015f)) fingerTarget = bendRng.bi();
        fingerWalk += std::min (1.0f, (float) n / (0.15f * sr)) * (fingerTarget - fingerWalk);
        const float cents = -1200.0f * clamp01 (p.bXtal) + 90.0f * clamp01 (p.bFinger) * fingerWalk;
        return std::exp2 (cents * (1.0f / 1200.0f));
    }

    /** STARVE, LOOPBACK and XTAL's aliasing on the finished wet signal. */
    void bentWet (float* wL, float* wR, int n, const Params& p)
    {
        // LOOPBACK: the wet output bodged back into the capture memory (through the next sub-block's feedback)
        if (p.bLoop > 0.0f)
        {
            const float k = 0.6f * clamp01 (p.bLoop);
            for (int i = 0; i < n; ++i)
            {
                fbL[i] = softClip (fbL[i] + k * softClip (wL[i]));
                fbR[i] = softClip (fbR[i] + k * softClip (wR[i]));
                if (std::abs (fbL[i]) < 1e-20f) fbL[i] = 0;
                if (std::abs (fbR[i]) < 1e-20f) fbR[i] = 0;
            }
        }
        // STARVE: the supply sags with the level, and on loud passages the codec sputters out
        if (p.bStarve > 0.0f)
        {
            const float s = clamp01 (p.bStarve);
            const float att = 1.0f - std::exp (-1.0f / (0.002f * sr)), rel = 1.0f - std::exp (-1.0f / (0.15f * sr));
            if (starveMute > 0) --starveMute;
            else if (bendRng.chance (s * s * std::min (1.0f, starveEnv * 3.0f) * 0.25f))
                starveMute = 1 + bendRng.below (1 + (int) (s * 6.0f));
            const float gateTarget = starveMute > 0 ? 0.0f : 1.0f;
            for (int i = 0; i < n; ++i)
            {
                const float x = 0.5f * (std::abs (wL[i]) + std::abs (wR[i]));
                starveEnv += (x > starveEnv ? att : rel) * (x - starveEnv);
                starveGate += 0.08f * (gateTarget - starveGate);
                const float g = starveGate / (1.0f + 5.0f * s * starveEnv);
                wL[i] *= g;
                wR[i] *= g;
            }
        }
        // XTAL: the slow clock's sample-and-hold aliasing
        const int hold = 1 + (int) (p.bXtal * p.bXtal * 7.0f);
        if (hold > 1)
        {
            for (int i = 0; i < n; ++i)
            {
                if (xtalCnt <= 0) { xtalL = wL[i]; xtalR = wR[i]; xtalCnt = hold; }
                --xtalCnt;
                wL[i] = xtalL;
                wR[i] = xtalR;
            }
        }
    }

    /** SHIFT + MIX. 75 % = unity, fully up = +9 dB (the effect can be much louder than the dry). */
    static float effectVolumeGain (float v)
    {
        v = clamp01 (v);
        if (v <= 0.75f) { const float t = v / 0.75f; return t * t; }
        return dbToGain ((v - 0.75f) / 0.25f * 9.0f);
    }
    /** LOOP LEVEL: 75 % = unity. */
    static float loopLevelGain (float v) { v = clamp01 (v); return v * v * 1.7778f; }

public:
    static float effectVolumeDb (float v) { const float g = effectVolumeGain (v); return g <= 1.0e-6f ? -120.0f : 20.0f * std::log10 (g); }
    static float loopLevelDb (float v)    { const float g = loopLevelGain (v);    return g <= 1.0e-6f ? -120.0f : 20.0f * std::log10 (g); }
};

} // namespace mz
