// Voices.h - the sample players every Minicosm effect is built from.
//
// A voice reads a segment of the capture buffer (the last few seconds of input) at some rate,
// forwards or backwards, once or looped, with a SHAPE contour, an optional sweeping filter and
// an optional bit-crusher. Effects only decide *when* to start voices and with what settings.
#pragma once

#include "Util.h"

namespace mz
{
enum class Filt : uint8_t { none, lp, bp, hp };

struct VoiceSpec
{
    int   base = 0;          // capture-buffer index where the source segment starts
    float segLen = 1.0f;     // source segment length in samples
    float rate = 1.0f;       // playback rate; negative plays the segment backwards
    bool  loop = false;      // loop the segment for the whole life (micro loops)
    float life = 1.0f;       // how long the voice sounds, in output samples
    int   delay = 0;         // output samples to wait before starting (sample-accurate scheduling)
    float gain = 1.0f;
    float pan = 0.0f;        // -1 .. +1
    float shape = 0.0f;      // SHAPE morph: square, rise, triangle, fall
    bool  perCycle = false;  // contour applied to every loop cycle instead of the whole life
    float fadeMs = 3.0f;     // shortest edge fade, keeps every edge click-free
    Filt  filt = Filt::none;
    float fc0 = 1000.0f, fc1 = 1000.0f, q = 0.707f;   // filter sweeps from fc0 to fc1 over the life
    int   crushBits = 0;     // 0 = off
    int   crushHold = 1;     // sample-and-hold factor
    int   owner = -1;        // tag so an effect can find and steer its own voices
    int   group = 0;         // effect category, for the visualiser
};

/** A spawned grain, published for the editor's particle display. */
struct GrainEvent
{
    float pan = 0, rate = 1, gain = 1, lifeSec = 0.1f;
    int group = 0;
};

class VoicePool
{
public:
    static constexpr int kMaxVoices = 64;

    void prepare (float sr) { sampleRate = sr; resetAll(); }
    void setLimit (int n) { limit = std::max (4, std::min (kMaxVoices, n)); }
    void resetAll() { for (auto& v : voices) v.active = false; numActive = 0; }

    /** Fades every voice out over ~10 ms (used on bypass and when an effect is replaced hard). */
    void releaseAll (float ms = 10.0f)
    {
        const float n = ms * 0.001f * sampleRate;
        for (auto& v : voices)
            if (v.active && v.s.life - v.age > n) { v.s.life = v.age + n; v.releaseFrom = v.age; v.forcedRelease = true; }
    }

    bool spawn (const VoiceSpec& spec)
    {
        int free = -1;
        int active = 0;
        for (int i = 0; i < kMaxVoices; ++i)
        {
            if (voices[i].active) ++active;
            else if (free < 0) free = i;
        }
        if (free < 0 || active >= limit || spec.life < 2.0f || spec.segLen < 2.0f) return false;

        Voice& v = voices[free];
        v.s = spec;
        v.active = true;
        v.age = 0.0f;
        v.phase = spec.rate >= 0.0f ? 0.0f : spec.segLen - 1.0f;
        const float p = (clampf (spec.pan, -1.0f, 1.0f) + 1.0f) * (kPi * 0.25f);
        v.gl = spec.gain * std::cos (p) * 1.41421356f * 0.7071f;
        v.gr = spec.gain * std::sin (p) * 1.41421356f * 0.7071f;
        v.fadeS = std::max (8.0f, spec.fadeMs * 0.001f * sampleRate);
        v.fl.reset(); v.fr.reset();
        v.holdCnt = 0; v.hl = v.hr = 0.0f;
        v.crushStep = spec.crushBits > 0 ? std::exp2 (1.0f - (float) spec.crushBits) : 0.0f;
        v.forcedRelease = false;
        v.releaseFrom = 0.0f;

        if (numEvents < kEventRing)
        {
            GrainEvent e;
            e.pan = spec.pan; e.rate = spec.rate; e.gain = spec.gain;
            e.lifeSec = spec.life / sampleRate; e.group = spec.group;
            events[eventWrite.load (std::memory_order_relaxed) & (kEventRing - 1)] = e;
            eventWrite.fetch_add (1, std::memory_order_release);
        }
        return true;
    }

    /** Lets an effect change the rate (GLIDE) or gain of the voices it owns. */
    template <typename Fn> void forOwner (int owner, Fn&& fn)
    {
        for (auto& v : voices)
            if (v.active && v.s.owner == owner) fn (v.s, v.age);
    }
    bool ownerActive (int owner) const
    {
        for (auto& v : voices)
            if (v.active && v.s.owner == owner && ! v.forcedRelease) return true;
        return false;
    }
    int activeCount() const { int n = 0; for (auto& v : voices) n += v.active ? 1 : 0; return n; }

    /** BENT (Xtal / Finger): every voice's playback rate is multiplied by this. Exactly 1 on the stock path,
        and x * 1.0f == x, so the stock output does not change by a bit. */
    float rateScale = 1.0f;

    /** Adds every active voice into outL/outR for n samples, reading from src. */
    void render (const StereoRing& src, float* outL, float* outR, int n)
    {
        for (auto& v : voices)
            if (v.active) renderVoice (v, src, outL, outR, n);
    }

    // ---- particle feed for the editor (single producer: audio thread; single consumer: UI)
    static constexpr int kEventRing = 256;
    GrainEvent events[kEventRing];
    std::atomic<uint32_t> eventWrite { 0 };
    int numEvents = 0;   // unused bound, kept for clarity

private:
    struct Voice
    {
        bool active = false;
        VoiceSpec s;
        float phase = 0, age = 0, gl = 1, gr = 1, fadeS = 64;
        Svf fl, fr;
        int holdCnt = 0;
        float hl = 0, hr = 0, crushStep = 0;
        bool forcedRelease = false;
        float releaseFrom = 0;
    };

    Voice voices[kMaxVoices];
    float sampleRate = 48000.0f;
    int limit = kMaxVoices;
    int numActive = 0;

    void renderVoice (Voice& v, const StereoRing& src, float* outL, float* outR, int n)
    {
        VoiceSpec& s = v.s;

        // ---- control-rate: filter coefficients follow the sweep across the life
        if (s.filt != Filt::none)
        {
            const float t = clamp01 (v.age / std::max (1.0f, s.life));
            const float fc = s.fc0 * std::pow (std::max (1.0e-3f, s.fc1 / s.fc0), t);
            v.fl.set (fc, s.q, sampleRate);
            v.fr.k = v.fl.k; v.fr.g = v.fl.g; v.fr.a1 = v.fl.a1; v.fr.a2 = v.fl.a2; v.fr.a3 = v.fl.a3;
        }

        // ---- contour weights for the four shapes
        float w[4] = { 0, 0, 0, 0 };
        {
            const float u = clamp01 (s.shape) * 3.0f;
            const int z = std::min (2, (int) u);
            const float t = smoothstep (0.25f, 0.75f, u - (float) z);
            w[z] += 1.0f - t;
            w[z + 1] += t;
        }

        const float segLen = s.segLen;
        const float absRate = std::abs (s.rate);
        const float invLife = 1.0f / std::max (1.0f, s.life);
        const float cycleLenOut = segLen / std::max (1.0e-4f, absRate);   // one loop cycle in output samples
        const float fadeLife = std::min (0.5f, v.fadeS * invLife);
        const float fadeCycle = std::min (0.5f, v.fadeS / std::max (1.0f, cycleLenOut));
        const float invFadeS = 1.0f / v.fadeS;
        const float relLen = std::max (1.0f, s.life - v.releaseFrom);

        for (int i = 0; i < n; ++i)
        {
            if (s.delay > 0) { --s.delay; continue; }

            // ---- contour
            float x, fade;
            if (s.perCycle)
            {
                const float c = v.phase / segLen;
                x = s.rate >= 0.0f ? c : 1.0f - c;
                fade = fadeCycle;
            }
            else
            {
                x = v.age * invLife;
                fade = fadeLife;
            }
            x = clamp01 (x);
            const float eIn = std::min (1.0f, x / fade), eOut = std::min (1.0f, (1.0f - x) / fade);
            float env = w[0] * std::min (eIn, eOut)
                      + w[1] * std::min (x, eOut)
                      + w[2] * (1.0f - std::abs (2.0f * x - 1.0f))
                      + w[3] * std::min (1.0f - x, eIn);

            if (s.perCycle)   // whole-life edges for looping voices
                env *= std::min (1.0f, std::min (v.age * invFadeS, (s.life - v.age) * invFadeS));
            if (v.forcedRelease)
                env *= clamp01 ((s.life - v.age) / relLen);

            // ---- read
            const int ip = (int) v.phase;
            const float t = v.phase - (float) ip;
            float a, b;
            src.read (s.base + ip, t, a, b);

            if (s.filt != Filt::none)
            {
                float bpL, bpR;
                const float lpL = v.fl.tick (a, bpL);
                const float lpR = v.fr.tick (b, bpR);
                if (s.filt == Filt::lp)      { a = lpL; b = lpR; }
                else if (s.filt == Filt::bp) { a = bpL * v.fl.k; b = bpR * v.fl.k; }
                else                         { a = a - lpL - v.fl.k * bpL; b = b - lpR - v.fl.k * bpR; }
            }

            if (s.crushBits > 0)
            {
                if (v.holdCnt <= 0)
                {
                    v.hl = std::round (a / v.crushStep) * v.crushStep;
                    v.hr = std::round (b / v.crushStep) * v.crushStep;
                    v.holdCnt = s.crushHold;
                }
                --v.holdCnt;
                a = v.hl; b = v.hr;
            }

            outL[i] += a * env * v.gl;
            outR[i] += b * env * v.gr;

            // ---- advance
            v.phase += s.rate * rateScale;
            if (s.loop)
            {
                while (v.phase >= segLen) v.phase -= segLen;
                while (v.phase < 0.0f)    v.phase += segLen;
            }
            else
            {
                v.phase = clampf (v.phase, 0.0f, segLen);
            }

            v.age += 1.0f;
            if (v.age >= s.life) { v.active = false; break; }
        }

        if (s.filt != Filt::none) { v.fl.flush(); v.fr.flush(); }
    }
};

} // namespace mz
