// Orpheuz: notes. Scales, the tuning sets, and which key is which plate. Original code (MIT).
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>

namespace orf {
inline int fdiv(int a, int b) { return a >= 0 ? a / b : -((b - 1 - a) / b); }
inline int mod(int a, int b) { return a - b * fdiv(a, b); }
constexpr int kScales = 8;
static const int kScaleSize[kScales] = {7, 7, 5, 7, 7, 7, 7, 6};
static const int kScale[kScales][7] = {{0, 2, 4, 5, 7, 9, 11}, {0, 2, 3, 5, 7, 8, 10}, {0, 3, 5, 7, 10}, {0, 2, 3, 5, 7, 9, 10},
                                       {0, 1, 3, 5, 7, 8, 10}, {0, 2, 3, 5, 7, 8, 11}, {0, 1, 4, 5, 7, 8, 11}, {0, 2, 4, 6, 8, 10}};
inline float snapped(int snap, int scale, int root, float note) {
    if (snap == 0) return note;
    if (snap == 1) return std::floor(note + 0.5f);
    float best = note, dist = 1e9f;
    const int n = int(std::floor(note));
    for (int k = n - 3; k <= n + 4; k++)
        for (int i = 0; i < kScaleSize[scale]; i++)
            if (mod(k - root, 12) == kScale[scale][i] && std::fabs(float(k) - note) < dist) { dist = std::fabs(float(k) - note); best = float(k); }
    return best;
}
// The eight tunings of a set, voice 1 to 8, from the root near C3 (48). Just intervals are written as fractions.
inline void tuningSet(int set, int root, int scale, float* out) {
    const float base = 48.0f + float(root > 6 ? root - 12 : root);
    auto just = [&](const float* r) { for (int i = 0; i < 8; i++) out[i] = base + 12.0f * std::log2(r[i]); };
    auto semi = [&](const float* s) { for (int i = 0; i < 8; i++) out[i] = base + s[i]; };
    switch (set) {
    case 1: for (int i = 0; i < 8; i++) out[i] = base + float(12 * (i / kScaleSize[scale]) + kScale[scale][i % kScaleSize[scale]]); break;
    case 2: { static const float s[8] = {-12, -5, 2, 9, 14, 16, 19, 26}; semi(s); break; }
    case 3: { static const float r[8] = {0.5f, 0.75f, 1, 1.25f, 1.5f, 1.875f, 2, 3}; just(r); break; }
    case 4: { static const float r[8] = {0.5f, 0.75f, 1, 16 / 15.0f, 1.25f, 1.5f, 1.6f, 2}; just(r); break; }
    case 5: { static const float r[8] = {0.5f, 1, 1.5f, 2, 2.5f, 3, 3.5f, 4}; just(r); break; }
    case 6: { static const float s[8] = {-12, -5, 0, 3, 7, 10, 14, 15}; semi(s); break; }
    case 7: { static const float s[8] = {-12, -10.95f, 0, 0.62f, 1.05f, 2.1f, 12, 13.1f}; semi(s); break; }
    default: { static const float s[8] = {-12, -11.95f, 0, 0.06f, 12, 11.94f, 24, 24.05f}; semi(s); break; }
    }
}
inline std::string noteText(float note) {
    static const char* const name[] = {"C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"};
    const int n = int(std::floor(note + 0.5f)), c = int(std::floor((note - float(n)) * 100 + 0.5f));
    char b[24];
    if (c == 0) std::snprintf(b, sizeof b, "%s%d", name[mod(n, 12)], fdiv(n, 12) - 2);
    else std::snprintf(b, sizeof b, "%s%d %+d", name[mod(n, 12)], fdiv(n, 12) - 2, c);
    return b;
}
}  // namespace orf
