// Util.h - small DSP helpers shared by the Minicosm engine.
// Plain C++17, no framework dependency.
#pragma once

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace mz
{
constexpr float kPi    = 3.14159265358979f;
constexpr float kTwoPi = 6.28318530717959f;
constexpr float kSilence = 1.0e-18f;

inline float clampf (float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }
inline float clamp01 (float x)                    { return clampf (x, 0.0f, 1.0f); }
inline float lerp (float a, float b, float t)     { return a + (b - a) * t; }
inline float dbToGain (float db)                  { return std::pow (10.0f, db * 0.05f); }
inline float smoothstep (float e0, float e1, float x)
{
    const float t = clamp01 ((x - e0) / (e1 - e0));
    return t * t * (3.0f - 2.0f * t);
}

/** 2^x for small control-rate use (exact enough, not for inner loops). */
inline float exp2f_ (float x) { return std::exp2 (x); }
inline float semis (float st) { return std::exp2 (st * (1.0f / 12.0f)); }

/** Smooth saturator, ~tanh, exact at +-3 where it reaches +-1. */
inline float softClip (float x)
{
    if (x > 3.0f)  return 1.0f;
    if (x < -3.0f) return -1.0f;
    const float x2 = x * x;
    return x * (27.0f + x2) / (27.0f + 9.0f * x2);
}

//==============================================================================
struct Rng
{
    uint32_t s = 0x9E3779B9u;
    void seed (uint32_t v) { s = v ? v : 0x9E3779B9u; }
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float) (next() >> 8) * (1.0f / 16777216.0f); }   // [0, 1)
    float bi()  { return uni() * 2.0f - 1.0f; }                             // [-1, 1)
    int below (int n) { return n <= 1 ? 0 : (int) (uni() * (float) n) % n; }
    bool chance (float p) { return uni() < p; }
};

//==============================================================================
/** One-pole smoother that snaps onto its target (no denormal tails). */
struct Smooth
{
    float y = 0.0f, a = 1.0f;
    void setTime (float seconds, float rate) { a = seconds <= 0.0f ? 1.0f : 1.0f - std::exp (-1.0f / (seconds * rate)); }
    void reset (float v) { y = v; }
    float next (float target)
    {
        y += a * (target - y);
        if (std::abs (target - y) < 1.0e-6f) y = target;
        return y;
    }
};

//==============================================================================
/** Topology-preserving state-variable filter (Zavalishin). Coefficients are set at control rate. */
struct Svf
{
    float g = 0.1f, k = 1.4f, a1 = 0, a2 = 0, a3 = 0;
    float ic1 = 0, ic2 = 0;

    void set (float cutoffHz, float q, float sampleRate)
    {
        const float fc = clampf (cutoffHz, 10.0f, sampleRate * 0.45f);
        g = std::tan (kPi * fc / sampleRate);
        k = 1.0f / std::max (0.3f, q);
        a1 = 1.0f / (1.0f + g * (g + k));
        a2 = g * a1;
        a3 = g * a2;
    }
    void reset() { ic1 = ic2 = 0.0f; }

    // returns low-pass; band-pass in bp
    inline float tick (float x, float& bp)
    {
        const float v3 = x - ic2;
        const float v1 = a1 * ic1 + a2 * v3;
        const float v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1;
        ic2 = 2.0f * v2 - ic2;
        bp = v1;
        return v2;
    }
    inline float lp (float x) { float b; return tick (x, b); }
    inline float bpf (float x) { float b; tick (x, b); return b * k; }   // unity gain at centre
    void flush() { if (std::abs (ic1) < 1e-15f) ic1 = 0; if (std::abs (ic2) < 1e-15f) ic2 = 0; }
};

//==============================================================================
/** Power-of-two stereo ring buffer with cubic (Hermite) reads. */
struct StereoRing
{
    std::vector<float> l, r;
    int size = 0, mask = 0;

    void allocate (int minSamples)
    {
        int n = 1;
        while (n < minSamples) n <<= 1;
        size = n; mask = n - 1;
        l.assign ((size_t) n, 0.0f);
        r.assign ((size_t) n, 0.0f);
    }
    void clear() { std::fill (l.begin(), l.end(), 0.0f); std::fill (r.begin(), r.end(), 0.0f); }

    static inline float herm (float xm1, float x0, float x1, float x2, float t)
    {
        const float c1 = 0.5f * (x1 - xm1);
        const float c2 = xm1 - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
        const float c3 = 0.5f * (x2 - xm1) + 1.5f * (x0 - x1);
        return ((c3 * t + c2) * t + c1) * t + x0;
    }

    /** Read at integer index i (any value, wrapped) plus fraction t in [0,1). */
    inline void read (int i, float t, float& outL, float& outR) const
    {
        const int a = (i - 1) & mask, b = i & mask, c = (i + 1) & mask, d = (i + 2) & mask;
        const float* L = l.data();
        const float* R = r.data();
        outL = herm (L[a], L[b], L[c], L[d], t);
        outR = herm (R[a], R[b], R[c], R[d], t);
    }
    inline void readLinear (int i, float t, float& outL, float& outR) const
    {
        const int b = i & mask, c = (i + 1) & mask;
        outL = l[(size_t) b] + t * (l[(size_t) c] - l[(size_t) b]);
        outR = r[(size_t) b] + t * (r[(size_t) c] - r[(size_t) b]);
    }
};

//==============================================================================
/** Mono delay line with fractional linear reads (used by the modulation stage and reverb). */
struct DelayLine
{
    std::vector<float> buf;
    int mask = 0, w = 0;
    void allocate (int minSamples)
    {
        int n = 1;
        while (n < minSamples) n <<= 1;
        buf.assign ((size_t) n, 0.0f);
        mask = n - 1; w = 0;
    }
    void clear() { std::fill (buf.begin(), buf.end(), 0.0f); w = 0; }
    inline void push (float x) { buf[(size_t) w] = x; w = (w + 1) & mask; }
    /** delay >= 1 sample; reads the value written `delay` samples ago. */
    inline float read (float delay) const
    {
        const float pos = (float) w - delay;
        const float fl = std::floor (pos);
        const int i = (int) fl;
        const float t = pos - fl;
        const float a = buf[(size_t) (i & mask)];
        const float b = buf[(size_t) ((i + 1) & mask)];
        return a + t * (b - a);
    }
    inline float readInt (int delay) const { return buf[(size_t) ((w - delay) & mask)]; }
};

//==============================================================================
/** Volume contours chosen by SHAPE: square, rising ramp, triangle, falling ramp.
    `s` morphs continuously between them, with a plateau around each printed icon. */
inline float shapeEnv (float x, float s, float fade)
{
    x = clamp01 (x);
    const float edgeIn  = std::min (1.0f, x / fade);
    const float edgeOut = std::min (1.0f, (1.0f - x) / fade);

    const float sq   = std::min (edgeIn, edgeOut);
    const float rise = std::min (x, edgeOut);
    const float tri  = 1.0f - std::abs (2.0f * x - 1.0f);
    const float fall = std::min (1.0f - x, edgeIn);

    const float u = clamp01 (s) * 3.0f;
    const int z = std::min (2, (int) u);
    const float t = smoothstep (0.25f, 0.75f, u - (float) z);
    const float shapes[4] = { sq, rise, tri, fall };
    return shapes[z] + (shapes[z + 1] - shapes[z]) * t;
}

/** The same four shapes used as an LFO waveform in [0,1] (GLIDE uses SHAPE this way). */
inline float shapeLfo (float phase01, float s)
{
    const float x = phase01 - std::floor (phase01);
    const float sq   = x < 0.5f ? 0.0f : 1.0f;
    const float rise = x;
    const float tri  = 1.0f - std::abs (2.0f * x - 1.0f);
    const float fall = 1.0f - x;
    const float u = clamp01 (s) * 3.0f;
    const int z = std::min (2, (int) u);
    const float t = smoothstep (0.25f, 0.75f, u - (float) z);
    const float shapes[4] = { sq, rise, tri, fall };
    return shapes[z] + (shapes[z + 1] - shapes[z]) * t;
}

} // namespace mz
