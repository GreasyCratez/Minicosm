// Effects.h - the eleven Minicosm effects, four variations (A-D) each.
//
//   MICRO LOOP   Mosaic, Seq, Glide         layers of short loops played at various speeds
//   GRANULES     Haze, Tunnel, Strum        fragments of sound forming atmospheres and textures
//   GLITCH       Blocks, Interrupt, Arp     real-time rearrangements at random or controlled intervals
//   MULTIDELAY   Pattern, Warp              a delay line with a selectable number of taps
//
// Every effect reads the capture buffer (the last ~20 s of effect input). Most of them only
// schedule voices (VoicePool does the playing); the two multidelays also run continuous taps.
// Knob meanings: ACTIVITY = how much is going on, REPEATS = how long
// it goes on, SHAPE = the volume contour of each event, TIME = the step length P.
#pragma once

#include "Voices.h"

namespace mz
{
//==============================================================================
struct Onsets
{
    static constexpr int kN = 16;
    int pos[kN] {};
    float amp[kN] {};
    int count = 0, head = 0;

    void clear() { count = 0; head = 0; }
    void push (int p, float a) { head = (head + 1) % kN; pos[head] = p; amp[head] = a; count = std::min (count + 1, kN); }
    /** k = 0 is the newest onset. */
    int newest (int k) const { return pos[((head - k) % kN + kN) % kN]; }
};

struct FxCtx
{
    float sr = 48000.0f;
    int n = 32;
    int write = 0;            // capture index of sample 0 of this sub-block (whole sub-block is already written)
    int mask = 0;
    float P = 24000.0f;       // step length in samples (TIME)
    float activity = 0.5f, repeats = 0.5f, shape = 0.0f;
    int variation = 0;        // 0..3 = A..D
    bool reverse = false;     // FWD/REV
    int tick = -1;            // offset of a step tick in this sub-block, or -1
    int64_t step = 0;         // running index of that step
    int half = -1;            // offset of a half-step tick, or -1
    int onset = -1;           // offset of a detected note onset, or -1
    const Onsets* onsets = nullptr;
    float env = 0.0f;         // input envelope (linear)
    Rng* rng = nullptr;
    VoicePool* pool = nullptr;
    bool spawn = true;        // false while bypassed with trails: let tails ring, start nothing new
    float seconds = 0.0f;     // running clock for slow LFOs
    float* fbL = nullptr;     // effects with their own feedback routing add into these
    float* fbR = nullptr;
};

//==============================================================================
class Effect
{
public:
    virtual ~Effect() = default;
    virtual void reset() {}
    virtual void control (FxCtx&) = 0;
    /** Continuous processing (delay taps, pass-through). Adds into L/R. */
    virtual void render (FxCtx&, const StereoRing&, float*, float*) {}
    /** Generic feedback: this fraction of the effect output is written back into the capture buffer. */
    virtual float feedback (const FxCtx&) const { return 0.0f; }
    /** True when the effect fills ctx.fbL/fbR itself instead. */
    virtual bool customFeedback (const FxCtx&) const { return false; }
    /** INTERRUPT mixes dry and wet linearly (its wet path carries the dry signal between glitches). */
    virtual bool linearMix() const { return false; }

    int ownerBase = 0;
    int group = 0;

protected:
    static constexpr int kMargin = 64;

    static int now (const FxCtx& c, int offset) { return (c.write + offset) & c.mask; }
    static int ageOf (const FxCtx& c, int offset, int index) { return (now (c, offset) - index) & c.mask; }

    /** A one-shot voice reading forward/backward from `start`, kept clear of the write head. */
    static bool oneShot (FxCtx& c, VoiceSpec& v, int offset, int start, float life, float rate)
    {
        const float age = (float) ageOf (c, offset, start) - (float) kMargin;
        const float ar = std::abs (rate);
        if (age <= 0.0f) return false;
        if (rate < 0.0f)      life = std::min (life, age / std::max (1.0e-3f, ar));   // starts at the far end
        else if (ar > 1.0f)   life = std::min (life, age / (ar - 1.0f));            // would catch the write head
        if (life < 0.008f * c.sr) return false;
        v.base = start;
        v.segLen = std::max (4.0f, life * ar);
        v.rate = rate;
        v.loop = false;
        v.life = life;
        v.delay = std::max (0, offset);
        return true;
    }

    /** A looping voice that plays the most recent `segLen` samples. */
    static void loopRecent (const FxCtx& c, VoiceSpec& v, int offset, float segLen, float rate, float life)
    {
        v.base = (c.write + offset - (int) segLen - kMargin) & c.mask;
        v.segLen = segLen;
        v.rate = rate;
        v.loop = true;
        v.life = life;
        v.delay = std::max (0, offset);
        v.perCycle = true;
    }

    static float altPan (int j, float width) { return j == 0 ? 0.0f : ((j & 1) ? -1.0f : 1.0f) * width * (0.35f + 0.65f * (float) ((j + 1) / 2) / 3.0f); }
    float dir (const FxCtx& c) const { return c.reverse ? -1.0f : 1.0f; }
};

//==============================================================================
// MICRO LOOP
//==============================================================================

/** MOSAIC - overlapping loops at several speeds. ACTIVITY = number of loopers. */
class Mosaic : public Effect
{
public:
    void control (FxCtx& c) override
    {
        if (c.tick < 0 || ! c.spawn) return;
        static const float speeds[4][4] = { { 1, 2, 1, 2 }, { 1, 0.5f, 1, 0.5f }, { 2, 2, 2, 2 }, { 0.5f, 1, 2, 4 } };
        const int slots = 1 + (int) (c.activity * 5.999f);
        const float seg = clampf (c.P, 0.02f * c.sr, 4.0f * c.sr);
        const float lifeTarget = c.P * (1.0f + std::round (c.repeats * 7.0f));
        int started = 0;
        for (int j = 0; j < slots && started < 3; ++j)
        {
            const int owner = ownerBase + j;
            if (c.pool->ownerActive (owner)) continue;
            const float sp = speeds[c.variation & 3][j & 3];
            const float cycle = seg / sp;
            const float cycles = std::max (1.0f, std::round (lifeTarget / cycle));
            VoiceSpec v;
            loopRecent (c, v, c.tick, seg, sp * dir (c), cycles * cycle);
            v.gain = 0.9f / std::sqrt ((float) slots) * (sp >= 4.0f ? 0.7f : 1.0f);
            v.pan = altPan (j, 0.85f);
            v.shape = c.shape;
            v.owner = owner; v.group = group;
            if (c.pool->spawn (v)) ++started;
        }
    }
};

/** SEQ - short looping samples rearranged into rhythmic sequences. */
class Seq : public Effect
{
public:
    void reset() override { histCount = 0; fresh = true; l2 = l3 = 0.0f; }

    void control (FxCtx& c) override
    {
        if (c.spawn && c.variation == 3) dottedLayers (c);
        if (c.tick < 0) return;

        hist[(int) (c.step & 15)] = now (c, c.tick);
        histCount = std::min (16, histCount + 1);
        if (! c.spawn || histCount < 2) return;

        const int slot = (int) (c.step & 7);
        if (fresh || (slot == 0 && c.rng->chance (1.0f - 0.93f * c.repeats))) regenerate (c);
        fresh = false;

        const Step& st = pattern[slot];
        if (st.rest) return;

        const int back = std::min (st.back, histCount - 1);
        const int start = hist[(int) ((c.step - back) & 15)];
        const float life = c.P * st.gate;

        if (c.variation == 2)   // C: overlapping layers with filter sweeps
        {
            const int layers = 1 + (int) std::round (c.activity * 3.0f);
            for (int k = 0; k < layers; ++k)
            {
                VoiceSpec v;
                const int b = 1 + c.rng->below (std::max (1, histCount - 1));
                const int s0 = hist[(int) ((c.step - b) & 15)];
                if (! oneShot (c, v, c.tick, s0, c.P * (2.0f + 2.0f * c.rng->uni()), dir (c))) continue;
                const bool up = c.rng->chance (0.5f);
                v.filt = Filt::lp; v.q = 2.2f;
                v.fc0 = up ? 250.0f + 600.0f * c.rng->uni() : 3500.0f + 5000.0f * c.rng->uni();
                v.fc1 = up ? 3500.0f + 5000.0f * c.rng->uni() : 250.0f + 600.0f * c.rng->uni();
                v.gain = 0.75f / std::sqrt ((float) layers);
                v.pan = c.rng->bi() * 0.7f; v.shape = c.shape; v.owner = ownerBase; v.group = group;
                c.pool->spawn (v);
            }
            return;
        }

        VoiceSpec v;
        if (! oneShot (c, v, c.tick, start, life, st.rate * dir (c))) return;
        v.gain = 0.95f; v.pan = st.pan; v.shape = c.shape; v.owner = ownerBase; v.group = group;
        v.filt = st.filt; v.fc0 = st.fc; v.fc1 = st.fc; v.q = st.q;
        if (c.variation == 3 && c.activity > 0.85f && (c.step & 1)) { v.rate *= 0.5f; v.crushBits = 5; v.crushHold = 3; }
        c.pool->spawn (v);

        // B: a sustained pad under the sequence when ACTIVITY is fully up
        if (c.variation == 1 && c.activity > 0.85f && (c.step & 3) == 0)
        {
            VoiceSpec pad;
            if (oneShot (c, pad, c.tick, hist[(int) ((c.step - 1) & 15)], c.P * 4.0f, 0.5f * dir (c)))
            {
                pad.shape = 0.67f; pad.filt = Filt::lp; pad.fc0 = pad.fc1 = 1600.0f; pad.q = 0.7f;
                pad.gain = 0.45f; pad.owner = ownerBase + 1; pad.group = group;
                c.pool->spawn (pad);
            }
        }
    }

private:
    struct Step { int back = 1; float rate = 1, gate = 1, fc = 1000, q = 0.7f, pan = 0; Filt filt = Filt::none; bool rest = false; };
    Step pattern[8];
    int hist[16] {};
    int histCount = 0;
    bool fresh = true;
    float l2 = 0.0f, l3 = 0.0f;

    void regenerate (FxCtx& c)
    {
        for (int i = 0; i < 8; ++i)
        {
            Step s;
            s.back = 1 + c.rng->below (8);
            s.gate = 0.55f + 0.45f * c.rng->uni();
            s.pan = c.rng->bi() * 0.6f;
            switch (c.variation)
            {
                case 0:   // A: shuffled live samples, ACTIVITY introduces filter variations
                    s.rest = c.rng->chance (0.15f);
                    if (c.rng->chance (c.activity))
                    {
                        s.filt = c.rng->chance (0.5f) ? Filt::bp : Filt::lp;
                        s.fc = 300.0f * std::exp2 (c.rng->uni() * 4.6f);
                        s.q = 1.0f + 3.0f * c.rng->uni() * c.activity;
                    }
                    break;
                case 1:   // B: alternate normal and half speed; ACTIVITY = how much it bounces
                    s.rate = ((i & 1) && c.rng->chance (0.2f + 0.8f * c.activity)) ? 0.5f : 1.0f;
                    s.rest = c.rng->chance (0.08f);
                    break;
                case 3:   // D: interlocking layers - this is the main layer
                    s.rest = c.rng->chance (0.2f);
                    s.gate = 0.4f + 0.4f * c.rng->uni();
                    break;
                default: break;
            }
            pattern[i] = s;
        }
    }

    void dottedLayers (FxCtx& c)
    {
        if (histCount < 2) return;
        auto fire = [&] (float& acc, float period, float gainScale)
        {
            acc -= (float) c.n;
            if (acc > 0.0f) return;
            const int off = std::max (0, std::min (c.n - 1, c.n + (int) acc));
            acc += period;
            if (c.rng->chance (0.25f)) return;
            VoiceSpec v;
            const int b = 1 + c.rng->below (std::max (1, histCount - 1));
            if (! oneShot (c, v, off, hist[(int) ((c.step - b) & 15)], period * 0.6f, dir (c))) return;
            v.gain = 0.7f * gainScale; v.pan = c.rng->bi() * 0.8f; v.shape = c.shape; v.owner = ownerBase + 2; v.group = group;
            c.pool->spawn (v);
        };
        fire (l2, c.P * 1.5f, 1.0f);
        if (c.activity > 0.5f) fire (l3, c.P * 0.75f, 0.8f);
    }
};

/** GLIDE - short overlapping loops that shift in pitch. ACTIVITY = glide rate, SHAPE = glide pattern. */
class Glide : public Effect
{
public:
    void reset() override { lfo = 0.0f; }

    void control (FxCtx& c) override
    {
        static const float lo[4] = { 0.5f, 0.5f, 1.0f, 0.5f };
        static const float hi[4] = { 1.0f, 2.0f, 2.0f, 2.0f };
        const int var = c.variation & 3;
        const float hz = 0.03f * std::exp2 (c.activity * 8.0f);
        lfo += hz * (float) c.n / c.sr;
        lfo -= std::floor (lfo);
        const float span = std::log2 (hi[var] / lo[var]);

        for (int j = 0; j < kSlots; ++j)
        {
            float u = shapeLfo (lfo + (float) j / (float) kSlots, c.shape);
            if (var == 3 && (j & 1)) u = 1.0f - u;   // D: glides in both directions at once
            const float r = lo[var] * std::exp2 (u * span) * dir (c);
            c.pool->forOwner (ownerBase + j, [r] (VoiceSpec& s, float) { s.rate = r; });
            rates[j] = r;
        }

        if (c.tick < 0 || ! c.spawn) return;
        const float seg = clampf (c.P, 0.03f * c.sr, 2.0f * c.sr);
        for (int j = 0; j < kSlots; ++j)
        {
            if (c.pool->ownerActive (ownerBase + j)) continue;
            VoiceSpec v;
            loopRecent (c, v, c.tick, seg, rates[j], c.P * (2.0f + std::round (c.repeats * 10.0f)));
            v.perCycle = true; v.shape = 0.0f; v.fadeMs = 6.0f;
            v.gain = 0.62f; v.pan = altPan (j, 0.7f); v.owner = ownerBase + j; v.group = group;
            c.pool->spawn (v);
            break;   // one new loop per step keeps them overlapping
        }
    }

private:
    static constexpr int kSlots = 3;
    float lfo = 0.0f;
    float rates[kSlots] { 1, 1, 1 };
};

//==============================================================================
// GRANULES
//==============================================================================

/** HAZE - clusters of grains making a wash. ACTIVITY = density and spread, REPEATS = length of the wash. */
class Haze : public Effect
{
public:
    void reset() override { acc = 0.0f; lag = 0.0f; }
    float feedback (const FxCtx& c) const override { return c.repeats * 0.8f; }

    void control (FxCtx& c) override
    {
        if (! c.spawn) return;
        const int var = c.variation & 3;
        const float a = c.activity;
        const float g = clampf (c.P * 0.5f, 0.025f * c.sr, 0.5f * c.sr) * (var == 0 ? 1.6f : 1.0f);
        const float density = (4.0f + a * std::sqrt (a) * 90.0f) * (var == 1 ? 1.6f : 1.0f);   // grains per second
        const float overlap = density * g / c.sr;
        const float gain = 0.85f / std::sqrt (std::max (1.0f, overlap));

        // A: a slow "stretch" read head drifting behind the input
        lag += (float) c.n * 0.65f;
        const float window = (0.25f + a * 1.5f) * c.sr;
        if (lag > window || lag < g + kMargin) lag = g + (float) kMargin + 1.0f;

        acc += density * (float) c.n / c.sr;
        while (acc >= 1.0f)
        {
            acc -= 1.0f;
            const int off = c.rng->below (c.n);
            float rate = 1.0f;
            float back;
            float pan = c.rng->bi() * (0.3f + 0.6f * a);
            switch (var)
            {
                case 0: back = lag + c.rng->uni() * a * 0.05f * c.sr; break;
                case 1: back = g + c.rng->uni() * (0.1f + a * 1.8f) * c.sr;
                        rate = 1.0f + c.rng->bi() * a * 0.0105f;   // up to ~ +-18 cents
                        pan = c.rng->bi(); break;
                case 2: back = g + c.rng->uni() * (0.05f + a * 0.8f) * c.sr; if (c.rng->chance (0.5f)) rate = 2.0f; break;
                default: back = g + c.rng->uni() * (0.05f + a * 0.8f) * c.sr; if (c.rng->chance (0.5f)) rate = 0.5f; break;
            }
            back += std::max (0.0f, rate - 1.0f) * g + (float) kMargin;
            VoiceSpec v;
            const int start = (c.write + off - (int) back) & c.mask;
            if (! oneShot (c, v, off, start, g, rate * dir (c))) continue;
            v.gain = gain * (rate > 1.5f ? 0.8f : 1.0f); v.pan = pan; v.shape = c.shape; v.fadeMs = 2.0f;
            v.owner = ownerBase; v.group = group;
            c.pool->spawn (v);
        }
    }

private:
    float acc = 0.0f, lag = 0.0f;
};

/** TUNNEL - cyclical micro-loops that become drones. ACTIVITY = depth of the modifier, REPEATS = drone decay. */
class Tunnel : public Effect
{
public:
    void reset() override { next = 0.0f; count = 0; squeeze = 0.0f; }
    float feedback (const FxCtx& c) const override { return 0.45f + c.repeats * 0.5f; }

    void control (FxCtx& c) override
    {
        const int var = c.variation & 3;
        const float a = c.activity;
        float L = clampf (c.P, 0.04f * c.sr, 1.5f * c.sr);

        if (var == 0) L *= 1.0f - 0.7f * a * (0.5f + 0.5f * std::sin (kTwoPi * 0.13f * c.seconds));
        if (var == 3)
        {
            if (c.onset >= 0) squeeze = 1.0f;
            squeeze *= std::exp (-(float) c.n / (1.2f * c.sr));
            L *= 1.0f - 0.8f * a * squeeze;
        }
        L = std::max (0.02f * c.sr, L);

        if (! c.spawn) return;
        next -= (float) c.n;
        while (next <= 0.0f)
        {
            const int off = std::max (0, std::min (c.n - 1, c.n + (int) next));
            next += L * 0.5f;
            ++count;
            float rate = 1.0f;
            if (var == 1 && (count & 1)) rate = 0.5f;
            VoiceSpec v;
            const int start = (c.write + off - (int) L - kMargin) & c.mask;
            if (! oneShot (c, v, off, start, L / rate, rate * dir (c))) continue;
            v.shape = 0.67f;   // triangle: two overlapping grains sum flat
            v.gain = 0.74f;
            v.pan = (count & 1) ? -0.35f : 0.35f;
            v.owner = ownerBase; v.group = group;
            if (var == 1)
            {
                const float sweep = 0.5f + 0.5f * std::sin (kTwoPi * 0.07f * c.seconds);
                v.filt = Filt::lp; v.q = 1.4f;
                v.fc0 = v.fc1 = 300.0f * std::exp2 (1.0f + a * 4.5f * sweep);
            }
            else if (var == 2)
            {
                static const float ratios[4] = { 1.0f, 1.5f, 2.0f, 3.0f };
                v.filt = Filt::bp; v.q = 2.0f + a * 16.0f;
                v.fc0 = v.fc1 = 196.0f * ratios[count & 3] * (1.0f + (float) ((count >> 2) & 1));
                v.gain *= 1.6f + a * 1.2f;   // narrow bands pass less energy
            }
            c.pool->spawn (v);
        }
    }

private:
    float next = 0.0f, squeeze = 0.0f;
    int count = 0;
};

/** STRUM - rhythmic chains of recent note onsets. ACTIVITY = density, REPEATS = how long chains continue. */
class Strum : public Effect
{
public:
    void reset() override { remaining = 0; }

    void control (FxCtx& c) override
    {
        if (c.onset >= 0) remaining = c.repeats >= 0.97f ? 1 << 30 : 2 + (int) std::round (c.repeats * 14.0f);
        const bool fast = c.activity > 0.55f;
        const int off = c.tick >= 0 ? c.tick : (fast ? c.half : -1);
        if (off < 0 || ! c.spawn || remaining <= 0 || c.onsets->count == 0) return;
        --remaining;
        if (! c.rng->chance (0.35f + 0.65f * c.activity)) return;

        const int var = c.variation & 3;
        const float g = clampf (c.P * 0.8f, 0.04f * c.sr, 0.8f * c.sr);
        const int pre = (int) (0.002f * c.sr);

        if (var <= 1)
        {
            const int copies = var == 0 ? 1 : 2 + (int) std::round (c.activity * 5.0f);
            const int start = (c.onsets->newest (0) - pre) & c.mask;
            for (int k = 0; k < copies; ++k)
            {
                VoiceSpec v;
                const int d = k == 0 ? 0 : (int) ((0.003f + 0.027f * c.rng->uni()) * c.sr);
                const float rate = var == 1 ? 1.0f + c.rng->bi() * 0.006f : 1.0f;
                if (! oneShot (c, v, off, start, g, rate * dir (c))) continue;
                v.delay += d;
                v.gain = 0.9f / std::sqrt ((float) copies);
                v.pan = var == 1 ? c.rng->bi() * 0.8f : c.rng->bi() * 0.3f;
                v.shape = c.shape; v.owner = ownerBase; v.group = group;
                c.pool->spawn (v);
            }
            return;
        }

        // C / D: cascading chains of recent onsets, newest first
        const int chain = std::min (c.onsets->count, 2 + (int) std::round (c.activity * 4.0f));
        for (int k = 0; k < chain; ++k)
        {
            VoiceSpec v;
            const float rate = (var == 3 && (k & 1)) ? 2.0f : 1.0f;
            const int start = (c.onsets->newest (k) - pre) & c.mask;
            if (! oneShot (c, v, off, start, g, rate * dir (c))) continue;
            v.delay += (int) ((float) k * c.P * 0.25f);
            v.gain = 0.8f / std::sqrt ((float) chain);
            v.pan = altPan (k, 0.8f);
            v.shape = c.shape; v.owner = ownerBase; v.group = group;
            c.pool->spawn (v);
        }
    }

private:
    int remaining = 0;
};

//==============================================================================
// GLITCH
//==============================================================================

/** BLOCKS - incoming audio triggers predictable glitches or random bursts. ACTIVITY = variation, REPEATS = block repeats. */
class Blocks : public Effect
{
public:
    void reset() override { histCount = 0; }

    void control (FxCtx& c) override
    {
        if (c.tick < 0) return;
        hist[(int) (c.step & 15)] = now (c, c.tick);
        histCount = std::min (16, histCount + 1);
        if (! c.spawn || histCount < 2) return;

        const int var = c.variation & 3;
        const float a = c.activity;
        if (! c.rng->chance (0.35f + 0.6f * a)) return;

        const int back = 1 + c.rng->below (std::min (4, histCount - 1));
        const int start = hist[(int) ((c.step - back) & 15)];
        const int subChoices[3] = { 1, 2, 4 };
        const int sub = subChoices[std::min (2, c.rng->below (1 + (int) (a * 2.99f)))];
        const float seg = c.P / (float) sub;
        const float repeats = 1.0f + std::round (c.repeats * 3.0f);

        VoiceSpec v;
        v.owner = ownerBase; v.group = group; v.shape = c.shape;
        v.pan = c.rng->bi() * 0.5f;

        float rate = 1.0f;
        if (var == 1 || var == 3)
        {
            static const float rates[6] = { 1.0f, 2.0f, 0.5f, 1.5f, 0.75f, -1.0f };
            rate = rates[c.rng->below (1 + (int) (a * 5.99f))];
        }
        rate *= dir (c);

        if (var == 2)   // C: filtered, overlapping, fading - softer and less angular
        {
            if (! oneShot (c, v, c.tick, start, c.P * (1.5f + repeats * 0.5f), rate)) return;
            v.filt = Filt::lp; v.fc0 = 900.0f + 2200.0f * c.rng->uni(); v.fc1 = v.fc0 * 0.4f; v.q = 1.2f;
            v.shape = std::max (c.shape, 0.85f);
            v.gain = 0.7f;
            c.pool->spawn (v);
            return;
        }

        // loop a block (or a slice of it) for REPEATS cycles
        v.base = start; v.segLen = seg; v.rate = rate; v.loop = true; v.perCycle = true;
        v.life = seg / std::abs (rate) * (float) sub * repeats;
        v.delay = c.tick; v.gain = 0.85f;
        if (var == 3) { v.crushBits = 8 - (int) std::round (a * 5.0f); v.crushHold = 1 + (int) std::round (a * 5.0f); }
        c.pool->spawn (v);

        // A: bursts of sequenced runs of recent notes
        if (var == 0 && c.onsets->count > 0 && c.rng->chance (a * 0.5f))
        {
            const int notes = 3 + c.rng->below (4);
            for (int k = 0; k < notes; ++k)
            {
                VoiceSpec b;
                const int s0 = (c.onsets->newest (k % c.onsets->count) - (int) (0.002f * c.sr)) & c.mask;
                if (! oneShot (c, b, c.tick, s0, c.P / 8.0f, dir (c))) continue;
                b.delay += (int) ((float) k * c.P / 8.0f);
                b.gain = 0.6f; b.pan = altPan (k, 0.6f); b.shape = 0.0f; b.owner = ownerBase + 1; b.group = group;
                c.pool->spawn (b);
            }
        }
    }

private:
    int hist[16] {};
    int histCount = 0;
};

/** INTERRUPT - glitches interrupt the signal. ACTIVITY = variation, REPEATS = how often glitches trigger. */
class Interrupt : public Effect
{
public:
    void reset() override { glitchLeft = 0.0f; glitchStart = 0.0f; pass = 1.0f; }
    bool linearMix() const override { return true; }

    void control (FxCtx& c) override
    {
        glitchLeft -= (float) c.n;
        glitchStart = 0.0f;
        const int off = c.tick >= 0 ? c.tick : c.half;
        if (off < 0 || ! c.spawn || glitchLeft > 0.0f) return;
        if (! c.rng->chance (0.04f + 0.86f * c.repeats)) return;

        const int var = c.variation & 3;
        const float a = c.activity;
        static const float lens[3] = { 0.5f, 1.0f, 2.0f };
        const float len = c.P * lens[c.rng->below (3)];
        glitchLeft = len + (float) off;
        glitchStart = (float) off;
        const int layers = 1 + (int) std::round (a * 2.0f * c.rng->uni());

        for (int k = 0; k < layers; ++k)
        {
            VoiceSpec v;
            const float back = (0.2f + 1.8f * c.rng->uni()) * c.sr;
            const int start = (c.write + off - (int) back) & c.mask;
            float rate = 1.0f;
            if (var == 1)      { static const float r[6] = { 0.5f, 2.0f, 1.5f, 0.75f, -1.0f, -0.5f }; rate = r[c.rng->below (6)]; }
            else if (var == 3) { rate = (c.rng->chance (0.5f) ? -1.0f : 1.0f) * (0.5f + 1.5f * c.rng->uni() * a + 0.5f); }
            rate *= dir (c);

            if (var == 0 && c.rng->chance (0.3f + 0.6f * a))   // A: stutter a slice of your playing
            {
                const float seg = len / (float) (1 + c.rng->below (4));
                v.base = start; v.segLen = seg; v.rate = rate; v.loop = true; v.perCycle = true;
                v.life = len; v.delay = off;
            }
            else if (! oneShot (c, v, off, start, len, rate)) continue;

            v.gain = 0.9f / std::sqrt ((float) layers); v.pan = c.rng->bi() * 0.5f; v.shape = c.shape;
            v.owner = ownerBase; v.group = group;
            if (var == 2)
            {
                const bool up = c.rng->chance (0.5f);
                v.filt = Filt::bp; v.q = 3.0f + 4.0f * a;
                v.fc0 = up ? 350.0f : 5000.0f; v.fc1 = up ? 5000.0f : 350.0f;
                v.gain *= 1.3f;
                for (int e = 1; e <= 2; ++e)   // and a couple of echoes
                {
                    VoiceSpec echo = v;
                    echo.delay += (int) ((float) e * len / 3.0f);
                    echo.gain *= e == 1 ? 0.5f : 0.25f;
                    c.pool->spawn (echo);
                }
            }
            if (var == 3) { v.crushBits = 6 - (int) std::round (a * 3.0f); v.crushHold = 2 + (int) std::round (a * 6.0f); }
            c.pool->spawn (v);
        }
    }

    /** The pass-through: your playing, cut out while a glitch plays. */
    void render (FxCtx& c, const StereoRing& cap, float* L, float* R) override
    {
        const float step = 1.0f / (0.004f * c.sr);
        for (int i = 0; i < c.n; ++i)
        {
            const bool inGlitch = (float) i >= glitchStart && (float) i < glitchLeft;
            const float target = (inGlitch || ! c.spawn) ? 0.0f : 1.0f;
            pass += clampf (target - pass, -step, step);
            const int idx = (c.write + i) & c.mask;
            L[i] += cap.l[(size_t) idx] * pass;
            R[i] += cap.r[(size_t) idx] * pass;
        }
    }

private:
    float glitchLeft = 0.0f, glitchStart = 0.0f, pass = 1.0f;
};

/** ARP - recent note onsets sequenced into arpeggios. ACTIVITY = number of steps, REPEATS = how long it runs. */
class Arp : public Effect
{
public:
    void reset() override { remaining = 0; stepIdx = 0; }

    void control (FxCtx& c) override
    {
        const int steps = 2 + (int) std::round (c.activity * 6.0f);
        if (c.onset >= 0)
        {
            remaining = c.repeats >= 0.97f ? 1 << 30 : steps * (1 + (int) std::round (c.repeats * 7.0f));
            stepIdx = 0;
        }
        if (c.tick < 0 || ! c.spawn || remaining <= 0 || c.onsets->count == 0) return;
        --remaining;

        const int var = c.variation & 3;
        const int k = stepIdx % steps;
        ++stepIdx;

        static const float semis[8] = { 0, 7, 12, 19, 24, 19, 12, 7 };
        float rate = 1.0f;
        int src = 0;
        if (var == 1 || (var == 3 && (k & 1))) rate = std::exp2 (semis[k & 7] / 12.0f);
        else src = k % std::max (1, std::min (steps, c.onsets->count));
        if (var == 1) src = 0;

        const float g = clampf (c.P * 0.95f, 0.03f * c.sr, 1.2f * c.sr);
        const int start = (c.onsets->newest (src) - (int) (0.002f * c.sr)) & c.mask;
        VoiceSpec v;
        if (! oneShot (c, v, c.tick, start, g, rate * dir (c))) return;
        v.gain = 0.9f; v.pan = altPan (k, 0.6f); v.shape = c.shape; v.owner = ownerBase; v.group = group;
        if (var == 2) { v.filt = Filt::lp; v.fc0 = v.fc1 = 300.0f * std::exp2 (c.rng->uni() * 5.0f); v.q = 1.2f + 1.8f * c.rng->uni(); }
        if (var == 3) { v.crushBits = 5; v.crushHold = 3; }
        c.pool->spawn (v);
    }

private:
    int remaining = 0, stepIdx = 0;
};

//==============================================================================
// MULTIDELAY
//==============================================================================

/** PATTERN and WARP: a delay line with up to eight taps. ACTIVITY = number of taps, REPEATS = feedback,
    SHAPE = the volume contour across the taps. In reverse each tap plays its slice backwards. */
class MultiDelay : public Effect
{
public:
    explicit MultiDelay (bool isWarp) : warp (isWarp) {}

    void reset() override
    {
        for (auto& t : taps) { t.delay = -1.0f; t.gain = 0.0f; t.fl.reset(); t.fr.reset(); t.env = 0; t.ph = 0; }
        first = true;
    }
    bool customFeedback (const FxCtx& c) const override { return ! c.reverse; }
    float feedback (const FxCtx& c) const override { return c.reverse ? c.repeats * 0.75f : 0.0f; }

    void control (FxCtx& c) override
    {
        static const float patterns[4][8] = {
            { 1, 2, 3, 4, 5, 6, 7, 8 },                                         // linear
            { 0.5f, 1.5f, 2, 3, 3.5f, 4.5f, 5, 6 },                             // syncopated
            { 2.f / 3, 4.f / 3, 2, 8.f / 3, 10.f / 3, 4, 14.f / 3, 16.f / 3 },  // triplets
            { 0.75f, 1, 1.75f, 2.5f, 3, 3.75f, 4.5f, 5.25f } };                 // dotted / irregular
        const int var = c.variation & 3;
        active = 1 + (int) std::round (c.activity * 7.0f);
        const float maxDelay = (float) (c.mask + 1) - 4.0f * (float) c.n - 16.0f;

        for (int i = 0; i < 8; ++i)
        {
            const float t = warp ? (float) (i + 1) : patterns[var][i];
            targetDelay[i] = clampf (t * c.P, 64.0f, maxDelay);
            const float x = active > 1 ? (float) i / (float) (active - 1) : 0.5f;
            targetGain[i] = i < active ? (0.12f + 0.88f * shapeEnv (x * 0.9f + 0.05f, c.shape, 0.05f)) * 1.1f / std::sqrt ((float) active) : 0.0f;
            pan[i] = active == 1 ? 0.0f : ((i & 1) ? -1.0f : 1.0f) * (0.3f + 0.6f * (float) i / 7.0f);
        }
        if (first) { for (int i = 0; i < 8; ++i) { taps[i].delay = targetDelay[i]; } first = false; }

        // reverse: every step, each tap plays its slice backwards (voices instead of continuous taps)
        if (c.reverse && c.tick >= 0 && c.spawn)
        {
            for (int i = 0; i < active; ++i)
            {
                VoiceSpec v;
                const float seg = std::min (c.P, targetDelay[i] - (float) kMargin);
                if (seg < 0.01f * c.sr) continue;
                v.base = (c.write + c.tick - (int) targetDelay[i]) & c.mask;
                v.segLen = seg; v.rate = -1.0f; v.loop = false; v.life = seg; v.delay = c.tick;
                v.gain = targetGain[i] * 1.2f; v.pan = pan[i]; v.shape = 0.67f; v.owner = ownerBase; v.group = group;
                if (warp && var == 2) { static const float r[4] = { 2.0f, 0.5f, 1.5f, 2.0f }; v.rate = -r[i & 3]; v.segLen = seg; v.life = seg / r[i & 3]; }
                c.pool->spawn (v);
            }
        }
        fbAmount = c.repeats * 0.92f;
        lastActive = active - 1;
    }

    void render (FxCtx& c, const StereoRing& cap, float* L, float* R) override
    {
        const int var = c.variation & 3;
        const bool rev = c.reverse;
        const float fbg = fbAmount;
        const float invN = 1.0f / (float) c.n;
        const float shiftW = 0.045f * c.sr;
        static const float ratios[8] = { 2.0f, 0.5f, 1.5f, 2.0f, 0.5f, 3.0f, 1.5f, 0.5f };

        for (int k = 0; k < 8; ++k)
        {
            Tap& t = taps[k];
            const float gTarget = rev ? 0.0f : targetGain[k];
            if (t.gain < 1.0e-5f && gTarget <= 0.0f) { t.gain = 0.0f; t.delay = targetDelay[k]; continue; }

            // per-tap processing settings (control rate)
            if (warp && var == 1)
            {
                const float fc = 300.0f * std::pow (1.55f, (float) k);
                t.fl.set (fc, 6.0f, c.sr); copyCoeffs (t.fr, t.fl);
            }
            const float d0 = t.delay;
            const float d1 = d0 + std::min (1.0f, (float) c.n / (0.08f * c.sr)) * (targetDelay[k] - d0);
            const float g0 = t.gain, g1 = g0 + (gTarget - g0) * std::min (1.0f, (float) c.n / (0.03f * c.sr));
            const float pl = std::cos ((pan[k] + 1.0f) * kPi * 0.25f) * 1.41421356f;
            const float pr = std::sin ((pan[k] + 1.0f) * kPi * 0.25f) * 1.41421356f;
            const bool feeds = k == lastActive;
            const float ratio = ratios[k];
            const float lfoHz = 0.2f + 0.1f * (float) k;

            for (int i = 0; i < c.n; ++i)
            {
                const float fi = (float) i * invN;
                const float d = d0 + (d1 - d0) * fi;
                const float g = g0 + (g1 - g0) * fi;
                float a, b;
                readAt (c, cap, i, d, a, b);

                if (warp)
                {
                    if (var == 0)        // A: envelope-controlled filter on each tap
                    {
                        const float lvl = std::abs (a) + std::abs (b);
                        t.env += (lvl > t.env ? 0.02f : 0.0004f) * (lvl - t.env);
                        if ((i & 7) == 0) { t.fl.set (220.0f * std::exp2 (clampf (t.env * 10.0f, 0.0f, 5.5f)), 2.6f, c.sr); copyCoeffs (t.fr, t.fl); }
                        a = t.fl.lp (a); b = t.fr.lp (b);
                    }
                    else if (var == 1)   // B: resonant band-pass on each tap
                    {
                        a = t.fl.bpf (a); b = t.fr.bpf (b);
                    }
                    else                 // C: pitch-shifted taps, D: taps cross-fade with double-speed grains
                    {
                        const float r = var == 2 ? ratio : 2.0f;
                        t.ph += (1.0f - r) / shiftW;
                        t.ph -= std::floor (t.ph);
                        const float p2 = t.ph + 0.5f - std::floor (t.ph + 0.5f);
                        float a1, b1, a2, b2;
                        readAt (c, cap, i, d + t.ph * shiftW, a1, b1);
                        readAt (c, cap, i, d + p2 * shiftW, a2, b2);
                        const float w1 = 1.0f - std::abs (2.0f * t.ph - 1.0f);
                        const float w2 = 1.0f - w1;
                        const float sa = a1 * w1 + a2 * w2, sb = b1 * w1 + b2 * w2;
                        if (var == 2) { a = sa; b = sb; }
                        else
                        {
                            t.lfo += lfoHz / c.sr; if (t.lfo >= 1.0f) t.lfo -= 1.0f;
                            const float m = 0.5f - 0.5f * std::cos (kTwoPi * t.lfo);
                            a += (sa - a) * m; b += (sb - b) * m;
                        }
                    }
                }

                const float ol = a * g * pl, or_ = b * g * pr;
                L[i] += ol; R[i] += or_;
                if (feeds)
                {
                    const float k = fbg * clamp01 (g * 5.0f);   // feedback taken before the tap's own level
                    c.fbL[i] += softClip (a * k);
                    c.fbR[i] += softClip (b * k);
                }
            }
            t.delay = d1;
            t.gain = g1;
            t.fl.flush(); t.fr.flush();
        }
    }

private:
    struct Tap { float delay = -1, gain = 0, env = 0, ph = 0, lfo = 0; Svf fl, fr; };
    Tap taps[8];
    float targetDelay[8] {}, targetGain[8] {}, pan[8] {};
    int active = 1, lastActive = 0;
    float fbAmount = 0.0f;
    bool warp = false, first = true;

    static void copyCoeffs (Svf& dst, const Svf& src) { dst.g = src.g; dst.k = src.k; dst.a1 = src.a1; dst.a2 = src.a2; dst.a3 = src.a3; }

    static inline void readAt (const FxCtx& c, const StereoRing& cap, int i, float delay, float& a, float& b)
    {
        const float fl = std::floor (delay);
        const int di = (int) fl;
        const float fr = delay - fl;
        if (fr <= 0.0f) cap.read (c.write + i - di, 0.0f, a, b);
        else            cap.read (c.write + i - di - 1, 1.0f - fr, a, b);
    }
};

} // namespace mz
