// Orpheuz FX probe: runs the real plugin class with no host.   build/probe <part>   (tools/probe.py runs them all)
// What the voices, the hyper LFO, the delay and the distortion do by themselves was measured in Orpheuz (its tests/probe.cpp); here is
// what an effect has to prove: clean input untouched, no latency, what the ear hears, what every new control does, levels, safety.
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include "mpc_plugin.h"
#define GC_PLUGIN_ENTRY(X)
#define private public
#include "../src/OrpheuzFX.cpp"
#undef private
using Fn = std::function<float(long)>;
static int fails = 0;
static void say(bool ok, const char* f, ...) { va_list a; va_start(a, f); std::vprintf(f, a); va_end(a); std::printf("  %s\n", ok ? "ok" : "FAIL"); if (!ok) fails++; }
static OrpheuzFx* plugin; static double rate = 44100, spent = 0; static long clockNow = 0, rendered = 0; static bool playing = false;
struct Take { std::vector<float> l, r, in; };
static Take run(double seconds, const Fn& in, int size = 128, bool wide = false) {
    Take t; float L[512], R[512]; float* io[2] = {L, R};                 // in place, as the MPC does it
    for (long left = long(seconds * rate); left > 0;) {
        const int n = int(std::min<long>(left, size));
        for (int i = 0; i < n; i++) { L[i] = in(clockNow); R[i] = wide ? -L[i] : L[i]; t.in.push_back(L[i]); clockNow++; }
        mpc::ProcessContext c; c.inputs = io; c.outputs = io; c.numInputs = c.numOutputs = 2; c.numFrames = n; c.sampleRate = rate; c.transport.valid = true; c.transport.playing = playing;
        auto s = std::chrono::steady_clock::now(); plugin->process(c); spent += std::chrono::duration<double>(std::chrono::steady_clock::now() - s).count(); rendered += n;
        for (int i = 0; i < n; i++) {
            if (!(std::fabs(L[i]) <= 1.0f && std::fabs(R[i]) <= 1.0f)) { std::printf("FAIL out of bounds or not a number\n"); std::exit(1); }
            t.l.push_back(L[i]); t.r.push_back(R[i]);
        }
        left -= n;
    }
    return t;
}
static void fresh(int program) { delete plugin; plugin = new OrpheuzFx(); plugin->prepare(rate, 512); plugin->setProgram(program); plugin->reset(); playing = false; clockNow = 0; }
static void setp(int id, float v) { plugin->set(id, v); }
static void bare() { for (int i = 0; i < 4; i++) { setp(ksharp12 + i, 0); setp(kmod12 + i, 0); setp(ksrc12 + i, 1); }
    for (int id : {kdmix, kxmix, kbleed, kdrift, kwarm, kwidth, kfollow, kinbend, kholda, kholdb, kduck, kspace}) setp(id, 0);
    setp(kvoices, 80); setp(kmix, 100); setp(kmachine, 0); setp(klocut, 20); setp(khicut, 20000); }
static double hz(double note) { return 440 * std::pow(2, (note - 69) / 12); }
static double rms(const std::vector<float>& x, size_t a = 0) { double s = 0; for (size_t i = a; i < x.size(); i++) s += double(x[i]) * x[i]; return std::sqrt(s / double(std::max<size_t>(1, x.size() - a))); }
static double dB(double r) { return 20 * std::log10(r + 1e-12); }
static double tone(const std::vector<float>& x, double f) { double re = 0, im = 0; const double w = 6.283185307179586 * f / rate; const size_t N = x.size();
    for (size_t i = 0; i < N; i++) { const double h = 0.5 - 0.5 * std::cos(6.283185307179586 * double(i) / double(N)); re += h * x[i] * std::cos(w * double(i)); im += h * x[i] * std::sin(w * double(i)); } return std::sqrt(re * re + im * im) * 4 / double(N); }
static Fn sine(double f, double a) { return [=](long i) { return float(a * std::sin(6.283185307179586 * f * double(i) / rate)); }; }
static const Fn none = [](long) { return 0.0f; };
static uint32_t dice = 1; static float rnd() { dice = dice * 1664525u + 1013904223u; return float(dice >> 8) / 16777216.0f; }
static Fn noise(double a) { return [=](long) { return float(a) * (2 * rnd() - 1); }; }
// Music: plucked saw chords in C minor over a bass, a kick and a noise hat. The same every time.
static float music(long i) {
    static const int chord[4][4] = {{36, 60, 63, 67}, {32, 60, 63, 68}, {39, 58, 63, 67}, {34, 58, 62, 65}};
    const double t = double(i) / rate; const int beat = int(t * 2); const double in = t * 2 - beat; double x = 0;
    for (int k = 0; k < 4; k++) { const double p = std::fmod(t * hz(chord[(beat / 4) % 4][k]), 1.0), e = std::exp(-in * (k ? 2.2 : 1.2)); double s = 0; for (int h = 1; h <= 9; h++) s += std::sin(6.283185307179586 * p * h) / h * std::exp(-in * 0.5 * h); x += 0.16 * e * s; }
    const double q = in * 0.5; x += 0.4 * std::exp(-q * 14) * std::sin(6.283185307179586 * (50 * q + 6 * (1 - std::exp(-q * 30))));
    const double h = std::fmod(t * 4, 1.0) * 0.25; const uint32_t n = uint32_t(i) * 2654435761u; x += 0.10 * std::exp(-h * 70) * (double(n >> 8) / 8388608.0 - 1);
    return float(x * 0.6);
}
static double loud(const std::vector<float>& x) {                         // K-weighted power (BS.1770 filters, 48 kHz numbers), dB
    static const double b[2][3] = {{1.53512485958697, -2.69169618940638, 1.19839281085285}, {1, -2, 1}}, a[2][2] = {{-1.69065929318241, 0.73248077421585}, {-1.99004745483398, 0.99007225036621}};
    double z[2][2] = {}, s = 0; for (float v : x) { double y = v; for (int k = 0; k < 2; k++) { const double o = b[k][0] * y + z[k][0]; z[k][0] = b[k][1] * y - a[k][0] * o + z[k][1]; z[k][1] = b[k][2] * y - a[k][1] * o; y = o; } s += y * y; }
    return 10 * std::log10(s / double(x.size()) + 1e-20);
}

static void clean() {
    int bad = 0; for (int k = 0; k < plugin->numPrograms(); k++) { fresh(k); setp(kmix, 0); run(0.2, music); auto t = run(0.5, music, 37); for (size_t i = 0; i < t.l.size(); i++) bad += t.l[i] != t.in[i] || t.r[i] != t.in[i]; }
    say(!bad, "clean: at Mix 0 the output is the input bit for bit in all %d programs (%d samples differ)", plugin->numPrograms(), bad);
    fresh(0); bare(); setp(kvoices, 0); setp(kspace, 100); run(0.3, none); auto t = run(0.05, [](long i) { return i == 13230 ? 0.5f : 0.0f; }); size_t at = 0; for (size_t i = 0; i < t.l.size(); i++) if (std::fabs(t.l[i]) > std::fabs(t.l[at])) at = i;
    say(t.in[at] == 0.5f, "clean: through the machine an impulse comes out %d samples late", int(at) - int(std::max_element(t.in.begin(), t.in.end()) - t.in.begin()));
    for (double f : {100., 1000., 8000.}) { run(0.5, sine(f, 0.2)); t = run(0.5, sine(f, 0.2)); const double g = dB(tone(t.l, f) / 0.2); say(std::fabs(g) < 1.6, "clean: machine alone, all shaping off, %g Hz comes out at %+.2f dB", f, g); }
    std::vector<float> first; double worst = 0; for (int size : {128, 1, 7, 32, 500}) { fresh(1); setp(kinbend, 20); auto x = run(3, music, size); if (first.empty()) first = x.l; else for (size_t i = 0; i < first.size(); i++) worst = std::max(worst, double(std::fabs(first[i] - x.l[i]))); }
    say(worst < 2e-3, "clean: blocks of 1, 7, 32, 128 and 500 samples agree within %.5f", worst);
}
static void ear() {
    double least = 1, other = 0, semi = 0; for (int v = 0; v < 8; v++) { fresh(0); bare(); setp(kfollow, 100); setp(klisten, 1); setp(ksense, 50); setp(kfocus, 40); for (int i = 0; i < 8; i++) setp(kt1 + i, float(40 + 5 * i)); run(1.5, sine(hz(40 + 5 * v), 0.2));
        for (int i = 0; i < 8; i++) if (i == v) least = std::min<double>(least, plugin->engine.ear[i]); else other = std::max<double>(other, plugin->engine.ear[i]);
        fresh(0); bare(); setp(kfollow, 100); setp(klisten, 1); setp(ksense, 50); setp(kfocus, 40); for (int i = 0; i < 8; i++) setp(kt1 + i, float(40 + 5 * i)); run(1.5, sine(hz(41 + 5 * v), 0.2)); semi = std::max<double>(semi, plugin->engine.ear[v]); }
    say(least > 0.9 && other < 0.05 && semi < 0.7, "ear: a sine at a voice's pitch opens that voice to at least %.2f and the others, five semitones away, to at most %.2f (one semitone off: %.2f)", least, other, semi);
    double lo = 1, hi = 0; for (double a : {0.5, 0.1, 0.02, 0.006}) { fresh(0); bare(); setp(kfollow, 100); run(1.5, sine(hz(50), a)); setp(kt3, 50); run(1.5, sine(hz(50), a)); lo = std::min<double>(lo, plugin->engine.ear[2]); hi = std::max<double>(hi, plugin->engine.ear[2]); }
    say(hi - lo < 0.05 && lo > 0.8, "ear: from -9 to -47 dBFS the opening stays between %.2f and %.2f", lo, hi);
    fresh(0); bare(); setp(kfollow, 100); setp(klisten, 0); setp(kfall, 300); setp(ksense, 50); run(1, sine(1000, 0.3)); const double full = plugin->engine.ear[0]; run(1, sine(1000, 0.03)); const double part = plugin->engine.ear[0]; run(3, sine(1000, 0.002)); const double nothing = plugin->engine.ear[0];
    say(full > 0.95 && part > 0.05 && part < 0.6 && nothing < 0.001, "ear: Listen > Level opens to %.2f at -13 dB, %.2f at -33 dB, %.3f at -57 dB", full, part, nothing);
    for (float fall : {100.f, 1000.f, 5000.f}) { fresh(0); bare(); setp(kfollow, 100); setp(klisten, 0); setp(kfall, fall); run(1, sine(500, 0.4)); double t = 0; while (plugin->engine.ear[0] > 0.1 && t < 20) { run(0.005, none); t += 0.005; } say(t > 0.0008 * fall && t < 0.0013 * fall + 0.07, "ear: Fall %.0f ms: down to a tenth in %.0f ms", double(fall), t * 1000); }
    for (float rise : {2.f, 200.f}) { fresh(0); bare(); setp(kfollow, 100); setp(klisten, 0); setp(krise, rise); run(0.1, none); double t = 0; while (plugin->engine.ear[0] < 0.63 && t < 5) { run(0.001, sine(500, 0.5), 32); t += 0.001; } say(t < 0.0014 * rise + 0.03, "ear: Rise %.0f ms: 63 %% open after %.0f ms", double(rise), t * 1000); }
}
static void ways() {
    auto voice = [](float bend) { fresh(0); bare(); setp(kholda, 100); for (int i = 0; i < 4; i++) setp(kt1 + i, 57); setp(kinbend, bend); run(1.5, sine(900, 0.2)); return run(1, sine(900, 0.2)); };
    auto a = voice(0), b = voice(30); const double c = hz(57);
    say(tone(b.l, 900 + c) > 20 * tone(a.l, 900 + c), "ways: Bend 30 puts the input's sidebands on a voice: %.1f dB, %.1f without", dB(tone(b.l, 900 + c)), dB(tone(a.l, 900 + c)));
    fresh(0); bare(); setp(kspace, 100); setp(kdmix, 100); setp(kfb, 0); setp(ktime1, 200); setp(ktime2, 300); run(0.5, none); const long t0 = clockNow; auto e = run(0.5, [=](long i) { return i - t0 < 40 ? 0.5f : 0.0f; }); size_t at = 0; for (size_t i = 0; i < e.l.size(); i++) if (std::fabs(e.l[i]) > std::fabs(e.l[at])) at = i;
    say(std::fabs(double(at) / rate - 0.2) < 0.003, "ways: To Space sends the input to the delay: Time 1 of 200 ms answers after %.0f ms", double(at) / rate * 1000);
    setp(kspace, 0); run(1, none); e = run(1, sine(700, 0.3)); say(rms(e.l) < 1e-5, "ways: To Space 0, voices shut: the machine is silent (%.0f dB)", dB(rms(e.l)));
    auto duck = [](float d) { fresh(0); bare(); setp(kholda, 100); setp(kwakes, 0); setp(kduck, d); run(3, sine(4000, 0.5)); return tone(run(0.5, sine(4000, 0.5)).l, hz(36 + 7 * 0)); };
    const double d0 = duck(0), d1 = duck(100); say(d1 < 0.05 * d0, "ways: Duck 100 takes a drone under loud input from %.1f to %.1f dB", dB(d0), dB(d1));
    fresh(0); bare(); setp(kholda, 80); auto q = run(3, none); say(rms(q.l) == 0, "ways: Hold > With Sound: silent before anything comes in"); run(1, music); q = run(1, music); const double with = rms(q.l); q = run(1, none); const double after = rms(q.l); run(12, none); q = run(1, none);
    say(with > 0.003 && after > 0.003 && rms(q.l) == 0, "ways: ... %.1f dB with music, %.1f dB in the second after it, exactly silent 14 s later", dB(with), dB(after));
    setp(kwakes, 2); q = run(1, none); const double still = rms(q.l); playing = true; q = run(1, none); say(still == 0 && rms(q.l) > 0.003, "ways: Hold > With MPC starts with the transport"); playing = false;
    fresh(0); bare(); setp(kspace, 100); setp(kinput, 12); setp(kmix, 0); run(0.5, music); q = run(1, music); say(q.l == q.in, "ways: Input does not touch the clean sound");
    for (int up = 0; up < 2; up++) { fresh(0); bare(); setp(kspace, 100); setp(kvoices, 0); setp(up ? khicut : klocut, 1000); double g[2]; int k = 0; for (double f : {100., 10000.}) { run(0.3, sine(f, 0.2)); g[k++] = dB(tone(run(0.5, sine(f, 0.2)).l, f) / 0.2); } say(up ? g[1] < -25 && g[0] > -3 : g[0] < -25 && g[1] > -4, "ways: %s Cut at 1 kHz: 100 Hz %.1f dB, 10 kHz %.1f dB", up ? "High" : "Low", g[0], g[1]); }
}
static void hands() {
    fresh(0); bare(); run(0.1, none); setp(kx1, 0.5f); setp(ky1, 0.47f); auto a = run(1.5, none); setp(kx1, 0); setp(ky1, 0); setp(kfast12, 1); run(3, none); auto b = run(0.5, none);
    say(rms(a.l, 44100) > 0.003 && rms(b.l) == 0, "hands: a finger on plate 1 sounds with no input (%.1f dB) and stops after it lifts", dB(rms(a.l, 44100)));
    fresh(0); bare(); setp(klatch, 1); setp(kfast12, 1); run(0.1, none); setp(kx2, 0.5f); setp(ky2, 0.47f); run(0.2, none); setp(kx2, 0); setp(ky2, 0); a = run(2, none); setp(kx2, 0.5f); setp(ky2, 0.47f); run(0.2, none); setp(kx2, 0); setp(ky2, 0); run(3, none); b = run(0.5, none);
    say(rms(a.l, 44100) > 0.003 && rms(b.l) == 0, "hands: Latch keeps it, the next touch lets it go");
    // the clean sound goes straight through a program pick and a project load
    auto jump = [](const Take& t) { float m = 0; for (size_t i = 1; i < t.l.size(); i++) m = std::max(m, std::fabs(t.l[i] - t.l[i - 1])); return m; };
    float worst = 0, own = 0; for (int k = 0; k < plugin->numPrograms(); k++) { fresh(k); run(2, sine(130.8, 0.3)); own = std::max(own, jump(run(0.5, sine(130.8, 0.3)))); plugin->setProgram((k + 1) % plugin->numPrograms()); plugin->reset(); auto t = run(0.1, sine(130.8, 0.3)); worst = std::max(worst, jump(t)); own = std::max(own, jump(run(0.5, sine(130.8, 0.3)))); }
    say(worst < 1.2f * own, "hands: %d program picks while it plays: biggest step %.4f, the programs' own %.4f", plugin->numPrograms(), double(worst), double(own));
    fresh(0); bare(); setp(kmix, 50); setp(kholda, 60); run(2, sine(130.8, 0.3)); const float usual = jump(run(0.5, sine(130.8, 0.3))); plugin->loadExtraState(nullptr, 0); plugin->reset(); auto t = run(0.2, sine(130.8, 0.3)); double least = 1; for (size_t i = 0; i + 441 < t.l.size(); i += 441) { std::vector<float> w(t.l.begin() + long(i), t.l.begin() + long(i) + 441); least = std::min(least, rms(w)); }
    say(jump(t) < 1.3f * usual && least > 0.05, "hands: a project load: step %.4f (usual %.4f), the clean sound never drops under %.1f dB", double(jump(t)), double(usual), dB(least));
    plugin->reset(); setp(kmix, 100); setp(kspace, 100); auto n = run(0.1, [](long i) { return i % 50 == 0 ? NAN : i % 77 == 0 ? INFINITY : 0.1f; }); t = run(1, sine(500, 0.2)); say(rms(t.l, 22050) > 0.05, "hands: bad numbers in the input do no harm: %.1f dB afterwards", dB(rms(t.l, 22050)));
}
static void programs(int part, int parts) {
    FILE* f = std::fopen(("build/levels_" + std::to_string(part) + ".txt").c_str(), "w");
    for (int k = part; k < plugin->numPrograms(); k += parts) {
        fresh(k); run(4, music); auto t = run(16, music); const double all = loud(t.l) - loud(t.in);
        fresh(k); setp(kmix, 100); run(4, music); auto w = run(16, music); const double wet = loud(w.l) - loud(w.in); double open = 0; for (int n = 0; n < 200; n++) { run(0.04, music); for (float e : plugin->engine.ear) open += e / 1600.0; }
        run(20, none); auto end = run(1, none); float peak = 0; for (float v : t.l) peak = std::max(peak, std::fabs(v));
        const bool sings = std::string(factoryBank[k].name) == "Selfish Echo";
        std::fprintf(f, "LEVEL\t%s\t%.2f\n", factoryBank[k].name, wet);
        say(all < 1.5 && all > -5 && (rms(end.l) < 1e-2 || sings), "program %2d %-20s %+5.1f dB against the input, machine alone %+5.1f, peak %.2f, voices open %.2f, after 20 s of silence %.0f dB", k + 1, factoryBank[k].name, all, wet, double(peak), open, dB(rms(end.l)));
        fresh(k); if (part == 0 && k < 9) run(60, [](long i) { return music(i) * 2.4f; }, 512);          // hot and long
    }
    std::fclose(f);
}
static void knobs() {
    std::string dead; for (int id = 0; id < kSound; id++) {
        fresh(11); setp(kholda, 40); setp(kholdb, 40); setp(klink, 1); setp(kbreath, 40); setp(kdmod1, 40); setp(kdmod2, 40); setp(kinbend, 20); setp(kduck, 30); setp(ksnap, id == kscale || id == kroot ? 2 : 0); setp(kself, 0);
        if (id == klink || id == klogic) { setp(ktotal, 0); for (int i = 0; i < 4; i++) setp(ksrc12 + i, 0); } if (id == kfocus) { setp(klisten, 1); setp(kholda, 0); setp(kholdb, 0); setp(ksense, 80); } if (id == kfb) setp(kdmix, 60);
        if (id >= kfast12 && id <= kfast78) setp(kfollow, 0); if (id == kbreath || id == kbspeed) setp(kfollow, 0); if (id == kring) for (int i = 0; i < 4; i++) setp(ksrc12 + i, 2);
        if (id == kwakes) continue;                                      // Always and With Sound are the same while music plays: see "ways"
        if (id == kslow) { setp(kholda, 0); setp(kholdb, 0); setp(kfollow, 0); } if (id == kglide) setp(kt1, 60);
        std::vector<float> state; for (int j = 0; j < Count; j++) state.push_back(plugin->get(j));
        dice = 5; auto one = [&](bool moved) { fresh(11); for (int j = 0; j < Count; j++) setp(j, state[size_t(j)]); auto& d = plugin->param(id); if (id == kset) run(0.1, music); if (moved) setp(id, state[size_t(id)] > (d.min + d.max) * 0.5f ? d.min : d.max); if (id == kglide) { run(0.5, music); setp(kt1, 40); }
            if (id == kslow) { run(0.1, music); setp(kx1, .5f); setp(ky1, .47f); }
            if (id == klatch) { run(0.1, music); setp(kx1, .5f); setp(ky1, .47f); run(0.3, music); setp(kx1, 0); setp(ky1, 0); setp(kfast12, 1); } return run(2.5, music); };
        auto a = one(false), b = one(true); double d = 0; for (size_t i = 0; i < a.l.size(); i++) d += std::pow(double(a.l[i] - b.l[i]), 2); d = std::sqrt(d / double(a.l.size())) / rms(a.l);
        if (d < 0.003) dead += std::string(" ") + plugin->param(id).name;
    }
    say(dead.empty(), "knobs: every one of the %d controls changes the sound%s%s", kSound, dead.empty() ? "" : "; not:", dead.c_str());
}
static void stress() {
    float peak = 0; for (double sr : {44100., 48000., 96000.}) { rate = sr; for (int n = 0; n < 60; n++) { fresh(n % plugin->numPrograms()); dice = uint32_t(n * 77 + 5); for (int id = 1; id < kSound; id++) plugin->setNormalised(id, rnd()); for (int k = 0; k < 4; k++) { plugin->setNormalised(1 + int(rnd() * (kSound - 2)), rnd()); auto t = run(0.5, k & 1 ? noise(0.9) : Fn(music), 1 + int(rnd() * 511), n & 1); for (float v : t.l) peak = std::max(peak, std::fabs(v)); } } }
    rate = 44100; say(true, "stress: 180 random panels at 44.1, 48 and 96 kHz stay finite and under 1 (highest peak %.2f)", double(peak));
}
static void speed() {
    double worst = 0; std::string who; for (int k = 0; k < plugin->numPrograms(); k++) { fresh(k); run(1, music); double c = 1e9; for (int w = 0; w < 8; w++) { spent = 0; rendered = 0; run(0.3, music); c = std::min(c, 100 * spent / (double(rendered) / rate)); } if (c > worst) { worst = c; who = factoryBank[k].name; } }
    fresh(0); run(1, none); spent = 0; rendered = 0; run(2, none); say(worst < 6, "speed: the heaviest program, %s, takes %.2f %% of one core of this PC; asleep %.3f %%", who.c_str(), worst, 100 * spent / (double(rendered) / rate));
}
int main(int argc, char** argv) {
    plugin = new OrpheuzFx(); plugin->prepare(rate, 512); const std::string part = argc > 1 ? argv[1] : "";
    if (part == "clean") clean(); if (part == "ear") ear(); if (part == "ways") ways(); if (part == "hands") hands(); if (part == "programs") programs(std::atoi(argv[2]), std::atoi(argv[3])); if (part == "knobs") knobs(); if (part == "stress") stress(); if (part == "speed") speed();
    return fails ? 1 : 0;
}
