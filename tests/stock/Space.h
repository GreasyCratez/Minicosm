// Space.h - the wet-path finishers: pitch modulation, the four-mode reverb, and the
// synth-style resonant low-pass. Signal order: EFFECTS -> MODULATION -> REVERB -> FILTER.
#pragma once

#include "Util.h"

namespace mz
{
//==============================================================================
/** Stereo vibrato. MOD FREQ = rate, MOD DEPTH = pitch deviation (0 = off, up to ~ +-70 cents). */
class PitchMod
{
public:
    void prepare (float sr)
    {
        sampleRate = sr;
        dl[0].allocate ((int) (0.3f * sr) + 16);
        dl[1].allocate ((int) (0.3f * sr) + 16);
        amp.setTime (0.08f, sr);
        reset();
    }
    void reset() { dl[0].clear(); dl[1].clear(); c = 1.0f; s = 0.0f; amp.reset (0.0f); }

    /** freq01 / depth01 are the knob positions. */
    void process (float* L, float* R, int n, float freq01, float depth01)
    {
        const float hz = 0.08f * std::exp2 (clamp01 (freq01) * 7.3f);           // 0.08 .. 12.6 Hz
        const float cents = depth01 * depth01 * 70.0f;
        float target = (std::exp2 (cents / 1200.0f) - 1.0f) * sampleRate / (kTwoPi * hz);
        target = std::min (target, 0.12f * sampleRate);
        if (depth01 < 0.002f) target = 0.0f;

        const float w = kTwoPi * hz / sampleRate;
        const float cw = std::cos (w), sw = std::sin (w);

        for (int i = 0; i < n; ++i)
        {
            const float a = amp.next (target);
            dl[0].push (L[i]);
            dl[1].push (R[i]);
            // rotate the phasor: (c, s) = (cos, sin) of the LFO; the right side runs 90 degrees ahead
            const float nc = c * cw - s * sw;
            s = s * cw + c * sw;
            c = nc;
            const float base = a + 2.0f;
            L[i] = dl[0].read (base + a * s);
            R[i] = dl[1].read (base + a * c);
        }
        const float m = 1.0f / std::sqrt (c * c + s * s);   // keep the phasor on the unit circle
        c *= m; s *= m;
    }

private:
    DelayLine dl[2];
    float sampleRate = 48000.0f, c = 1.0f, s = 0.0f;
    Smooth amp;
};

//==============================================================================
/** 8-line feedback delay network with input diffusion. Four modes, shortest to longest:
    A Bright Room, B Dark Medium, C Large Hall, D Ambient. */
class Reverb
{
public:
    static constexpr int kModes = 4;

    void prepare (float sr)
    {
        sampleRate = sr;
        for (auto& l : lines) l.allocate ((int) (0.17f * sr) + 64);
        for (auto& d : diff) d.allocate ((int) (0.03f * sr) + 16);
        pre[0].allocate ((int) (0.06f * sr) + 16);
        pre[1].allocate ((int) (0.06f * sr) + 16);
        mixS.setTime (0.03f, sr);
        modeGain = 1.0f;
        applyMode (mode);
        reset();
    }

    void reset()
    {
        for (auto& l : lines) l.clear();
        for (auto& d : diff) d.clear();
        pre[0].clear(); pre[1].clear();
        for (float& d : damp) d = 0.0f;
        energy = 0.0f;
        for (int i = 0; i < 4; ++i) { mc[i] = 1.0f; ms[i] = 0.0f; }
    }

    void setMode (int m)
    {
        m = std::max (0, std::min (kModes - 1, m));
        if (m != mode && pendingMode < 0) pendingMode = m;
        else if (pendingMode >= 0) pendingMode = m;
    }
    int getMode() const { return pendingMode >= 0 ? pendingMode : mode; }

    /** In place. space01 = SPACE knob: 0 = no reverb, 1 = all reverb. */
    void process (float* L, float* R, int n, float space01)
    {
        const float target = clamp01 (space01);
        if (target <= 0.0f && mixS.y <= 0.0f && energy < 1.0e-9f) return;   // idle

        const float rampStep = 1.0f / (0.015f * sampleRate);
        float e = 0.0f;

        for (int i = 0; i < n; ++i)
        {
            // mode change: dip the reverb output, swap the settings at the bottom
            if (pendingMode >= 0)
            {
                modeGain -= rampStep;
                if (modeGain <= 0.0f) { modeGain = 0.0f; mode = pendingMode; pendingMode = -1; applyMode (mode); }
            }
            else if (modeGain < 1.0f) modeGain = std::min (1.0f, modeGain + rampStep);

            const float sp = mixS.next (target);
            const float xl = L[i], xr = R[i];

            // pre-delay + diffusion
            pre[0].push (xl); pre[1].push (xr);
            float il = pre[0].readInt (preDelay), ir = pre[1].readInt (preDelay);
            for (int d = 0; d < 4; ++d)
            {
                il = allpass (diff[d], il, diffLen[d], diffG);
                ir = allpass (diff[4 + d], ir, diffLen[4 + d], diffG);
            }

            // read the tank (four lines are gently modulated)
            float v[8];
            for (int k = 0; k < 8; ++k) v[k] = lines[k].readInt (len[k]);
            if (modDepth > 0.0f)
            {
                for (int m = 0; m < 4; ++m)
                {
                    const int k = modLine[m];
                    const float nc = mc[m] * mcw[m] - ms[m] * msw[m];
                    ms[m] = ms[m] * mcw[m] + mc[m] * msw[m];
                    mc[m] = nc;
                    v[k] = lines[k].read ((float) len[k] - modDepth * (1.0f + ms[m]));
                }
            }

            // damping
            for (int k = 0; k < 8; ++k)
            {
                damp[k] += dampA * (v[k] - damp[k]);
                v[k] = damp[k] * g[k];
            }

            // Hadamard mix (fast Walsh-Hadamard, scaled)
            hadamard8 (v);

            // feed back with the new input
            for (int k = 0; k < 8; ++k)
            {
                const float in = (k & 1) ? ir : il;
                lines[k].push (v[k] + in * 0.35f);
            }

            const float outL = (v[0] - v[2] + v[4] - v[6]) * outGain;
            const float outR = (v[1] - v[3] + v[5] - v[7]) * outGain;
            e += outL * outL + outR * outR;

            const float dry = std::sqrt (1.0f - sp);
            const float wet = std::sqrt (sp) * modeGain;
            L[i] = xl * dry + outL * wet;
            R[i] = xr * dry + outR * wet;
        }
        energy = e / (float) std::max (1, n) + kSilence;
        for (float& d : damp) if (std::abs (d) < 1.0e-15f) d = 0.0f;
        for (int m = 0; m < 4; ++m) { const float k = 1.0f / std::sqrt (mc[m] * mc[m] + ms[m] * ms[m]); mc[m] *= k; ms[m] *= k; }
    }

private:
    DelayLine lines[8], diff[8], pre[2];
    float sampleRate = 48000.0f;
    int len[8] {}, diffLen[8] {}, preDelay = 1;
    float g[8] {}, damp[8] {}, dampA = 0.5f, diffG = 0.6f, outGain = 0.6f, modDepth = 0.0f;
    int mode = 1, pendingMode = -1;
    float modeGain = 1.0f, energy = 0.0f;
    Smooth mixS;
    static constexpr int modLine[4] = { 0, 3, 5, 6 };
    float mc[4] {}, ms[4] {}, mcw[4] {}, msw[4] {};

    static inline float allpass (DelayLine& d, float x, int len, float gain)
    {
        const float delayed = d.readInt (len);
        const float y = -gain * x + delayed;
        d.push (x + gain * y);
        return y;
    }

    static inline void hadamard8 (float* v)
    {
        for (int h = 1; h < 8; h <<= 1)
            for (int i = 0; i < 8; i += h << 1)
                for (int j = i; j < i + h; ++j)
                {
                    const float a = v[j], b = v[j + h];
                    v[j] = a + b; v[j + h] = a - b;
                }
        const float k = 0.35355339f;   // 1/sqrt(8)
        for (int i = 0; i < 8; ++i) v[i] *= k;
    }

    void applyMode (int m)
    {
        //                         Bright Room  Dark Medium  Large Hall  Ambient
        static const float size[4]  = { 0.36f, 0.78f, 1.25f, 1.85f };
        static const float rt60[4]  = { 0.65f, 1.7f,  3.9f,  11.0f };
        static const float dampHz[4]= { 11000.0f, 3000.0f, 6200.0f, 4600.0f };
        static const float preMs[4] = { 3.0f, 14.0f, 24.0f, 42.0f };
        static const float dg[4]    = { 0.58f, 0.68f, 0.72f, 0.76f };
        static const float mod[4]   = { 0.0f, 0.25f, 0.4f, 0.9f };
        static const float outG[4]  = { 0.75f, 0.62f, 0.55f, 0.5f };
        static const float baseMs[8] = { 31.7f, 37.3f, 41.9f, 47.3f, 53.1f, 59.9f, 67.1f, 73.7f };
        static const float diffMs[8] = { 4.77f, 3.59f, 12.73f, 9.31f, 5.13f, 3.21f, 11.87f, 8.93f };

        for (int k = 0; k < 8; ++k)
        {
            len[k] = std::max (8, (int) (baseMs[k] * size[m] * 0.001f * sampleRate));
            g[k] = std::pow (10.0f, -3.0f * (float) len[k] / (rt60[m] * sampleRate));
            diffLen[k] = std::max (4, (int) (diffMs[k] * std::sqrt (size[m]) * 0.001f * sampleRate));
        }
        dampA = 1.0f - std::exp (-kTwoPi * dampHz[m] / sampleRate);
        preDelay = std::max (1, (int) (preMs[m] * 0.001f * sampleRate));
        diffG = dg[m];
        modDepth = mod[m] * 0.0012f * sampleRate;
        outGain = outG[m];
        static const float modHz[4] = { 0.31f, 0.43f, 0.57f, 0.71f };
        for (int i = 0; i < 4; ++i)
        {
            const float w = kTwoPi * modHz[i] / sampleRate;
            mcw[i] = std::cos (w); msw[i] = std::sin (w);
        }
    }
};

//==============================================================================
/** 24 dB/oct resonant low-pass for the end of the wet chain. FILTER fully clockwise bypasses it,
    fully counter-clockwise silences the effect. */
class WetFilter
{
public:
    void prepare (float sr) { sampleRate = sr; reset(); }
    void reset() { for (auto& s : st) s.reset(); cutS = 1.0f; bypS = 1.0f; gainS = 1.0f; }

    void process (float* L, float* R, int n, float filter01, float res01)
    {
        // control-rate smoothing (one step per sub-block)
        const float k = std::min (1.0f, (float) n / (0.03f * sampleRate));
        cutS += k * (filter01 - cutS);
        const float bypTarget = smoothstep (0.94f, 0.99f, filter01);
        bypS += k * (bypTarget - bypS);
        const float gainTarget = smoothstep (0.0f, 0.04f, filter01);
        gainS += k * (gainTarget - gainS);

        const float fc = 20.0f * std::pow (1000.0f, clamp01 (cutS));
        const float q2 = 0.9f + res01 * res01 * 16.0f;
        st[0].set (fc, 0.541f, sampleRate); st[1] = withCoeffs (st[1], st[0]);
        st[2].set (fc, q2, sampleRate);     st[3] = withCoeffs (st[3], st[2]);
        const float comp = 1.0f / (1.0f + res01 * res01 * 2.5f);   // keep resonance from getting too loud

        const float byp = bypS, g = gainS;
        for (int i = 0; i < n; ++i)
        {
            const float l = st[2].lp (st[0].lp (L[i])) * comp;
            const float r = st[3].lp (st[1].lp (R[i])) * comp;
            L[i] = (l + byp * (L[i] - l)) * g;
            R[i] = (r + byp * (R[i] - r)) * g;
        }
        for (auto& s : st) s.flush();
    }

private:
    Svf st[4];
    float sampleRate = 48000.0f, cutS = 1.0f, bypS = 1.0f, gainS = 1.0f;

    static Svf withCoeffs (Svf state, const Svf& c)
    {
        state.g = c.g; state.k = c.k; state.a1 = c.a1; state.a2 = c.a2; state.a3 = c.a3;
        return state;
    }
};

} // namespace mz
