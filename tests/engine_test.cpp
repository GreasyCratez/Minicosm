// Engine tests for Minicosm: runs mz::Engine directly (no plugin framework) and checks that
//   1. every effect and variation (11 x 4) gives finite, bounded output at 44.1 and 48 kHz, with block sizes that
//      vary from 1 to 512 frames, forward and reverse,
//   2. every effect makes a wet signal (the output differs from the dry input at MIX 100 %),
//   3. HOLD, the phrase looper (record, play, overdub, stop, undo, erase) and the bypass give finite output,
//   4. reset() during playback does not produce bad values.
// Exit code 0 = pass. tools/build_all.py builds and runs it.
#include "dsp/Engine.h"

#include <cmath>
#include <cstdio>
#include <memory>
#include <vector>

namespace
{
int failures = 0;

void check (bool ok, const char* what, const char* name)
{
    if (! ok)
    {
        std::printf ("FAIL  %s: %s\n", name, what);
        ++failures;
    }
}

// Plucked notes with gaps, so the onset detector and the capture buffer get real material.
void fillSignal (std::vector<float>& l, std::vector<float>& r, double sr)
{
    mz::Rng rng;
    const double notes[] = { 110.0, 220.0, 329.63, 440.0, 659.25, 880.0 };
    const int step = (int) (0.25 * sr);
    for (size_t i = 0; i < l.size(); ++i)
    {
        const int k = (int) (i / (size_t) step);
        const double t = (double) (i % (size_t) step) / sr;
        const double f = notes[k % 6];
        const double env = std::exp (-t * 9.0);
        const double s = 0.5 * env * std::sin (2.0 * 3.14159265358979 * f * t) + 0.01 * (rng.uni() - 0.5);
        l[i] = (float) s;
        r[i] = (float) (0.9 * s);
    }
}

struct Result { bool finite = true; float peak = 0.0f; double diff = 0.0; };

Result run (mz::Engine& e, const mz::Params& p, const std::vector<float>& inL, const std::vector<float>& inR,
            unsigned seed, int len = -1)
{
    Result res;
    mz::HostInfo host;
    const int total = len < 0 ? (int) inL.size() : len;
    std::vector<float> l (inL.begin(), inL.begin() + total), r (inR.begin(), inR.begin() + total);
    unsigned s = seed;
    for (int pos = 0; pos < total;)
    {
        s = s * 1664525u + 1013904223u;
        const int n = std::min (total - pos, 1 + (int) ((s >> 8) % 512u));
        e.process (l.data() + pos, r.data() + pos, n, p, host);
        pos += n;
    }
    for (int i = 0; i < total; ++i)
    {
        if (! std::isfinite (l[(size_t) i]) || ! std::isfinite (r[(size_t) i]))
            res.finite = false;
        res.peak = std::max (res.peak, std::max (std::fabs (l[(size_t) i]), std::fabs (r[(size_t) i])));
        res.diff += std::fabs (l[(size_t) i] - inL[(size_t) i]);
    }
    res.diff /= std::max (1, total);
    return res;
}
} // namespace

int main()
{
    const double rates[] = { 44100.0, 48000.0 };
    int combos = 0;
    for (double sr : rates)
    {
        auto e = std::make_unique<mz::Engine>();
        e->prepare (sr, 32);
        std::vector<float> inL ((size_t) (sr * 3.0)), inR (inL.size());
        fillSignal (inL, inR, sr);

        for (int fx = 0; fx < mz::kNumEffects; ++fx)
            for (int v = 0; v < 4; ++v)
            {
                char name[64];
                std::snprintf (name, sizeof (name), "%s %c @ %.0f Hz", mz::effectName (fx), 'A' + v, sr);
                mz::Params p;
                p.effect = fx;
                p.variation = v;
                p.mix = 1.0f;
                p.activity = 0.8f;
                p.repeats = 0.7f;
                p.modDepth = 0.3f;
                p.fxReverse = (fx + v) % 2 == 1;
                e->reset();
                const Result res = run (*e, p, inL, inR, (unsigned) (fx * 4 + v + 1));
                check (res.finite, "non-finite output", name);
                check (res.peak < 8.0f, "output peak above 8", name);
                check (res.diff > 1e-4, "no wet signal", name);
                ++combos;
            }

        // HOLD, then the phrase looper: every change of a trigger parameter is one press.
        {
            char name[64];
            std::snprintf (name, sizeof (name), "hold + looper @ %.0f Hz", sr);
            e->reset();
            mz::Params p;
            p.looperOn = true;
            p.hold = true;
            Result res = run (*e, p, inL, inR, 7u, (int) (sr * 0.5));
            check (res.finite, "non-finite output (hold)", name);
            p.hold = false;
            bool* triggers[] = { &p.recPlayDub, &p.recPlayDub, &p.recPlayDub, &p.undo, &p.stop, &p.recPlayDub, &p.erase };
            for (bool* t : triggers)
            {
                *t = ! *t;
                res = run (*e, p, inL, inR, 11u, (int) (sr * 0.6));
                check (res.finite, "non-finite output (looper)", name);
                check (res.peak < 8.0f, "output peak above 8 (looper)", name);
            }
            p.loopReverse = true;
            p.loopSpeed = 2.0f;
            res = run (*e, p, inL, inR, 13u);
            check (res.finite, "non-finite output (reverse looper)", name);
            p.engage = false;
            res = run (*e, p, inL, inR, 17u, (int) (sr * 0.5));
            check (res.finite, "non-finite output (bypass)", name);
        }

        // reset() in the middle of playback
        {
            char name[64];
            std::snprintf (name, sizeof (name), "reset during playback @ %.0f Hz", sr);
            mz::Params p;
            p.effect = mz::haze;
            p.space = 1.0f;
            Result res = run (*e, p, inL, inR, 19u, (int) (sr * 1.0));
            e->reset();
            res = run (*e, p, inL, inR, 23u, (int) (sr * 1.0));
            check (res.finite, "non-finite output after reset", name);
        }
    }

    if (failures == 0)
        std::printf ("ENGINE TESTS PASS (%d effect settings, looper, hold, bypass, reset)\n", combos);
    else
        std::printf ("ENGINE TESTS FAIL: %d problem(s)\n", failures);
    return failures == 0 ? 0 : 1;
}
