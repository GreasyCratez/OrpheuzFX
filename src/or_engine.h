// Orpheuz FX's sound: the Orpheuz machine with a way in. Original code (MIT).
//
//   The incoming audio does three things at once:
//     1 it is LISTENED to: its loudness, or how much of it lies at each voice's own pitch, opens the eight voices (listen());
//     2 it BENDS the voices: the audio itself is added to their FM input;
//     3 it goes TO SPACE: through the same two delay lines and the distortion as the voices, and so into Total FB too.
//   A governor keeps the machine no louder than what comes in. The clean input meets it at Mix, sample for sample: no latency.
//
//   The machine:
//
//   8 envelopes (contact pressure charges them; Hold is a floor beside them) sit INSIDE 8 linear oscillators. Each oscillator runs at
//   4x the sample rate (2x from 88.2 kHz up):
//       f = tune * vibrato * drift * (a little envelope) + K(Mod) * source      in Hz; a core pushed below zero stalls, it never runs backwards
//       a triangle, pushed into a saturator by Sharp (anti-derivative form, so it does not alias), off centre while the envelope is low
//   source: the source pair's two voices AFTER their envelopes, AC-coupled, one oversampled sample late; or the hyper LFO; or, with
//   Total FB, the instrument's own output after the distortion, one output sample plus the down-sampler (12 samples at 2x) late.
//   voices + bleed -> down-sample -> two delay lines with cross feedback -> distortion -> warmth -> Volume.
//
// The eight voices are worked out side by side in one vector. Vectors live on the stack; members are plain floats (32-bit ARM's
// allocator does not align to 32). No libm call per sample. Numbers marked (o) are our own reading: see docs/DESIGN.md.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace orf {
constexpr int VOICES = 8, PAIRS = 4, TICK = 32;
constexpr float kPi = 3.14159265358979f, kTwoPi = 6.28318530717959f;
inline float clampf(float x, float lo, float hi) { return x < hi ? (x > lo ? x : lo) : hi; }      // NaN comes out as hi
inline float fastSin(float p) {                              // sin(2 pi p), parabolic, within about 0.1 %
    float x = 2.0f * (p - std::floor(p)) - 1.0f;
    float y = 4.0f * x * (1.0f - std::fabs(x));
    return -(0.225f * (y * std::fabs(y) - y) + y);
}
inline float curve(float x, float bend) { return x <= 0 ? 0.0f : std::pow(x, bend); }

typedef float V __attribute__((vector_size(32)));
typedef int32_t VI __attribute__((vector_size(32)));
typedef float Q __attribute__((vector_size(16)));
typedef int32_t QI __attribute__((vector_size(16)));
#define ORF_INLINE inline __attribute__((always_inline))
ORF_INLINE void load(V& v, const float* p) { std::memcpy(&v, p, sizeof v); }
ORF_INLINE void store(float* p, const V& v) { std::memcpy(p, &v, sizeof v); }
ORF_INLINE void load(Q& v, const float* p) { std::memcpy(&v, p, sizeof v); }
ORF_INLINE void store(float* p, const Q& v) { std::memcpy(p, &v, sizeof v); }

// x / sqrt(1 + x^2) averaged over the step from one sample to the next: (x0 + x1) / (root(x0) + root(x1)), exact and never 0 / 0.
struct Sat {
    float x = 0, r = 1;
    float operator()(float in) {
        const float q = std::sqrt(1.0f + in * in), y = (in + x) / (q + r);
        x = in; r = q;
        return y;
    }
};
inline float limit(float x) { return x / std::sqrt(1.0f + x * x); }

struct Rng {
    uint32_t s = 0x6d2b79f5u;
    float bi() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return float(int32_t(s)) * (1.0f / 2147483648.0f); }
};

// Half-band FIR, two channels, halves the rate. N side taps a side; Kaiser window, worked out once.
template <int N> struct Half {
    float c[N] = {0}, z[2][8 * N] = {{0}};
    int w = 0;
    static constexpr int L = 4 * N - 1;
    Half() {
        auto i0 = [](double x) { double s = 1, t = 1; for (int k = 1; k < 30; k++) { t *= x / (2 * k) * x / (2 * k); s += t; } return s; };
        double sum = 0;
        for (int k = 0; k < N; k++) {
            const double n = 2 * k + 1, r = n / (2.0 * N);
            c[k] = float(std::sin(3.14159265358979 * n / 2) / (3.14159265358979 * n) * i0(7.0 * std::sqrt(1 - r * r)) / i0(7.0));
            sum += 2 * c[k];
        }
        for (auto& x : c) x *= float(0.5 / sum);
    }
    void clear() { std::memset(z, 0, sizeof z); w = 0; }
    void push(float l, float r) {
        if (++w >= L) w = 0;
        z[0][w] = z[0][w + L] = l; z[1][w] = z[1][w + L] = r;
    }
    void read(float& l, float& r) const {
        const float *a = &z[0][w + 1], *b = &z[1][w + 1];     // a[0] oldest .. a[L - 1] newest
        const int m = 2 * N - 1;
        float x = 0.5f * a[m], y = 0.5f * b[m];
        for (int k = 0; k < N; k++) { const int d = 2 * k + 1; x += c[k] * (a[m - d] + a[m + d]); y += c[k] * (b[m - d] + b[m + d]); }
        l = x; r = y;
    }
};

// What the panel asks for, in engine units, written once a block.
struct Settings {
    float note[VOICES] = {0};            // MIDI note of every voice before the group's Pitch
    float pitch[2] = {0};                // semitones
    float sharp[PAIRS] = {0}, mod[PAIRS] = {0};
    int src[PAIRS] = {1, 1, 1, 1};       // 0 LFO CV, 1 off, 2 voices
    bool fast[PAIRS] = {false};
    float hold[2] = {0};
    bool total = false, vib = false, ring = false, awake = true;
    float fa = 1, fb = 1;
    bool both = false, link = false;
    float time[2] = {0.24f, 0.37f}, feed = 0.3f, mix = 0, dmod[2] = {0};
    bool self = false, square = false;
    float drive = 0, xmix = 0;
    float glide = 0.04f, drift = 0, bleed = 0, slow = 0, warm = 0, width = 0, breath = 0, bspeed = 0.1f, bend = 0;
    // the way in and the way out
    float gain = 1, lowCut = 20, highCut = 20000, space = 1;     // conditioning of what the machine hears; how much of it goes to the delay
    float follow = 0, sense = 0.5f, rise = 0.02f, fall = 0.4f, focus = 0.4f, inBend = 0;
    bool byPitch = true;
    float voices = 1, duck = 0, machine = 1, blend = 0.5f, volume = 1;
};

constexpr float kFmHz = 4000;            // Hz of bend for one full voice at Mod 100 (o)
constexpr float kFmBend = 2.5f;          // the knob's curve (o)
constexpr float kLfoCv = 0.5f;           // the LFO's level into the same input (o)
constexpr float kFmLow = 3.0f, kFmHigh = 9000.0f;                              // Hz, the coupling capacitor and the circuit's top end (o)
constexpr float kReleaseSlow = 20.0f, kReleaseFast = 0.45f;                    // seconds to fall 60 dB: review / (o)
constexpr float kHoldSlow = 0.04f, kHoldFast = 0.70f;                          // where Hold begins to open: (o) / 2 o'clock, review
constexpr float kFeedOnset = 0.535f;     // loop gain 1 at this place of the Feedback knob
static const float kVoiceTime[VOICES] = {1.12f, 0.91f, 1.04f, 0.86f, 0.97f, 1.18f, 0.83f, 1.08f};             // every voice falls at its own pace
static const float kVibRate[VOICES] = {3.1f, 4.4f, 3.7f, 5.2f, 4.9f, 2.6f, 5.9f, 4.1f};                       // Hz (o)
static const float kSide[VOICES] = {-0.35f, 0.35f, 0.75f, -0.75f, -0.9f, 0.9f, 0.6f, -0.6f};
constexpr float kVibCents = 13.0f;
constexpr float kInside = 1.6f;          // the input's level inside the machine: beside a chord of voices, where the distortion was voiced

class Engine {
  public:
    float press[VOICES] = {0};           // contact pressure 0..1, set from outside
    float level[VOICES] = {0};           // what each voice gives, 0..1 (read by the lights)
    float flow[PAIRS] = {0};             // how hard each pair is being bent, 0..1
    float lampLfo = 0, lampOut = 0, lampIn = 0;
    float heard = 0;                     // seconds since something came in, counted down from 2: Hold > With Sound
    float noteNow[VOICES] = {0};
    bool asleep = true;

    Engine() { for (auto& l : line) l.assign(kLine, 0.0f); }
    void clear(float rate, bool open = true) {      // cheap: the long lines are not wiped, `written` makes what is older read as silence
        sr = rate;
        over = sr > 80000 ? 2 : 4;
        written = 0; at = 0;
        for (int i = 0; i < VOICES; i++) {
            press[i] = level[i] = env[i] = lev[i] = held[i] = 0;
            u[i] = 0; dip[i] = 0; root[i] = 1; noteNow[i] = -1000;
            ph[i] = 0.123f + 0.097f * float(i);
        }
        for (int i = 0; i < PAIRS; i++) hp[i] = lp[i] = pair[i] = up[i] = down[i] = k[i] = flow[i] = 0;
        half1.clear(); half2.clear();
        dist[0] = dist[1] = Sat(); dist[0](0.12f); dist[1](0.12f);
        std::memset(z, 0, sizeof z);
        sqA = sqB = lfo = lfoTri = lfoSq = total = 0;
        out1[0] = out1[1] = 0; act = 0; quiet = 1 << 28; asleep = true; fresh = true; lampLfo = lampOut = 0; ringNow = 0; ext = 0; hop = false; gate = 1;
        std::memset(ear, 0, sizeof ear); std::memset(s1, 0, sizeof s1); std::memset(s2, 0, sizeof s2); std::memset(s3, 0, sizeof s3); std::memset(s4, 0, sizeof s4); std::memset(bandPow, 0, sizeof bandPow); std::memset(bandSum, 0, sizeof bandSum);
        std::memset(cond, 0, sizeof cond); std::memset(tone, 0, sizeof tone);
        inPow = inSum = wetSum = drySum = wetPow = 0; dryPow = 0.0158f; met = false; gov = govTo = 1; duckNow = duckTo = 1; heard = 0; lampIn = 0; tickPeak = 0; pos = 0;
        opening = open ? 1.0f : 0.0f; closing = false;
    }
    void close() { closing = true; }                                    // a new project: the machine fades out in 10 ms, is wiped and opens again; the clean input goes on
    void retime() { hop = true; }                                       // a new program's delay times: the lines close for 10 ms, jump and open, instead of racing there
    float floorOf(int v) const { return held[v]; }                      // what Hold gives this voice now

    // Any number of samples; in and out may be the same buffers. Slow things are worked out every TICK samples, counted across calls, so
    // every block size sounds the same.
    void render(const Settings& s, const float* inL, const float* inR, float* outL, float* outR, int frames) {
        for (int done = 0; done < frames;) {
            const int n = std::min(TICK - pos, frames - done);
            float l[TICK], r[TICK];
            for (int i = 0; i < n; i++) {
                l[i] = std::isfinite(inL[done + i]) ? clampf(inL[done + i], -4, 4) : 0.0f;
                r[i] = std::isfinite(inR[done + i]) ? clampf(inR[done + i], -4, 4) : 0.0f;
            }
            if (pos == 0) {
                if (closing && opening <= 0) clear(sr, false);
                if (asleep) fresh = true;                                // nothing sounds: every knob is simply where it is
                control(s);
            }
            if (asleep) for (int i = 0; i < n; i++) if (l[i] != 0 || r[i] != 0) { asleep = false; quiet = 0; break; }
            if (asleep) for (int i = 0; i < n; i++) outL[done + i] = outR[done + i] = 0;
            else voices(s, l, r, outL + done, outR + done, n);
            pos += n; done += n;
            if (pos >= TICK) { pos = 0; measure(s); }
        }
    }

  private:
    // ---- the ear ------------------------------------------------------------------------------------------------------------
    int pos = 0;
    float ear[VOICES], s1[VOICES], s2[VOICES], s3[VOICES], s4[VOICES], bandSum[VOICES], bandPow[VOICES], bg[VOICES] = {0}, bk = 0.1f;      // two band-passes in a row for each voice
    float cond[6][2], tone[2][2];
    float inPow = 0, inSum = 0, drySum = 0, wetSum = 0, dryPow = 0, wetPow = 0, gov = 1, govTo = 1, duckNow = 1, duckTo = 1, tickPeak = 0, opening = 1;
    bool closing = false, met = false;
    float hpA = 0, lpA = 1, emphA = 0, spaceNow = 0, fmNow = 0, voxNow = 0, gainNow = 1, machineNow = 1, blendNow = 0, outNow = 1;
    static float settle(float x, float to, float g) { x += g * (to - x); return std::fabs(to - x) < 1e-5f ? to : x; }      // arrives, so Mix 0 is the input bit for bit
    static float dbOf(float power) { return 10.0f * std::log10(power + 1e-12f); }

    // Once a tick: what was heard, turned into how far every voice opens; the ducking; the governor; the lamps; sleep.
    void measure(const Settings& s) {
        const float dt = TICK / sr, one = 1.0f / TICK;
        const float quick = 1 - std::exp(-dt / 0.008f);
        inPow += quick * (inSum * one - inPow);
        const float loud = dbOf(inPow);
        heard = loud > -56 ? 2.0f : std::max(0.0f, heard - dt);
        const float up = 1 - std::exp(-dt / std::max(0.0007f, s.rise)), down = 1 - std::exp(-dt * 2.3f / std::max(0.005f, s.fall));      // Fall: seconds to a tenth
        const float gateIn = clampf((loud + 62) / 10, 0, 1);
        for (int i = 0; i < VOICES; i++) {
            bandPow[i] += quick * (bandSum[i] * one - bandPow[i]);
            bandSum[i] = 0;
            // Level: from the threshold up, 24 dB opens a voice fully. Pitch: the share of the sound at this voice's pitch, whatever the loudness.
            const float x = s.byPitch ? gateIn * clampf((dbOf(bandPow[i]) - loud + 5 + 26 * s.sense) / 13, 0, 1) : clampf((loud + 16 + 44 * s.sense) / 24, 0, 1);
            const float goal = s.follow * x * std::sqrt(x);
            ear[i] += (goal > ear[i] ? up : down) * (goal - ear[i]);
            if (ear[i] < 3e-5f && goal <= 0) ear[i] = 0;
        }
        const float duckGoal = 1 - s.duck * clampf((loud + 46) / 30, 0, 1);
        duckTo += (1 - std::exp(-dt / (duckGoal < duckTo ? 0.006f : 0.18f))) * (duckGoal - duckTo);
        // The governor. What came in is remembered while nothing comes in, so tails and drones keep the level of the music they belong to.
        const float din = drySum * one, wet = wetSum * one;
        if (din > 1e-7f && !met) { met = true; dryPow = 1e-7f; }                    // the first sound sets it; until then a drone by itself plays at -18 dB
        if (din > 1e-7f) dryPow += (1 - std::exp(-dt / (din > dryPow ? 0.12f : din > 0.01f * dryPow ? 0.9f : 4.0f))) * (din - dryPow);      // a note dying away is not quiet music
        wetPow += (1 - std::exp(-dt / (wet > wetPow ? 0.06f : 0.5f))) * (wet - wetPow);
        const float want = wetPow > dryPow ? std::sqrt(dryPow / wetPow) : 1.0f;
        govTo += (1 - std::exp(-dt / (want < govTo ? 0.02f : 0.25f))) * (want - govTo);
        lampIn += 0.08f * (clampf((loud + 50) / 40, 0, 1) - lampIn);
        lampOut += 0.05f * (std::min(1.0f, tickPeak * 2.2f) - lampOut);
        bool on = false;
        for (float x : level) on = on || x > 0;
        quiet = on || tickPeak > 4e-6f || inSum > 1e-11f ? 0 : quiet + TICK;
        inSum = drySum = wetSum = tickPeak = 0;
        if (!asleep && !on && quiet > int((longest + 0.3f) * sr)) { asleep = true; lampOut = lampIn = 0; written = 0; act = 0; total = 0; }
    }

    static constexpr int kLine = 1 << 18;
    std::vector<float> line[2];
    int at = 0, written = 0, over = 4, quiet = 1 << 28;
    float sr = 44100, longest = 0.4f;
    bool fresh = true, hop = false;
    float gate = 1, gateStep = 0;
    int dip[VOICES] = {0};
    float env[VOICES], lev[VOICES], held[VOICES], u[VOICES], root[VOICES], ph[VOICES] = {0}, f[VOICES] = {0}, g[VOICES] = {0}, norm[VOICES] = {0}, off[VOICES] = {0};
    float walk[VOICES] = {0}, walk2[VOICES] = {0}, vph[VOICES] = {0.1f, 0.7f, 0.35f, 0.9f, 0.55f, 0.2f, 0.8f, 0.45f};
    float hp[PAIRS], lp[PAIRS], pair[PAIRS], up[PAIRS], down[PAIRS], k[PAIRS], ringNow = 0;
    float phA = 0, phB = 0.31f, sqA = 0, sqB = 0, lfo = 0, lfoTri = 0, lfoSq = 0, lfoRing = 0, ext = 0, total = 0, act = 0, bph = 0, bph2 = 0.4f;
    float pushWas = 0;
    float t[2] = {0.24f, 0.37f}, dm[2] = {0}, feed = 0, dry = 1, wet = 0, dg = 1, dn = 1, dx = 0, wid = 0, selfNow = 0, squareNow = 0, bl = 0, low = 0, airA = 1;
    float out1[2], z[12][2];
    Sat dist[2];                         // at rest they sit at the offset
    Half<6> half1;                       // 4x -> 2x
    Half<12> half2;                      // 2x -> 1x
    Rng rng;

    static float pole(float hz, float rate) { return 1.0f - std::exp(-kTwoPi * std::min(hz, 0.45f * rate) / rate); }

    // ---- once every 32 samples: envelopes, pitches, slow things --------------------------------------------------------------
    float sharpGain[VOICES] = {0};
    void control(const Settings& s) {
        const float dt = TICK / sr, fastGlide = 1 - std::exp(-dt / 0.004f);
        const float glide = s.glide < 0.002f ? fastGlide : 1 - std::exp(-dt * 3.0f / s.glide);
        // Breath: two slow waves that lift and sink Hold
        bph += s.bspeed * dt; bph -= std::floor(bph); bph2 += s.bspeed * 0.618f * dt; bph2 -= std::floor(bph2);
        const float breath = s.breath * (0.32f * fastSin(bph) + 0.18f * fastSin(bph2));
        const float slowly = 1 + 60 * s.slow * s.slow;
        const float loose = 0.5f + 24.0f * s.drift * s.drift + 4.0f * s.drift;                    // cents of wander; never quite none
        const float hs = 1 - std::exp(-dt / (s.awake ? 0.02f : 0.7f));         // when the sound has gone, Hold leaves slowly
        bool any = false;
        float most = 0;
        for (int i = 0; i < VOICES; i++) {
            const int p = i >> 1, grp = i >> 2;
            const bool fast = s.fast[p];
            // the contact: pressure sets how far it opens and how quickly; Fast makes it less sensitive
            const float x = fast ? curve((press[i] - 0.10f) / 0.90f, 1.4f) : press[i];
            const float goal = x > 0 ? std::min(1.0f, 0.24f + 0.92f * x) : 0.0f;
            if (dip[i] > 0) { dip[i]--; env[i] *= 0.5f; }
            else if (goal > env[i]) {
                const float tau = 0.010f * std::exp2(6.0f * (1 - x)) * (fast ? 1.8f : 1.0f) * slowly;
                env[i] += (1 - std::exp(-dt / tau)) * (goal - env[i]);
            } else {
                const float T = (fast ? kReleaseFast : kReleaseSlow) * kVoiceTime[i];
                env[i] = goal + (env[i] - goal) * std::exp(-dt * 6.91f / (1.6f * T));
            }
            float e = curve(env[i], 1.6f);
            // Hold: a floor beside the envelope
            const float th = fast ? kHoldFast : kHoldSlow, h = s.hold[grp];
            float floorNow = 0;
            if (h > 0 && s.awake) floorNow = curve(clampf((clampf(h * (1 + breath) + 0.25f * breath, 0, 1) - th) / (1 - th), 0, 1), 1.5f);
            held[i] += hs * (floorNow - held[i]);
            if (held[i] < 2e-5f && floorNow == 0) held[i] = 0;
            if (e < 3e-5f && press[i] <= 0) { e = 0; env[i] = 0; }
            level[i] = std::max(std::max(e, held[i]), ear[i]);
            any = any || level[i] > 0;
            most = std::max(most, level[i]);

            // pitch
            const float want = s.note[i];
            if (noteNow[i] < -500) noteNow[i] = want;
            noteNow[i] += glide * (want - noteNow[i]);
            walk[i] += dt * (rng.bi() * 26.0f - 0.35f * walk[i]);                       // a slow and a quicker wander, about 1 in size
            walk2[i] += dt * (rng.bi() * 70.0f - 2.5f * walk2[i]);
            float cents = loose * (0.7f * walk[i] + 0.3f * walk2[i]);
            vph[i] += kVibRate[i] * dt; vph[i] -= std::floor(vph[i]);
            if (s.vib) cents += kVibCents * fastSin(vph[i]);
            const float hz = 440.0f * std::exp2((noteNow[i] + s.pitch[grp] + s.bend - 69.0f + cents * 0.01f) * (1 / 12.0f)) * (1 + 0.006f * (level[i] - 1));
            fTo[i] = clampf(hz, 1.0f, 12000.0f);
            bg[i] = std::tan(kPi * std::min(fTo[i], 0.40f * sr) / sr);
            sharpGain[i] += (fresh ? 1.0f : 0.12f) * (s.sharp[p] - sharpGain[i]);
            const float gg = 0.16f * std::exp2(8.2f * sharpGain[i]);                     // 0.16 (a triangle) to 47 (a square)
            gTo[i] = gg;
            nTo[i] = std::sqrt(1 + gg * gg) / gg * (1.0f - 0.36f * sharpGain[i]);        // a square of the same height is far louder
            offTo[i] = 0.24f * (1 - level[i]);
            if (fresh) { f[i] = fTo[i]; g[i] = gTo[i]; norm[i] = nTo[i]; off[i] = offTo[i]; }
        }
        const float sw = fresh ? 1.0f : 1 - std::exp(-dt / 0.006f);
        for (int p = 0; p < PAIRS; p++) {
            up[p] += sw * ((s.src[p] == 2 ? 1.0f : 0.0f) - up[p]);
            down[p] += sw * ((s.src[p] == 0 ? 1.0f : 0.0f) - down[p]);
            k[p] += sw * (kFmHz * curve(s.mod[p], kFmBend) - k[p]);
        }
        ringNow += sw * ((s.ring ? 1.0f : 0.0f) - ringNow);
        selfNow += sw * ((s.self ? 1.0f : 0.0f) - selfNow);
        squareNow += sw * ((s.square ? 1.0f : 0.0f) - squareNow);
        for (int p = 0; p < PAIRS; p++) {                                               // for the lights only
            static const int a[4] = {1, 0, 3, 2}, b[4] = {3, 0, 1, 2};
            const int q = s.ring ? b[p] : a[p];
            const float give = s.src[p] == 2 ? std::max(level[2 * q], level[2 * q + 1]) : s.src[p] == 0 ? (s.total ? lampOut : 0.3f + 0.7f * lampLfo) : 0.0f;
            const float take = std::max(level[2 * p], level[2 * p + 1]);
            flow[p] = take > 0.001f ? std::sqrt(clampf(s.mod[p] * give, 0, 1)) : 0.0f;
        }
        if (any && asleep) { asleep = false; quiet = 0; }
        act += (1 - std::exp(-dt / (most > act ? 0.02f : 0.4f))) * (most - act);
        if (act < 1e-5f) act = 0;
        // slow gains
        if (fresh) { t[0] = s.time[0]; t[1] = s.time[1]; }
        const float sm = fresh ? 1.0f : 1 - std::exp(-dt / 0.012f);
        blTo = 0.05f * curve(s.bleed, 2.0f) * std::min(1.0f, 2 * act);
        dryTo = std::sqrt(1 - s.mix); wetTo = std::sqrt(s.mix) * singTrim(s.feed / kFeedOnset);
        dgTo += sm * (1.2f * std::exp2(5.6f * s.drive) - dgTo);
        dnTo = std::sqrt(1 + sqr(0.42f * dgTo)) / dgTo;                     // takes back most of the gain: a full chord stays level, one quiet voice does not (docs/ACCURACY.md)
        lowA = pole(170, sr); airTo = pole(15000 * std::exp2(-1.7f * s.warm), sr); lowTo = 0.12f + 0.75f * s.warm;
        feedTo = s.feed / kFeedOnset;
        for (int i = 0; i < 2; i++) dmTo[i] = curve(s.dmod[i], 1.8f);
        longest = 1.7f * std::max(s.time[0], s.time[1]);
        gateStep = 1 / (0.010f * sr);
        lineA = 1 - std::exp(-1 / (0.09f * sr));
        for (int i = 0; i < 2; i++) band[i] = pole(clampf(12500 * std::exp2(-0.55f * std::log2(std::max(t[i], 0.03f) / 0.03f)), 1500, 12500), sr);
        lineHiss = 0.0035f * std::min(1.0f, 3 * act);
        dc = pole(12, sr); loopHp = pole(45, sr); distLp = pole(7500, sr); edgeOr = pole(28, sr); edgeAnd = pole(260, sr);
        hpA = pole(s.lowCut, sr); lpA = s.highCut > 19500 ? 1.0f : pole(s.highCut, sr); emphA = pole(1600, sr);
        bk = 1 / (4.0f * std::exp2(4.0f * s.focus));                     // 1 / Q, Q 4 to 64
        fmTo = kFmHz * curve(s.inBend, kFmBend);
        voxTo = 1.5f * s.voices * s.voices;
        if (fresh) { spaceNow = s.space; fmNow = fmTo; voxNow = voxTo; gainNow = s.gain; machineNow = s.machine; blendNow = s.blend; outNow = s.volume; }
        if (fresh) { dry = dryTo; wet = wetTo; dgTo = 1.2f * std::exp2(5.6f * s.drive); dnTo = std::sqrt(1 + sqr(0.42f * dgTo)) / dgTo; dg = dgTo; dn = dnTo; dx = s.xmix; wid = s.width;
                     feed = feedTo; dm[0] = dmTo[0]; dm[1] = dmTo[1]; low = lowTo; airA = airTo; bl = blTo; }
        lampLfo = lfo;
        fresh = false;
    }
    // Past the onset the lines settle louder and louder (measured: 8 dB from Feedback 60 to 100). The wet level gives most of that back.
    static float singTrim(float loop) {
        const float over1 = loop - 1.12f;
        return over1 <= 0 ? 1.0f : std::pow(1.0f + 7.2f * (1.0f - std::exp(-1.65f * over1)), -0.43f);
    }
    static float sqr(float x) { return x * x; }
    float fTo[VOICES] = {0}, gTo[VOICES] = {0}, nTo[VOICES] = {0}, offTo[VOICES] = {0};
    float fmTo = 0, voxTo = 1, blTo = 0, dryTo = 1, wetTo = 0, dgTo = 1, dnTo = 1, lowA = 0, airTo = 1, lowTo = 0, feedTo = 0, dmTo[2] = {0}, lineA = 0, band[2] = {1, 1}, lineHiss = 0, dc = 0, loopHp = 0, distLp = 1, edgeOr = 1, edgeAnd = 1;

    // The hyper LFO: two squares; Or adds them with soft edges, And multiplies them. The triangle is for the delay only.
    ORF_INLINE void hyperLfo(const Settings& s) {
        const float dt = 1 / sr;
        phB += s.fb * dt; if (phB >= 1) phB -= 1;
        const float b = phB < 0.5f ? 1.0f : 0.0f;
        sqB += edgeAnd * (b - sqB);
        phA += s.fa * dt * (s.link ? 0.35f + 1.3f * sqB : 1.0f); if (phA >= 1) phA -= 1;       // Link: B bends A softly (the panel's arrows)
        const float a = phA < 0.5f ? 1.0f : 0.0f;
        sqA += edgeAnd * (a - sqA);
        lfoRing += edgeAnd * (a * b - lfoRing);
        lfoSq += edgeOr * (0.5f * (a + b) - lfoSq);
        lfo = s.both ? lfoRing : lfoSq;
        lfoTri = 1 - 2 * (std::fabs(phA - 0.5f) + std::fabs(phB - 0.5f));
    }

    void voices(const Settings& s, const float* inL, const float* inR, float* L, float* R, int frames) {
        const int n = over;
        const float os = sr * float(n), inv = 1 / os, step = 1.0f / float(TICK - pos);
        V vph, vu, vr, vf, vg, vn, vo, vl, df, dG, dnn, dof, dl;
        load(vph, ph); load(vu, u); load(vr, root); load(vf, f); load(vg, g); load(vn, norm); load(vo, off); load(vl, lev);
        { V a; load(a, fTo); df = (a - vf) * step; load(a, gTo); dG = (a - vg) * step; load(a, nTo); dnn = (a - vn) * step; load(a, offTo); dof = (a - vo) * step; load(a, level); dl = (a - vl) * step; }
        Q qh, ql, qp, qup, qdn, qk;
        load(qh, hp); load(ql, lp); load(qp, pair); load(qup, up); load(qdn, down); load(qk, k);
        const float ah = 1 - std::exp(-kTwoPi * kFmLow * inv), al = 1 - std::exp(-kTwoPi * kFmHigh * inv);
        const float w = s.width * 0.8f;
        V pl, pr;
        for (int i = 0; i < VOICES; i++) { pl[i] = 0.23f * (1 - w * kSide[i]); pr[i] = 0.23f * (1 + w * kSide[i]); }
        const V zero = {0}, one = zero + 1.0f, least = zero + 0.02f * inv, mostV = zero + 0.36f;
        const float dbl = (blTo - bl) * step, bleedHz = 14.0f * s.bleed;
        const float hiss = 0.35f;
        V e1, e2, e3, e4, eg, es = {0};                                          // the ear: two band-passes at every voice's pitch (state variable, trapezoid)
        load(e1, s1); load(e2, s2); load(e3, s3); load(e4, s4); load(eg, bg);
        const V ea = 1.0f / (1.0f + eg * (eg + bk)), eb = eg * ea;
        const bool listening = s.byPitch && s.follow > 0;
        for (int j = 0; j < frames; j++) {
            // what comes in, trimmed and filtered: this is what the machine hears
            gainNow = settle(gainNow, s.gain, 0.004f);
            float hear[2];
            const float raw[2] = {inL[j], inR[j]};
            for (int c = 0; c < 2; c++) {
                const float x = raw[c] * gainNow;
                cond[0][c] += hpA * (x - cond[0][c]);
                const float h1 = x - cond[0][c];
                cond[1][c] += hpA * (h1 - cond[1][c]);
                cond[2][c] += lpA * (h1 - cond[1][c] - cond[2][c]);
                cond[3][c] += lpA * (cond[2][c] - cond[3][c]);
                hear[c] = cond[3][c];
            }
            const float mono = 0.5f * (hear[0] + hear[1]);
            inSum += 0.5f * (hear[0] * hear[0] + hear[1] * hear[1]);
            if (listening) {
                const V v3 = mono - e2, v1 = ea * e1 + eb * v3, v2 = e2 + eg * v1;
                e1 = 2.0f * v1 - e1; e2 = 2.0f * v2 - e2;
                const V band1 = bk * v1;
                const V w3 = band1 - e4, w1 = ea * e3 + eb * w3, w2 = e4 + eg * w1;
                e3 = 2.0f * w1 - e3; e4 = 2.0f * w2 - e4;
                const V band2 = bk * w1;
                es += band2 * band2;
            }
            fmNow += 0.004f * (fmTo - fmNow);
            const float push = fmNow * inv * clampf(mono * kInside, -1.5f, 1.5f), pushStep = (push - pushWas) / float(n);
            hyperLfo(s);
            ext = s.total ? total : lfo * kLfoCv;
            vf += df; vg += dG; vn += dnn; vo += dof; vl += dl; bl += dbl;
            const V vfi = vf * inv;
            const Q qki = qk * inv;
            for (int o = 0; o < n; o++) {
                // the four sources
                const Q loops = __builtin_shufflevector(qp, qp, 1, 0, 3, 2), circle = __builtin_shufflevector(qp, qp, 3, 0, 1, 2);
                const Q x = loops + ringNow * (circle - loops);
                qh += ah * (x - qh);
                ql += al * (x - qh - ql);
                const float all = qp[0] + qp[1] + qp[2] + qp[3];
                pushWas += pushStep;
                const Q bend = qki * (qup * ql + qdn * ext) + bleedHz * inv * all + pushWas;
                V inc = vfi + __builtin_shufflevector(bend, bend, 0, 0, 1, 1, 2, 2, 3, 3);
                inc = inc > least ? inc : least;
                inc = inc < mostV ? inc : mostV;
                vph += inc;
                vph = vph >= one ? vph - one : vph;
                // triangle -> saturator (averaged between samples)
                const V c = vph - 0.5f, tri = 1.0f - 4.0f * (c > zero ? c : -c);
                const V x1 = vg * (tri + vo), q = 1.0f + x1 * x1;
                V r;                                                     // 1 / sqrt(q): a first guess from the bits, then two steps of Newton (5e-6)
                VI bits;
                std::memcpy(&bits, &q, sizeof bits);
                bits = 0x5f3759df - (bits >> 1);
                std::memcpy(&r, &bits, sizeof r);
                r = r * (1.5f - 0.5f * q * r * r); r = r * (1.5f - 0.5f * q * r * r);
                const V rt = q * r;
                const V y = vn * (x1 + vu) / (rt + vr);
                vu = x1; vr = rt;
                const V v = y * vl;
                qp = __builtin_shufflevector(v, v, 0, 2, 4, 6) + __builtin_shufflevector(v, v, 1, 3, 5, 7);
                const V a = (v + bl * y) * pl, b = (v + bl * y) * pr;
                const Q a4 = __builtin_shufflevector(a, a, 0, 1, 2, 3) + __builtin_shufflevector(a, a, 4, 5, 6, 7), b4 = __builtin_shufflevector(b, b, 0, 1, 2, 3) + __builtin_shufflevector(b, b, 4, 5, 6, 7);
                const float l = a4[0] + a4[1] + a4[2] + a4[3], rr = b4[0] + b4[1] + b4[2] + b4[3];
                if (n == 4) {
                    half1.push(l, rr);
                    if (o & 1) { float m0, m1; half1.read(m0, m1); half2.push(m0, m1); }
                } else half2.push(l, rr);
            }
            float a, b;
            half2.read(a, b);
            const float h = hiss * bl * rng.bi();
            pushWas = push;
            post(s, a + h, b + h, hear, raw, L[j], R[j]);
        }
        store(ph, vph); store(u, vu); store(root, vr); store(f, vf); store(g, vg); store(norm, vn); store(off, vo); store(lev, vl);
        store(hp, qh); store(lp, ql); store(pair, qp);
        store(s1, e1); store(s2, e2); store(s3, e3); store(s4, e4);
        for (int i = 0; i < VOICES; i++) { bandSum[i] += es[i]; if (!(std::fabs(s1[i]) < 1000 && std::fabs(s2[i]) < 1000 && std::fabs(s3[i]) < 1000 && std::fabs(s4[i]) < 1000)) s1[i] = s2[i] = s3[i] = s4[i] = 0; }
        for (int i = 0; i < PAIRS; i++) if (!(std::fabs(hp[i]) < 10 && std::fabs(lp[i]) < 10)) hp[i] = lp[i] = 0;
    }

    // ---- one sample of delay, distortion and output -------------------------------------------------------------------------------
    ORF_INLINE float tap(int l, float d) const {
        d = clampf(d, 2.0f, float(kLine - 4));
        const int i = int(d);
        if (i + 2 > written) return 0;
        const float fr = d - float(i), a = line[l][size_t((at - i) & (kLine - 1))], b = line[l][size_t((at - i - 1) & (kLine - 1))];
        return a + fr * (b - a);
    }
    ORF_INLINE void post(const Settings& s, float voxL, float voxR, const float* hear, const float* raw, float& outL, float& outR) {
        constexpr float g1 = 0.004f;                                    // the gains glide, about 5 ms
        dry += g1 * (dryTo - dry); wet += g1 * (wetTo - wet); feed += g1 * (feedTo - feed); wid += g1 * (s.width - wid);
        spaceNow += g1 * (s.space - spaceNow); voxNow += g1 * (voxTo - voxNow); duckNow += 0.02f * (duckTo - duckNow);
        const float vg = voxNow * duckNow, sg = spaceNow * kInside;
        const float in[2] = {vg * voxL + sg * hear[0], vg * voxR + sg * hear[1]};
        const float lfoNow = lfoTri + squareNow * (2 * lfoRing - 1 - lfoTri);
        float o[2];
        if (hop) { gate -= gateStep; if (gate <= 0) { gate = 0; hop = false; t[0] = s.time[0]; t[1] = s.time[1]; } }
        else if (gate < 1) gate = std::min(1.0f, gate + gateStep);
        for (int i = 0; i < 2; i++) {
            if (!hop) t[i] += lineA * (s.time[i] - t[i]);                         // turning Time bends what is in the line
            dm[i] += g1 * (dmTo[i] - dm[i]);
            const float m = lfoNow * 0.45f + selfNow * (out1[i] * 0.30f - lfoNow * 0.45f);
            float x = gate * tap(i, t[i] * sr * (1 + dm[i] * m));
            x += lineHiss * t[i] * std::sqrt(t[i]) * rng.bi();          // the longer the line, the slower its clock and the more it hisses
            z[0][i] += band[i] * (x - z[0][i]);
            z[1][i] += band[i] * (z[0][i] - z[1][i]);
            z[2][i] += loopHp * (z[1][i] - z[2][i]);
            o[i] = z[1][i] - z[2][i];
        }
        at = (at + 1) & (kLine - 1);
        if (written < kLine) written++;
        line[0][size_t(at)] = limit(0.8f * (in[0] + feed * o[1])) * 1.25f;            // each line is fed by the other
        line[1][size_t(at)] = limit(0.8f * (in[1] + feed * o[0])) * 1.25f;
        out1[0] = clampf(o[0] * 2, -1, 1); out1[1] = clampf(o[1] * 2, -1, 1);
        const float sideW = 0.5f + 0.5f * wid;
        const float x[2] = {dry * in[0] + wet * duckNow * (sideW * o[0] + (1 - sideW) * o[1]) * 1.25f, dry * in[1] + wet * duckNow * (sideW * o[1] + (1 - sideW) * o[0]) * 1.25f};
        dg += g1 * (dgTo - dg); dn += g1 * (dnTo - dn); dx += g1 * (s.xmix - dx); low += g1 * (lowTo - low); airA += g1 * (airTo - airA);
        float y[2];
        for (int i = 0; i < 2; i++) {
            // distortion: more bass goes in, less treble comes out; a little lopsided
            z[3][i] += lowA * (x[i] - z[3][i]);
            const float hot = (dist[i](dg * (x[i] + 0.35f * z[3][i]) + 0.12f) - 0.119145f) * dn;
            z[4][i] += distLp * (hot - z[4][i]);
            const float mixd = x[i] + dx * (z[4][i] - x[i]);
            z[5][i] += lowA * (mixd - z[5][i]);
            const float v = mixd + low * z[5][i];
            z[6][i] += airA * (v - z[6][i]);
            z[7][i] += dc * (z[6][i] - z[7][i]);
            y[i] = z[6][i] - z[7][i];
        }
        total = limit(1.4f * (y[0] + y[1]));                              // Total FB hears the output before Volume
        // the way out: governor, Machine, the 10 ms door of a project load, then Mix with the clean input
        gov += 0.002f * (govTo - gov);
        if (closing) opening = std::max(0.0f, opening - gateStep); else if (opening < 1) opening = std::min(1.0f, opening + gateStep);
        machineNow = settle(machineNow, s.machine, g1); blendNow = settle(blendNow, s.blend, g1); outNow = settle(outNow, s.volume, g1);
        float out[2];
        for (int i = 0; i < 2; i++) {
            const float w = y[i] * (1 / kInside);
            tone[0][i] += emphA * (w - tone[0][i]);                      // both powers are taken with the highs lifted, as the ear does
            tone[1][i] += emphA * (raw[i] - tone[1][i]);
            const float we = w + 0.6f * (w - tone[0][i]), de = raw[i] + 0.6f * (raw[i] - tone[1][i]);
            wetSum += 0.5f * we * we; drySum += 0.5f * de * de;
            const float m = limit3(w * gov * machineNow) * opening;
            tickPeak = std::max(tickPeak, std::fabs(m));
            out[i] = ceiling(outNow * ((1 - blendNow) * raw[i] + blendNow * m));
        }
        outL = out[0]; outR = out[1];
    }
    // straight up to 0.6, then a soft shoulder that levels off at 0.94
    static float limit3(float x) {
        const float a = std::fabs(x);
        if (a <= 0.6f) return x;
        const float e = (a - 0.6f) * (1 / 0.34f);
        return std::copysign(0.6f + 0.34f * e / std::sqrt(1 + e * e), x);
    }
    // nothing under 0.95 is touched, nothing gets past 1
    static float ceiling(float x) {
        const float a = std::fabs(x);
        if (a <= 0.95f) return x;
        const float e = (a - 0.95f) * 20.0f;
        return std::copysign(0.95f + 0.05f * e / std::sqrt(1 + e * e), x);
    }
};
}  // namespace orf
