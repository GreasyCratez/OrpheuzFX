// GreasyCratez Orpheuz FX: the Orpheuz drone machine as an effect. Sound goes in, and the eight voices answer it.
//
// Signal flow (src/or_engine.h has the sound, src/or_music.h the notes):
//   input -> Input, Low Cut, High Cut -> (a) the ear: Follow opens each voice by loudness or by how much of its own pitch is heard;
//                                        (b) Bend: the audio itself is FM on all voices;  (c) To Space: into the delay and distortion.
//   voices (ear, Hold or a finger on a plate) with cross FM -> two cross-coupled delay lines -> distortion -> governor -> Machine -> Mix
//   with the clean input -> Volume. No latency: Mix 0 and Volume 0 dB is the input, bit for bit (up to -0.4 dB of full scale).
//
// Parameters (the list, order and ids live in tools/panel.py, which writes src/or_params.h; never reorder them):
//   0 Volume (the MPC nudges parameter 0 on every load, so it is the harmless one); the panel's controls; the way in and out;
//   then sixteen touch parameters (an XY pad on every plate) and the display parameters (glow, flow, three lamps).
//   Display parameters are reported at most four a block and 120 a second, never in the two seconds after a load.
// A program pick keeps the sound and the fingers and lets every gain glide; a project load, a new sample rate and a resume start clean.
#include "or_params.h"
#include "or_engine.h"
#include "or_music.h"
#include "or_bank.h"
#include "gc_preset_report.h"
#include <array>
#include <atomic>
#include <cstdio>

using namespace orf;
using Patch = std::array<float, Count>;

class OrpheuzFx : public mpc::Plugin {
  private:
    static constexpr int kShow = Count - kLive;
    Engine engine;
    Settings set_;
    Patch p{}, seen{};                                 // plain values, and the 0..1 values they were worked out from
    // The SDK calls reset() after a program pick, after a project load and on resume, and does not say which. A pick writes every
    // parameter in order and no saved data; a load brings our one byte of saved data (loadExtraState); a resume brings neither.
    std::atomic<bool> clear{true}, hard{true}, project{false}, swept{false}, late[VOICES] = {};
    std::atomic<int> sweep{0};
    float sr = 44100;
    // fingers on the plates
    bool latched[VOICES] = {false};
    float base[VOICES] = {0}, finger[VOICES] = {0}, touchX[VOICES] = {0}, touchY[VOICES] = {0};
    bool stale[VOICES] = {false}, fingerOn[VOICES] = {false}, wasLatch = false, rolling = false;
    // the tuning sets write the eight tunings
    float lastSet = -1, lastRoot = -1, tunesSeen[VOICES] = {0};
    int setWait = 0, tell = -1;
    bool tunesMoved = false;
    int shown[kShow], liveClock = 0, liveQuiet = 0, liveNext = 0;

    static mpc::PluginInfo infoForHost() {
        mpc::PluginInfo i;
        i.name = "Orpheuz FX";
        i.vendor = "GreasyCratez";
        i.isInstrument = false;
        i.uniqueId = MPC_FOURCC('O', 'r', 'F', 'x');
        i.version = 1000;                               // 0.1.0 = X*10000 + Y*1000 + Z*10
        i.numInputs = 2;
        i.numOutputs = 2;
        i.tailSamples = 44100 * 40;
        return i;
    }
    static int pick(float x, int n) { return std::min(n - 1, std::max(0, int(x + 0.5f))); }
    float pc(int i) const { return p[size_t(i)] * 0.01f; }
    bool on(int i) const { return p[size_t(i)] >= 0.5f; }

    // Our own writes go straight to the value, so parameterChanged() hears only the host.
    void put(int j, float plain) { values_[size_t(j)]->store(param(j).toNormalised(clampf(plain, param(j).min, param(j).max)), std::memory_order_relaxed); }
    void read() {                                      // only what moved is worked out again: some of the curves cost a pow()
        for (int j = 0; j < Count; j++) {
            const float n = getNormalised(j);
            if (n == seen[size_t(j)]) continue;
            seen[size_t(j)] = n;
            const float x = param(j).toPlain(std::isfinite(n) ? n : 0.0f);
            p[size_t(j)] = std::isfinite(x) ? x : param(j).def;
        }
    }
    static float decibels(float x) { return std::fabs(x) < 0.005f ? 1.0f : std::pow(10.0f, x * 0.05f); }
    void derive() {
        Settings& s = set_;
        const int snap = pick(p[ksnap], 3), scale = pick(p[kscale], kScales), root = pick(p[kroot], 12);
        static const float side[VOICES] = {-0.5f, 0.42f, 0.36f, -0.55f, -0.3f, 0.6f, 0.5f, -0.45f};
        for (int i = 0; i < VOICES; i++)
            s.note[i] = snapped(snap, scale, root, p[size_t(kt1 + i)]) + (side[i] * p[kspread] + p[kfine]) * 0.01f;
        s.pitch[0] = p[kpitcha]; s.pitch[1] = p[kpitchb]; s.hold[0] = pc(kholda); s.hold[1] = pc(kholdb);
        for (int i = 0; i < PAIRS; i++) {
            s.sharp[i] = pc(ksharp12 + i); s.mod[i] = pc(kmod12 + i);
            s.src[i] = pick(p[size_t(ksrc12 + i)], 3); s.fast[i] = on(kfast12 + i);
        }
        s.total = on(ktotal); s.vib = on(kvib); s.ring = on(kring);
        s.fa = p[kfreqa]; s.fb = p[kfreqb]; s.both = on(klogic); s.link = on(klink);
        const float most = 262000.0f / (1.75f * sr);
        s.time[0] = std::min(most, p[ktime1] * 0.001f); s.time[1] = std::min(most, p[ktime2] * 0.001f); s.feed = pc(kfb); s.mix = pc(kdmix);
        s.dmod[0] = pc(kdmod1); s.dmod[1] = pc(kdmod2); s.self = on(kself); s.square = on(kwave);
        s.drive = pc(kdrive); s.xmix = pc(kxmix);
        s.glide = p[kglide] * 0.001f; s.drift = pc(kdrift); s.bleed = pc(kbleed); s.slow = pc(kslow); s.warm = pc(kwarm); s.width = pc(kwidth);
        s.breath = pc(kbreath); s.bspeed = p[kbspeed];
        const int wakes = pick(p[kwakes], 3);
        s.awake = wakes == 0 || (wakes == 1 && engine.heard > 0) || (wakes == 2 && rolling);
        s.gain = decibels(p[kinput]); s.lowCut = p[klocut]; s.highCut = p[khicut]; s.space = pc(kspace);
        s.follow = pc(kfollow); s.sense = pc(ksense); s.rise = p[krise] * 0.001f; s.fall = p[kfall] * 0.001f; s.focus = pc(kfocus);
        s.byPitch = on(klisten); s.inBend = pc(kinbend); s.voices = pc(kvoices);
        s.duck = pc(kduck); s.machine = decibels(p[kmachine]); s.blend = pc(kmix);
        s.volume = p[kvolume] <= -59.9f ? 0.0f : decibels(p[kvolume]);
    }

    // ---- the plates -----------------------------------------------------------------------------------------------------
    // A finger on a plate. The pad writes X and Y while it moves and 0, 0 when it lifts (ResetOnGestureEnd). Between the two contacts it
    // closes the circuit best; towards an edge it touches one of them lightly.
    void fingers() {
        const bool latch = on(klatch);
        for (int i = 0; i < VOICES; i++) {
            const float y = p[size_t(ky1 + 2 * i)], x = p[size_t(kx1 + 2 * i)];
            const bool now = y > 0.002f || x > 0.002f;
            if (!now) stale[i] = false;
            if (stale[i]) continue;
            const float force = clampf(1.0f - 0.85f * std::max(0.0f, std::fabs(y - 0.47f) - 0.13f) / 0.36f, 0.12f, 1.0f);
            if (now && !fingerOn[i] && latch) { latched[i] = !latched[i]; base[i] = force; }          // a second touch lets a latched plate go
            fingerOn[i] = now; touchX[i] = x; touchY[i] = y;
            finger[i] = now && !latch ? force : 0.0f;
            engine.press[i] = std::max(finger[i], latched[i] ? base[i] : 0.0f);
        }
    }

    // ---- Tuning Set and Root write the eight tunings when they are turned. A program or a project that brings its own set and
    // tunings is told apart by the tunings moving in the same moment; then nothing is written.
    void tunings() {
        const float* now = &p[size_t(kt1)];
        const bool moved = std::memcmp(now, tunesSeen, sizeof tunesSeen) != 0;
        std::memcpy(tunesSeen, now, sizeof tunesSeen);
        if (lastSet < 0) { lastSet = p[kset]; lastRoot = p[kroot]; setWait = 0; }
        if (p[kset] != lastSet || p[kroot] != lastRoot) { tunesMoved = moved; lastSet = p[kset]; lastRoot = p[kroot]; setWait = 4; tell = -1; }
        else if (setWait > 0) {
            tunesMoved = tunesMoved || moved;
            if (--setWait == 0 && !tunesMoved && pick(lastSet, 9) > 0) {
                float t[VOICES];
                tuningSet(pick(lastSet, 9), pick(lastRoot, 12), pick(p[kscale], kScales), t);
                for (int i = 0; i < VOICES; i++) {
                    while (t[i] < param(kt1 + i).min) t[i] += 12;
                    put(kt1 + i, t[i]);
                }
                read();
                std::memcpy(tunesSeen, &p[size_t(kt1)], sizeof tunesSeen);
                tell = 0;
            }
        }
        for (int k = 0; k < 2 && tell >= 0; k++) { notifyHostParameterChanged(kt1 + tell); if (++tell >= VOICES) tell = -1; }
    }

    // ---- the live pictures: audio thread, once a block, bounded -----------------------------------------------
    int frameOf(int j) const {
        const int frames = framesOf(j);
        const float x = j < 8 ? std::sqrt(engine.level[j]) : j < 12 ? engine.flow[j - 8] : j == 12 ? (engine.asleep ? 0.0f : engine.lampLfo) : j == 13 ? engine.lampOut : engine.lampIn;
        return std::min(frames - 1, int(x * float(frames - 1) + 0.5f + (x > 0.02f ? 0.3f : 0.0f)));
    }
    static int framesOf(int j) { return j < 8 ? kGlows : j < 12 ? kFlows : kLamps; }
    void write(int j, int frame) { put(kLive + j, float(frame) / float(framesOf(j) - 1)); }
    void show(int frames) {
        if (liveQuiet > 0) { liveQuiet -= frames; return; }
        if ((liveClock -= frames) > 0) return;
        liveClock = int(sr / 30);
        for (int n = 0, sent = 0, first = liveNext; n < kShow && sent < 4; n++) {
            const int j = (first + n) % kShow, want = frameOf(j);
            if (want == shown[j]) continue;
            shown[j] = want;
            write(j, want);
            notifyHostParameterChanged(kLive + j);
            sent++;
            liveNext = (j + 1) % kShow;
        }
    }

    // ---- a clean start, and a program pick -------------------------------------------------------------------------------
    void wipe(bool gently) {
        for (int i = 0; i < VOICES; i++) {
            latched[i] = false; finger[i] = 0; fingerOn[i] = false;
            stale[i] = p[size_t(kx1 + 2 * i)] > 0.002f || p[size_t(ky1 + 2 * i)] > 0.002f;      // a saved touch is not a touch
        }
        wasLatch = on(klatch);
        lastSet = -1; tell = -1; setWait = 0;
        std::fill(shown, shown + kShow, -1);
        liveQuiet = int(2 * sr);
        if (gently) engine.close(); else engine.clear(sr);
    }
    void picked() {
        for (int i = 0; i < VOICES; i++) {
            // the pick wrote 0 over a finger that is still there; a finger that lifted since then has written its own 0
            if (fingerOn[i] && !late[i].load(std::memory_order_relaxed)) {
                put(kx1 + 2 * i, touchX[i]); put(ky1 + 2 * i, touchY[i]);
                p[size_t(kx1 + 2 * i)] = touchX[i]; p[size_t(ky1 + 2 * i)] = touchY[i];
            }
        }
        lastSet = -1; tell = -1; setWait = 0;
        for (int j = 0; j < kShow; j++) { shown[j] = -1; write(j, frameOf(j)); }      // the preset report that follows carries them
        liveClock = 0;
        engine.retime();
    }

  public:
    OrpheuzFx() : mpc::Plugin(infoForHost()) {
        Patch start{};
        for (int j = 0; j < Count; j++) {
            auto d = descriptor(j);
            if (j >= kSound) d.automatable = false;
            addParam(d);
            start[size_t(j)] = d.def;
        }
        for (const auto& program : factoryBank) {
            Patch q = start;
            for (int j = 0; j < program.count; j++) q[size_t(program.values[j].id)] = program.values[j].value;
            addProgram(program.name, std::vector<float>(q.begin(), q.end()));
        }
        seen.fill(-1);
        std::fill(shown, shown + kShow, -1);
        engine.clear(sr);
    }
    bool formatValue(int i, float v, std::string& out) override {
        if (i >= kSound) { out.clear(); return true; }                       // plates and pictures: no text
        char b[32];
        if (i >= kt1 && i < kt1 + VOICES) { out = noteText(snapped(pick(get(ksnap), 3), pick(get(kscale), kScales), pick(get(kroot), 12), v)); return true; }
        if (i == kvolume && v <= -59.9f) { out = "Off"; return true; }
        const char* unit = kUnit[i];
        if (!std::strcmp(unit, "ms")) {
            std::snprintf(b, sizeof b, v < 9.95f ? "%.1f ms" : v < 999.5f ? "%.0f ms" : "%.2f s", double(v < 999.5f ? v : v * 0.001f));
            out = b; return true;
        }
        if (!std::strcmp(unit, "Hz")) { std::snprintf(b, sizeof b, v < 9.995f ? "%.2f Hz" : v < 99.95f ? "%.1f Hz" : v < 999.5f ? "%.0f Hz" : "%.2f kHz", double(v < 999.5f ? v : v * 0.001f)); out = b; return true; }
        if (param(i).min < 0 && std::strcmp(unit, "dB")) {
            std::snprintf(b, sizeof b, "%+.1f %s", double(v), unit);
            if (std::fabs(v) < 0.05f) std::snprintf(b, sizeof b, "0 %s", unit);
            out = b; return true;
        }
        if (*unit) { out = param(i).display(v) + " " + unit; return true; }
        return false;
    }
    void prepare(double, int) override { hard.store(true, std::memory_order_relaxed); reset(); }
    void reset() override { clear.store(true, std::memory_order_release); }
    void parameterChanged(int i, float) override {     // the host's writes: is this a program pick, all of them in order?
        const int next = sweep.load(std::memory_order_relaxed);
        if (i != next && i != 0) {
            sweep.store(0, std::memory_order_relaxed);
            if (i >= kTouch && i < kLive) late[(i - kTouch) / 2].store(true, std::memory_order_relaxed);
            return;
        }
        sweep.store(i + 1 < Count ? i + 1 : 0, std::memory_order_relaxed);
        if (i + 1 < Count) return;
        for (auto& l : late) l.store(false, std::memory_order_relaxed);
        swept.store(true, std::memory_order_release);
    }
    void saveExtraState(std::vector<uint8_t>& out) override { out.push_back(1); }
    void loadExtraState(const uint8_t*, size_t) override { project.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override {
        if (ctx.numOutputs < 1 || ctx.numInputs < 1 || !ctx.inputs) return;
        const float rate = ctx.sampleRate >= 16000 && ctx.sampleRate <= 192000 ? float(ctx.sampleRate) : 44100;
        read();
        if (sr != rate) { sr = rate; clear.store(true, std::memory_order_relaxed); hard.store(true, std::memory_order_relaxed); }
        if (clear.exchange(false, std::memory_order_acq_rel)) {
            const bool now = hard.exchange(false, std::memory_order_acq_rel), load = project.exchange(false, std::memory_order_acq_rel);
            const bool pickedOne = swept.exchange(false, std::memory_order_acq_rel);      // last, so a load's own sweep is never left over
            if (now || (!load && !pickedOne)) wipe(false); else if (load) wipe(true); else picked();
        }
        rolling = ctx.transport.playing;
        tunings();
        if (on(klatch) != wasLatch) { wasLatch = on(klatch); if (!wasLatch) for (auto& l : latched) l = false; }
        fingers();
        derive();
        const float *l = ctx.inputs[0], *r = ctx.numInputs > 1 ? ctx.inputs[1] : l;
        float spare[TICK];
        if (ctx.numOutputs > 1) engine.render(set_, l, r, ctx.outputs[0], ctx.outputs[1], ctx.numFrames);
        else for (int done = 0; done < ctx.numFrames; done += TICK) engine.render(set_, l + done, r + done, ctx.outputs[0] + done, spare, std::min(TICK, ctx.numFrames - done));
        show(ctx.numFrames);
    }
};
GC_PLUGIN_ENTRY(OrpheuzFx)
