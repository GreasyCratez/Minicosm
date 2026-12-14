// BENT tests for Minicosm (1.1.0). Built and run by tools/run_tests.py (and tools/build_all.py).
//
//   1. Bend Off is bit-identical to the stock engine: tests/stock/ is the 1.0.0 engine, unchanged. Every effect and
//      variation, plus the looper, HOLD, bypass and the global switches, is rendered through both with the same
//      input and the same (randomly varying) block sizes, the bend knobs set at random. Every sample must match.
//   2. Bend On with every bend at 0 (RAM 16 bit) is bit-identical too.
//   3. Every bend at full travel, alone and all together, on every effect: finite and bounded, and it changes the
//      sound.
//   4. Every factory program, through the real plugin class (src/Minicosm.cpp): finite, under full scale, not silent,
//      with a tail after the input stops.
//   5. CPU on this computer (x real time), the figure the README quotes.
//
// SPDX-License-Identifier: MIT

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <vector>

// The 1.0.0 engine, in its own namespace
#define mz mz_stock
#include "stock/Engine.h"
#undef mz

// The plugin (and with it the current engine, src/dsp/)
#include "../src/Minicosm.cpp"

namespace
{
int failures = 0;
int checks = 0;

void check (bool ok, const char* fmt, const char* a = "", double b = 0.0)
{
    ++checks;
    if (! ok)
    {
        std::printf ("  FAIL  ");
        std::printf (fmt, a, b);
        std::printf ("\n");
        ++failures;
    }
}

constexpr double kSr = 48000.0;

// Plucked notes with gaps and a little noise, so the onset detector and the capture buffer get real material.
void fillSignal (std::vector<float>& l, std::vector<float>& r, double sr, size_t silentFrom = (size_t) -1)
{
    uint32_t s = 12345u;
    const double notes[] = { 110.0, 220.0, 329.63, 440.0, 659.25, 880.0, 196.0 };
    const int step = (int) (0.31 * sr);
    for (size_t i = 0; i < l.size(); ++i)
    {
        s = s * 1664525u + 1013904223u;
        const int k = (int) (i / (size_t) step);
        const double t = (double) (i % (size_t) step) / sr;
        const double f = notes[k % 7];
        const double env = std::exp (-t * 7.0);
        double x = 0.45 * env * std::sin (2.0 * 3.14159265358979 * f * t) + 0.01 * ((double) (s >> 8) / 16777216.0 - 0.5);
        if (i >= silentFrom) x = 0.0;
        l[i] = (float) x;
        r[i] = (float) (0.85 * x);
    }
}

std::vector<int> blockSizes (size_t total, unsigned seed)
{
    std::vector<int> out;
    unsigned s = seed;
    for (size_t pos = 0; pos < total;)
    {
        s = s * 1664525u + 1013904223u;
        const int n = (int) std::min (total - pos, (size_t) (1 + (s >> 8) % 512u));
        out.push_back (n);
        pos += (size_t) n;
    }
    return out;
}

// The same settings for both engines (Params differ only by the BENT fields, which the stock one lacks)
struct Settings
{
    int effect = 0, variation = 0, subdiv = 2, timeMode = 0, reverbMode = 1, expTarget = 0;
    int inputMode = 0, inputLevel = 1, bypassStyle = 0, looperShape = 0, looperOp = 0;
    float activity = 0.5f, shape = 0.0f, filter = 1.0f, mix = 0.5f, repeats = 0.5f, space = 0.3f, loopLevel = 0.75f;
    float tempo = 120.0f, modFreq = 0.35f, modDepth = 0.0f, resonance = 0.2f, effectVolume = 0.75f, loopSpeed = 1.0f;
    float fadeTime = 0.0f, expression = 0.0f, outputDb = 0.0f;
    bool fxReverse = false, hold = false, looperOn = false, engage = true, loopReverse = false, preFx = false;
    bool looperOnly = false, burst = false, quantize = false, hostSync = true;
    bool tap = false, recPlayDub = false, stop = false, erase = false, undo = false;
};

template <typename P> P toParams (const Settings& s)
{
    P p;
    p.effect = s.effect; p.variation = s.variation; p.subdiv = s.subdiv; p.timeMode = s.timeMode;
    p.reverbMode = s.reverbMode; p.expTarget = s.expTarget; p.inputMode = s.inputMode; p.inputLevel = s.inputLevel;
    p.bypassStyle = s.bypassStyle; p.looperShape = s.looperShape; p.looperOp = s.looperOp;
    p.activity = s.activity; p.shape = s.shape; p.filter = s.filter; p.mix = s.mix; p.repeats = s.repeats;
    p.space = s.space; p.loopLevel = s.loopLevel; p.tempo = s.tempo; p.modFreq = s.modFreq; p.modDepth = s.modDepth;
    p.resonance = s.resonance; p.effectVolume = s.effectVolume; p.loopSpeed = s.loopSpeed; p.fadeTime = s.fadeTime;
    p.expression = s.expression; p.outputDb = s.outputDb;
    p.fxReverse = s.fxReverse; p.hold = s.hold; p.looperOn = s.looperOn; p.engage = s.engage;
    p.loopReverse = s.loopReverse; p.preFx = s.preFx; p.looperOnly = s.looperOnly; p.burst = s.burst;
    p.quantize = s.quantize; p.hostSync = s.hostSync; p.tap = s.tap; p.recPlayDub = s.recPlayDub; p.stop = s.stop;
    p.erase = s.erase; p.undo = s.undo;
    return p;
}

struct Bends
{
    bool on = false;
    float xtal = 0, rot = 0, ghost = 0, loop = 0, finger = 0, starve = 0;
    int ram = 0;
};

mz::Params withBends (mz::Params p, const Bends& b)
{
    p.bend = b.on; p.bXtal = b.xtal; p.bRot = b.rot; p.bGhost = b.ghost; p.bLoop = b.loop;
    p.bFinger = b.finger; p.bStarve = b.starve; p.bRam = b.ram;
    return p;
}

Bends randomBends (unsigned& s, bool on)
{
    auto u = [&s] { s = s * 1664525u + 1013904223u; return (float) (s >> 8) / 16777216.0f; };
    Bends b;
    b.on = on;
    b.xtal = u(); b.rot = u(); b.ghost = u(); b.loop = u(); b.finger = u(); b.starve = u();
    b.ram = (int) (u() * 3.0f) % 3;
    return b;
}

// A scene: a list of (settings, seconds) steps rendered one after the other into one engine.
struct Step { Settings s; double seconds; };

template <typename E, typename MakeParams>
std::vector<float> renderScene (E& e, const std::vector<Step>& steps, const std::vector<float>& inL,
                                const std::vector<float>& inR, unsigned seed, MakeParams make)
{
    size_t total = 0;
    for (auto& st : steps) total += (size_t) (st.seconds * kSr);
    total = std::min (total, inL.size());
    std::vector<float> l (inL.begin(), inL.begin() + (long) total), r (inR.begin(), inR.begin() + (long) total);
    const std::vector<int> sizes = blockSizes (total, seed);
    size_t pos = 0, stepEnd = 0, k = 0, b = 0;
    typename E::HostT host;
    while (pos < total && k < steps.size())
    {
        stepEnd += (size_t) (steps[k].seconds * kSr);
        auto p = make (steps[k].s);
        while (pos < std::min (stepEnd, total))
        {
            const int n = (int) std::min ((size_t) sizes[b % sizes.size()], std::min (stepEnd, total) - pos);
            ++b;
            e.engine.process (l.data() + pos, r.data() + pos, n, p, host);
            pos += (size_t) n;
        }
        ++k;
    }
    std::vector<float> out;
    out.reserve (2 * total);
    for (size_t i = 0; i < total; ++i) { out.push_back (l[i]); out.push_back (r[i]); }
    return out;
}

struct StockBox { using HostT = mz_stock::HostInfo; mz_stock::Engine engine; };
struct NewBox   { using HostT = mz::HostInfo;       mz::Engine engine; };

bool identical (const std::vector<float>& a, const std::vector<float>& b)
{
    return a.size() == b.size() && std::memcmp (a.data(), b.data(), a.size() * sizeof (float)) == 0;
}

struct Stats { bool finite = true; double peak = 0.0, rms = 0.0, tailRms = 0.0; };

Stats stats (const std::vector<float>& v, size_t tailFrom = (size_t) -1)
{
    Stats st;
    double acc = 0.0, tail = 0.0;
    size_t nTail = 0;
    for (size_t i = 0; i < v.size(); ++i)
    {
        if (! std::isfinite (v[i])) { st.finite = false; continue; }
        st.peak = std::max (st.peak, (double) std::fabs (v[i]));
        acc += (double) v[i] * v[i];
        if (i / 2 >= tailFrom) { tail += (double) v[i] * v[i]; ++nTail; }
    }
    st.rms = std::sqrt (acc / (double) std::max<size_t> (1, v.size()));
    st.tailRms = std::sqrt (tail / (double) std::max<size_t> (1, nTail));
    return st;
}

double dB (double x) { return 20.0 * std::log10 (std::max (1e-12, x)); }

std::vector<std::vector<Step>> scenes()
{
    std::vector<std::vector<Step>> out;
    // every effect and variation, settings varied across the set
    for (int fx = 0; fx < 11; ++fx)
        for (int v = 0; v < 4; ++v)
        {
            Settings s;
            s.effect = fx; s.variation = v;
            s.activity = 0.3f + 0.15f * (float) ((fx + v) % 5);
            s.repeats = 0.35f + 0.1f * (float) (v + 1);
            s.shape = (float) ((fx * 3 + v) % 4) / 3.0f;
            s.mix = 0.6f;
            s.modDepth = (v % 2) ? 0.35f : 0.0f;
            s.space = 0.2f + 0.1f * (float) v;
            s.reverbMode = v;
            s.filter = 0.7f + 0.1f * (float) (fx % 3);
            s.fxReverse = (fx + v) % 3 == 0;
            s.subdiv = (fx + v) % 6;
            s.timeMode = (fx % 4 == 3) ? 1 : 0;
            s.tempo = 96.0f + 6.0f * (float) fx;
            Settings s2 = s;
            s2.activity = std::min (1.0f, s.activity + 0.3f);
            s2.effect = (fx + 1) % 11;           // an effect change mid-scene (the old one fades out)
            out.push_back ({ { s, 1.6 }, { s2, 0.8 } });
        }
    // looper: record, play, overdub, undo, stop, erase; reverse at 2x; pre-FX; burst; trails bypass
    {
        Settings s; s.looperOn = true; s.effect = 3; s.mix = 0.5f; s.fadeTime = 0.3f;
        std::vector<Step> sc;
        sc.push_back ({ s, 0.4 });
        s.recPlayDub = ! s.recPlayDub; sc.push_back ({ s, 1.0 });   // record
        s.recPlayDub = ! s.recPlayDub; sc.push_back ({ s, 0.8 });   // play
        s.recPlayDub = ! s.recPlayDub; sc.push_back ({ s, 0.6 });   // overdub
        s.undo = ! s.undo;             sc.push_back ({ s, 0.4 });
        s.loopReverse = true; s.loopSpeed = 2.0f; sc.push_back ({ s, 0.6 });
        s.preFx = true; s.quantize = true; sc.push_back ({ s, 0.5 });
        s.stop = ! s.stop;             sc.push_back ({ s, 0.4 });
        s.bypassStyle = 1; s.engage = false; sc.push_back ({ s, 0.5 });
        s.engage = true; s.erase = ! s.erase; sc.push_back ({ s, 0.3 });
        s.burst = true; s.recPlayDub = ! s.recPlayDub; sc.push_back ({ s, 0.5 });
        s.recPlayDub = ! s.recPlayDub; sc.push_back ({ s, 0.5 });
        out.push_back (sc);
    }
    // HOLD, looper only, stereo input / instrument level, expression, tap tempo, true bypass
    {
        Settings s; s.effect = 0; s.variation = 3; s.inputMode = 1; s.inputLevel = 0; s.mix = 0.7f;
        std::vector<Step> sc;
        sc.push_back ({ s, 0.6 });
        s.hold = true;  sc.push_back ({ s, 0.8 });
        s.hold = false; s.expTarget = 3; s.expression = 0.4f; sc.push_back ({ s, 0.4 });
        s.tap = ! s.tap; sc.push_back ({ s, 0.45 });
        s.tap = ! s.tap; sc.push_back ({ s, 0.45 });
        s.tap = ! s.tap; sc.push_back ({ s, 0.3 });
        s.looperOnly = true; s.looperOn = true; sc.push_back ({ s, 0.5 });
        s.bypassStyle = 2; s.engage = false; sc.push_back ({ s, 0.3 });
        s.engage = true; s.outputDb = -6.0f; sc.push_back ({ s, 0.3 });
        out.push_back (sc);
    }
    return out;
}

// ---- the plugin, driven the way the host drives it
struct PluginRun
{
    std::vector<float> out;   // interleaved L/R
    double seconds = 0.0;     // wall time
};

PluginRun runProgram (int program, const std::vector<float>& inL, const std::vector<float>& inR, int block)
{
    auto plug = std::make_unique<Minicosm>();
    plug->internalSetSampleRate (kSr);
    plug->internalSetBlockSize (block);
    plug->setProgram (program);
    plug->internalResume();
    std::vector<float> l (inL), r (inR);
    PluginRun res;
    const auto t0 = std::chrono::steady_clock::now();
    for (size_t pos = 0; pos < l.size(); pos += (size_t) block)
    {
        const int n = (int) std::min ((size_t) block, l.size() - pos);
        float* io[2] = { l.data() + pos, r.data() + pos };
        plug->internalProcess (io, io, n);   // in place, as on the MPC
    }
    res.seconds = std::chrono::duration<double> (std::chrono::steady_clock::now() - t0).count();
    for (size_t i = 0; i < l.size(); ++i) { res.out.push_back (l[i]); res.out.push_back (r[i]); }
    return res;
}
} // namespace

int main()
{
    std::printf ("Minicosm BENT tests\n");
    std::vector<float> inL ((size_t) (kSr * 8.0)), inR (inL.size());
    fillSignal (inL, inR, kSr);

    // ---- 1 + 2: bit identity with the 1.0.0 engine ------------------------------------------------------------
    const auto all = scenes();
    int identicalOff = 0, identicalZero = 0;
    unsigned rs = 777u;
    for (size_t k = 0; k < all.size(); ++k)
    {
        char name[64];
        std::snprintf (name, sizeof (name), "scene %d", (int) k);
        auto stock = std::make_unique<StockBox>();
        stock->engine.prepare (kSr, 32);
        const auto ref = renderScene (*stock, all[k], inL, inR, 100u + (unsigned) k,
                                      [] (const Settings& s) { return toParams<mz_stock::Params> (s); });

        const Bends off = randomBends (rs, false);
        auto e1 = std::make_unique<NewBox>();
        e1->engine.prepare (kSr, 32);
        const auto a = renderScene (*e1, all[k], inL, inR, 100u + (unsigned) k,
                                    [&off] (const Settings& s) { return withBends (toParams<mz::Params> (s), off); });
        check (identical (ref, a), "%s: Bend Off (bend knobs at random) differs from the 1.0.0 engine", name);
        identicalOff += identical (ref, a) ? 1 : 0;

        Bends zero; zero.on = true;
        auto e2 = std::make_unique<NewBox>();
        e2->engine.prepare (kSr, 32);
        const auto z = renderScene (*e2, all[k], inL, inR, 100u + (unsigned) k,
                                    [&zero] (const Settings& s) { return withBends (toParams<mz::Params> (s), zero); });
        check (identical (ref, z), "%s: Bend On with every bend at 0 differs from the 1.0.0 engine", name);
        identicalZero += identical (ref, z) ? 1 : 0;
    }
    std::printf ("  Bend Off bit-identical to 1.0.0: %d / %d scenes (44 effect x variation, looper, hold/bypass)\n",
                 identicalOff, (int) all.size());
    std::printf ("  Bend On, every bend at 0, bit-identical: %d / %d scenes\n", identicalZero, (int) all.size());

    // ---- 3: every bend at full travel ----------------------------------------------------------------------
    const char* bendNames[] = { "Xtal", "Bit Rot", "Ghost", "Loopback", "Finger", "Starve", "RAM 8 bit", "all" };
    double worst = 0.0;
    for (int bi = 0; bi < 8; ++bi)
    {
        int changed = 0;
        for (int fx = 0; fx < 11; ++fx)
        {
            Settings s; s.effect = fx; s.variation = fx % 4; s.mix = 0.6f; s.activity = 0.7f; s.repeats = 0.8f;
            s.space = 0.4f;
            Bends b; b.on = true;
            switch (bi)
            {
                case 0: b.xtal = 1; break;
                case 1: b.rot = 1; break;
                case 2: b.ghost = 1; break;
                case 3: b.loop = 1; break;
                case 4: b.finger = 1; break;
                case 5: b.starve = 1; break;
                case 6: b.ram = 2; break;
                default: b.xtal = b.rot = b.ghost = b.loop = b.finger = b.starve = 1; b.ram = 2; break;
            }
            std::vector<Step> sc { { s, 3.0 } };
            auto e = std::make_unique<NewBox>();
            e->engine.prepare (kSr, 32);
            const auto bent = renderScene (*e, sc, inL, inR, 9u, [&b] (const Settings& x) { return withBends (toParams<mz::Params> (x), b); });
            auto e0 = std::make_unique<NewBox>();
            e0->engine.prepare (kSr, 32);
            const auto plain = renderScene (*e0, sc, inL, inR, 9u, [] (const Settings& x) { return toParams<mz::Params> (x); });
            const Stats st = stats (bent);
            char name[64];
            std::snprintf (name, sizeof (name), "%s on %s", bendNames[bi], mz::effectName (fx));
            check (st.finite, "%s: non-finite output", name);
            check (st.peak < 1.0, "%s: peak %.2f (the bent soft limiter keeps it under full scale)", name, st.peak);
            worst = std::max (worst, st.peak);
            changed += identical (bent, plain) ? 0 : 1;
        }
        check (changed >= 9, "%s at full travel changes too few effects (%g of 11)", bendNames[bi], (double) changed);
    }
    std::printf ("  every bend at full travel, alone and together, 11 effects: finite, worst peak %.2f\n", worst);

    // ---- 4 + 5: every factory program through the plugin ---------------------------------------------------
    std::vector<float> pl ((size_t) (kSr * 9.0)), pr (pl.size());
    const size_t silentFrom = (size_t) (kSr * 6.0);
    fillSignal (pl, pr, kSr, silentFrom);
    auto probe = std::make_unique<Minicosm>();
    check (probe->numParams() == 50, "the plugin has %s%g parameters, expected 50", "", (double) probe->numParams());
    const int numProgs = probe->numPrograms();
    check (numProgs == 17, "%s%g programs, expected 17", "", (double) numProgs);
    double cpuWorst = 0.0, cpuSum = 0.0;
    for (int k = 0; k < numProgs; ++k)
    {
        const PluginRun run = runProgram (k, pl, pr, 256);
        const Stats st = stats (run.out, silentFrom);
        const char* name = probe->programName (k);
        check (st.finite, "program %s: non-finite output", name);
        check (st.peak < 1.0, "program %s: peak %.3f reaches full scale", name, st.peak);
        check (dB (st.rms) > -45.0, "program %s: nearly silent (%.1f dB RMS)", name, dB (st.rms));
        check (dB (st.tailRms) < dB (st.rms), "program %s: the tail (%.1f dB) builds up after the input stops", name,
               dB (st.tailRms));
        check (dB (st.tailRms) > -70.0, "program %s: no tail at all (%.1f dB)", name, dB (st.tailRms));
        const double xrt = (double) pl.size() / kSr / std::max (1e-9, run.seconds);
        cpuWorst = std::max (cpuWorst, 100.0 / xrt);
        cpuSum += 100.0 / xrt;
        std::printf ("  program %-20s peak %5.3f  rms %6.1f dB  tail %6.1f dB  %6.0fx real time\n", name, st.peak,
                     dB (st.rms), dB (st.tailRms), xrt);
    }
    std::printf ("  CPU on this computer: %.2f %% of one core on average, %.2f %% worst program (48 kHz, 256 frames)\n",
                 cpuSum / numProgs, cpuWorst);

    // Bend Off through the plugin: a program with Bend toggled off must equal the same program in the stock
    // parameter state (Bend is the only difference).
    {
        auto a = std::make_unique<Minicosm>();
        auto b = std::make_unique<Minicosm>();
        for (auto* p : { a.get(), b.get() }) { p->internalSetSampleRate (kSr); p->internalSetBlockSize (256); }
        a->setProgram (12);                                       // Bent: Snow Globe
        a->set (Minicosm::kBend, 0.0f);
        b->setProgram (12);
        for (int i = Minicosm::kBXtal; i < Minicosm::kBend; ++i) b->set (i, 0.0f);
        b->set (Minicosm::kBend, 0.0f);
        a->internalResume(); b->internalResume();
        std::vector<float> l1 (pl), r1 (pr), l2 (pl), r2 (pr);
        for (size_t pos = 0; pos < l1.size(); pos += 256)
        {
            const int n = (int) std::min ((size_t) 256, l1.size() - pos);
            float* io1[2] = { l1.data() + pos, r1.data() + pos };
            float* io2[2] = { l2.data() + pos, r2.data() + pos };
            a->internalProcess (io1, io1, n);
            b->internalProcess (io2, io2, n);
        }
        check (identical (l1, l2) && identical (r1, r2), "%splugin: Bend Off with bend knobs up differs from knobs at 0");
    }

    if (failures == 0)
        std::printf ("BENT TESTS PASS (%d checks)\n", checks);
    else
        std::printf ("BENT TESTS FAIL: %d of %d checks\n", failures, checks);
    return failures == 0 ? 0 : 1;
}
