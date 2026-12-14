// Looper.h - the 60-second stereo phrase looper.
//
// One base phrase plus one overdub layer (so UNDO can clear every overdub at once), forward or
// reverse playback at 1/4x .. 4x (tape style: pitch follows speed), fade in/out, BURST and QUANTIZE.
// Clearing big buffers on the audio thread would be slow, so the overdub layer is cleared lazily
// in chunks: every chunk carries a generation number and is only zeroed when next touched.
#pragma once

#include "Util.h"

namespace mz
{
class Looper
{
public:
    enum State { empty, recording, playing, overdubbing, stopped };
    enum FadeShape { fadeInOut, fadeInOnly, fadeOutOnly };

    struct Settings
    {
        bool  reverse = false;
        float speed = 1.0f;       // 0.25 .. 4
        float level = 1.0f;       // playback gain
        float fadeSeconds = 0.0f;
        int   fadeShape = fadeInOut;
        bool  burst = false;
        bool  quantize = false;
        bool  recDubPlay = false; // record order: false = Rec > Play > Dub, true = Rec > Dub > Play
        float quarterSamples = 24000.0f;
    };

    static constexpr float kMaxSeconds = 60.0f;
    static constexpr int kChunk = 4096;

    void prepare (float sr)
    {
        sampleRate = sr;
        maxLen = (int) (kMaxSeconds * sr);
        const int alloc = ((maxLen + kChunk) / kChunk + 1) * kChunk;
        baseL.assign ((size_t) alloc, 0.0f); baseR.assign ((size_t) alloc, 0.0f);
        dubL.assign ((size_t) alloc, 0.0f);  dubR.assign ((size_t) alloc, 0.0f);
        chunkGen.assign ((size_t) (alloc / kChunk), 0u);
        generation = 1;
        reset();
    }

    void reset()
    {
        state = empty; len = 0; recPos = 0; pos = 0.0; fade = 0.0f; fadeTarget = 0.0f;
        closeAt = -1; ++generation; stopAfterFade = false; lastWriteIdx = -1;
    }

    //==============================================================================
    // Footswitch actions. They are called from the audio thread between sub-blocks.

    /** Left footswitch while the looper is on (press). */
    void pressRecPlayDub (const Settings& s)
    {
        if (s.burst)
        {
            // BURST: every press throws the old loop away and records while held
            erase();
            startRecording();
            return;
        }
        switch (state)
        {
            case empty:       startRecording(); break;
            case recording:   closeLoop (s, s.recDubPlay ? overdubbing : playing); break;
            case playing:     state = overdubbing; break;
            case overdubbing: state = playing; break;
            case stopped:     startPlayback (s); break;
        }
    }

    /** Left footswitch released (only matters for BURST). */
    void releaseRecPlayDub (const Settings& s)
    {
        if (s.burst && state == recording) closeLoop (s, playing);
    }

    /** Right footswitch while the looper is on (press): stop, keeping the loop. */
    void pressStop (const Settings& s)
    {
        if (state == recording) { closeLoopRaw (stopped); fade = 0.0f; fadeTarget = 0.0f; return; }
        if (state == playing || state == overdubbing)
        {
            if (s.fadeShape != fadeInOnly && s.fadeSeconds > 0.01f) { state = playing; fadeTarget = 0.0f; stopAfterFade = true; }
            else { state = stopped; fade = 0.0f; fadeTarget = 0.0f; }
        }
    }

    /** Right footswitch held: erase the loop. */
    void erase() { state = empty; len = 0; recPos = 0; pos = 0.0; ++generation; closeAt = -1; fade = 0; fadeTarget = 0; stopAfterFade = false; }

    /** Left footswitch held: clear every overdub, back to the first phrase. */
    void undo() { if (state != empty && state != recording) { ++generation; if (state == overdubbing) state = playing; } }

    /** Looper switched off (or pedal bypassed): fade out and stop, the loop is kept. */
    void stopForOff (float fadeSec)
    {
        if (state == recording) { closeLoopRaw (playing); }
        if (state == playing || state == overdubbing)
        {
            state = playing; fadeTarget = 0.0f; stopAfterFade = true;
            offFadeSec = std::max (0.01f, fadeSec);
        }
    }

    /** Explicit MIDI commands (CC 28 Record, 29 Play, 30 Overdub). */
    void cmdRecord (const Settings& s)
    {
        if (state == empty || s.burst) { erase(); startRecording(); }
        else if (state == playing) state = overdubbing;
        else if (state == stopped) { startPlayback (s); state = overdubbing; }
    }
    void cmdPlay (const Settings& s)
    {
        if (state == recording) closeLoop (s, playing);
        else if (state == overdubbing) state = playing;
        else if (state == stopped) startPlayback (s);
    }
    void cmdOverdub (const Settings& s)
    {
        if (state == recording) closeLoop (s, overdubbing);
        else if (state == playing) state = overdubbing;
        else if (state == stopped) { startPlayback (s); state = overdubbing; }
        else if (state == empty) startRecording();
    }

    //==============================================================================
    // Saving and loading loops (not used by the MPC build).
    int length() const { return len; }
    int maxLength() const { return maxLen; }

    /** Base phrase plus the overdub layer, mixed down. May be called from another thread (benign race). */
    void readMix (int start, int count, float* l, float* r) const
    {
        for (int i = 0; i < count; ++i)
        {
            const int k = start + i;
            float a = 0.0f, b = 0.0f;
            if (k >= 0 && k < len)
            {
                a = baseL[(size_t) k]; b = baseR[(size_t) k];
                if (chunkGen[(size_t) (k / kChunk)] == generation) { a += dubL[(size_t) k]; b += dubR[(size_t) k]; }
            }
            l[i] = a; r[i] = b;
        }
    }

    void beginImport() { erase(); importing = true; }
    void importChunk (const float* l, const float* r, int start, int count)
    {
        for (int i = 0; i < count; ++i)
        {
            const int k = start + i;
            if (k < 0 || k >= maxLen) break;
            baseL[(size_t) k] = l[i]; baseR[(size_t) k] = r[i];
        }
    }
    void finishImport (int length)
    {
        importing = false;
        len = std::max (0, std::min (length, maxLen));
        ++generation;
        pos = 0.0; fade = 0.0f; fadeTarget = 0.0f; stopAfterFade = false;
        state = len > 64 ? stopped : empty;
        if (state == empty) len = 0;
    }
    bool isImporting() const { return importing; }

    //==============================================================================
    /** Records `in` (when recording / overdubbing) and ADDS playback into out. */
    void process (const float* inL, const float* inR, float* outL, float* outR, int n, const Settings& s)
    {
        if (state == empty || state == stopped || importing) return;

        if (state == recording)
        {
            for (int i = 0; i < n; ++i)
            {
                if (recPos >= maxLen) { closeLoopRaw (s.recDubPlay ? overdubbing : playing); break; }
                baseL[(size_t) recPos] = inL[i];
                baseR[(size_t) recPos] = inR[i];
                ++recPos;
                if (closeAt > 0 && recPos >= closeAt) { closeLoopRaw (pendingAfterClose); break; }
            }
            if (state == recording) return;
        }

        const float fadeSec = stopAfterFade && offFadeSec > 0.0f ? offFadeSec : s.fadeSeconds;
        const float fadeStep = 1.0f / std::max (64.0f, fadeSec * sampleRate);
        const double rate = (double) clampf (s.speed, 0.25f, 4.0f) * (s.reverse ? -1.0 : 1.0);
        const double L = (double) len;
        const float lvl = s.level;

        for (int i = 0; i < n; ++i)
        {
            if (fade < fadeTarget)      fade = std::min (fadeTarget, fade + fadeStep);
            else if (fade > fadeTarget) fade = std::max (fadeTarget, fade - fadeStep);

            const int i0 = (int) pos;
            const float t = (float) (pos - (double) i0);
            const int i1 = i0 + 1 >= len ? 0 : i0 + 1;

            float l = baseL[(size_t) i0] + t * (baseL[(size_t) i1] - baseL[(size_t) i0]);
            float r = baseR[(size_t) i0] + t * (baseR[(size_t) i1] - baseR[(size_t) i0]);
            if (chunkGen[(size_t) (i0 / kChunk)] == generation && chunkGen[(size_t) (i1 / kChunk)] == generation)
            {
                l += dubL[(size_t) i0] + t * (dubL[(size_t) i1] - dubL[(size_t) i0]);
                r += dubR[(size_t) i0] + t * (dubR[(size_t) i1] - dubR[(size_t) i0]);
            }

            // short crossfade around the loop point so the seam never clicks
            const float seam = seamGain (pos, L);
            const float g = fade * lvl * seam;

            if (state == overdubbing && i0 != lastWriteIdx)
            {
                touchChunk (i0);
                dubL[(size_t) i0] += inL[i];
                dubR[(size_t) i0] += inR[i];
                lastWriteIdx = i0;
            }

            outL[i] += l * g;
            outR[i] += r * g;

            pos += rate;
            if (pos >= L) pos -= L;
            if (pos < 0.0) pos += L;
            if (pos >= L || pos < 0.0) pos = 0.0;
        }

        if (stopAfterFade && fade <= 0.0f)
        {
            state = stopped; stopAfterFade = false; offFadeSec = 0.0f;
            pos = s.reverse ? std::max (0.0, L - 1.0) : 0.0;
        }
    }

    //==============================================================================
    State getState() const { return state; }
    bool hasLoop() const { return len > 0; }
    float positionFraction() const { return len > 0 ? (float) (pos / (double) len) : (state == recording ? (float) recPos / (float) maxLen : 0.0f); }
    float lengthSeconds() const { return (float) (state == recording ? recPos : len) / sampleRate; }
    float recordSecondsLeft() const { return state == recording ? (float) (maxLen - recPos) / sampleRate : kMaxSeconds; }
    bool fadingOut() const { return stopAfterFade; }

private:
    std::vector<float> baseL, baseR, dubL, dubR;
    std::vector<uint32_t> chunkGen;
    uint32_t generation = 1;
    float sampleRate = 48000.0f;
    int maxLen = 0, len = 0, recPos = 0, closeAt = -1, lastWriteIdx = -1;
    double pos = 0.0;
    State state = empty, pendingAfterClose = playing;
    float fade = 0.0f, fadeTarget = 0.0f, offFadeSec = 0.0f;
    bool stopAfterFade = false, importing = false;

    void startRecording()
    {
        state = recording; recPos = 0; len = 0; closeAt = -1; ++generation;
        fade = 1.0f; fadeTarget = 1.0f; stopAfterFade = false; lastWriteIdx = -1;
    }

    void startPlayback (const Settings& s)
    {
        state = playing;
        pos = s.reverse ? std::max (0.0, (double) len - 1.0) : 0.0;
        fade = (s.fadeShape != fadeOutOnly && s.fadeSeconds > 0.01f) ? 0.0f : 1.0f;
        fadeTarget = 1.0f; stopAfterFade = false;
    }

    void closeLoop (const Settings& s, State next)
    {
        if (s.quantize && recPos > 0)
        {
            const int q = std::max (64, (int) s.quarterSamples);
            int target = (int) std::lround ((double) recPos / (double) q) * q;
            target = std::max (q, std::min (target, maxLen - (maxLen % q)));
            if (target > recPos) { closeAt = target; pendingAfterClose = next; return; }   // keep recording to the beat
            recPos = target;
        }
        closeLoopRaw (next);
    }

    void closeLoopRaw (State next)
    {
        len = std::max (64, recPos);
        closeAt = -1;
        state = next;
        pos = 0.0;
        fade = 1.0f; fadeTarget = 1.0f;
        lastWriteIdx = -1;
    }

    void touchChunk (int idx)
    {
        const size_t c = (size_t) (idx / kChunk);
        if (chunkGen[c] != generation)
        {
            std::memset (&dubL[c * kChunk], 0, sizeof (float) * kChunk);
            std::memset (&dubR[c * kChunk], 0, sizeof (float) * kChunk);
            chunkGen[c] = generation;
        }
    }

    float seamGain (double p, double L) const
    {
        const double x = std::min (p, L - p);
        const double w = std::min (0.004 * sampleRate, L * 0.25);
        return x >= w ? 1.0f : (float) (0.25 + 0.75 * (x / w));
    }
};

} // namespace mz
