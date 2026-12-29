"""Orpheuz FX factory programs: the source of truth. Writes src/or_bank.h.

    python tools/bank.py            write the header (uses tools/bank_levels.json when it is there)
    python tools/bank.py --level    read build/levels.txt (written by the probe) and store a Machine level for every program, so that
                                    each is as loud as the input at its own Mix, then write the header

A program is a name plus the parameters that differ from the defaults (ids from tools/panel.py; a choice may be given by its
name). Tunings are written as eight MIDI notes, or a root and eight just ratios. Names are moods and plain words.
"""
import json
import math
import pathlib
import sys

import panel

root = pathlib.Path(__file__).resolve().parents[1]


def P(name, *parts, **kw):
    v = {}
    for part in parts + (kw,):
        for k, x in part.items():
            assert k in panel.ID, (name, k)
            p = panel.params[panel.ID[k]]
            if isinstance(x, str):
                assert p[6] == "choice" and x in p[7], (name, k, x)
                x = p[7].index(x)
            v[k] = x
    return name, v


def T(*notes):
    assert len(notes) == 8
    return {"t%d" % (i + 1): round(float(n), 2) for i, n in enumerate(notes)}


def J(base, *ratios): return T(*[base + 12 * math.log2(r) for r in ratios])
def four(key, *v): return {key + p: x for p, x in zip(panel.PAIRS, v)}
def SHARP(*v): return four("sharp", *v)
def MOD(*v): return four("mod", *v)
def SRC(*v): return four("src", *[{"v": "Voices", "l": "LFO CV", "o": "Off"}[x] for x in v])
def FAST(*v): return four("fast", *v)
def HOLD(a, b=None): return dict(holda=a, holdb=a if b is None else b)
def LFO(a, b, logic="Or", link=0): return dict(freqa=a, freqb=b, logic=logic, link=link)
def DLY(t1, t2, fb=30, mix=30, m1=0, m2=0, by="LFO", wave="Triangle"): return dict(time1=t1, time2=t2, fb=fb, dmix=mix, dmod1=m1, dmod2=m2, self=by, wave=wave)
def DIST(drive, mix): return dict(drive=drive, xmix=mix)


VOX, OFF = SRC(*"vvvv"), SRC(*"oooo")
def HEAR(by, follow, voices, bend=0, rise=20, fall=600, sense=50, focus=40): return dict(listen=by, follow=follow, voices=voices, inbend=bend, rise=rise, fall=fall, sense=sense, focus=focus)
def IN(space=100, lo=40, hi=20000): return dict(space=space, locut=lo, hicut=hi)
def OUT(mix, duck=0): return dict(mix=mix, duck=duck)


FIFTHS, MINOR9, HARM = T(36, 43, 50, 57, 62, 64, 67, 74), T(36, 43, 48, 51, 55, 58, 62, 67), J(36, 1, 2, 3, 4, 5, 6, 7, 8)
PROGRAMS = [
    # ---- 1-8: it listens. Program 1 has to work with the MPC Sample's six knobs alone.
    P("Answering Voices", FIFTHS, VOX, MOD(10, 10, 8, 8), SHARP(22, 20, 18, 16), HEAR("Pitch", 85, 85, 0, 25, 1400, 62, 25), DLY(380, 570, 36, 38), OUT(50)),
    P("Sympathetic Strings", J(38, 1, 1.5, 2, 2.5, 3, 4, 5, 6), OFF, SHARP(8, 8, 6, 6), HEAR("Pitch", 100, 95, 0, 60, 4200, 70, 30), DLY(47, 71, 34, 26), dict(width=50, spread=5), OUT(55)),
    P("Loudness Opens It", MINOR9, VOX, MOD(16, 14, 12, 12), SHARP(24, 26, 20, 18), HEAR("Level", 70, 70, 0, 8, 350, 46), DLY(250, 375, 32, 30), OUT(50)),
    P("Ghost Chord", T(41, 48, 53, 56, 60, 63, 68, 72), OFF, SHARP(14, 14, 12, 12), HEAR("Level", 62, 80, 0, 700, 5200, 55), IN(35), dict(vib=1, width=55, warm=45), DLY(700, 1010, 44, 48, 8, 10), OUT(48, 25)),
    P("Under The Drums", T(29, 29.06, 36, 41, 41.05, 48, 53, 60), SRC(*"vovo"), MOD(28, 0, 22, 0), SHARP(34, 26, 28, 20), HEAR("Level", 88, 88, 0, 4, 180, 40), IN(45, 30, 2400), DLY(90, 140, 26, 16), DIST(30, 28), OUT(45)),
    P("Slow To Wake", HARM, VOX, MOD(20, 18, 14, 14), SHARP(10, 12, 8, 10), HEAR("Pitch", 100, 90, 0, 1400, 7000, 74, 15), dict(width=60, breath=30), DLY(880, 1270, 46, 50, 10, 12), OUT(52)),
    P("Octave Shadows", T(36, 36.05, 48, 48.04, 60, 59.96, 72, 72.05), OFF, SHARP(12, 14, 10, 12), HEAR("Pitch", 100, 92, 0, 15, 900, 72, 10), dict(width=70), DLY(33, 49, 28, 30, 14, 18), OUT(52)),
    P("Raga Under You", J(48, .5, .75, 1, 1.0667, 1.25, 1.5, 1.6, 2), SRC(*"vooo"), MOD(20, 0, 0, 0), SHARP(40, 24, 18, 14), HOLD(40, 0), HEAR("Pitch", 85, 80, 0, 40, 1800, 60, 35), dict(root="C", scale="Bhairav"), DLY(460, 690, 40, 34), OUT(46, 30)),
    # ---- 9-16: the input bends the voices, or is one of them
    P("Bent By You", FIFTHS, OFF, SHARP(18, 16, 14, 14), HEAR("Level", 78, 85, 44, 6, 420, 48), DLY(300, 450, 34, 28), OUT(52)),
    P("Torn Speaker", T(31, 38, 43, 46, 55, 58, 62, 67), VOX, MOD(34, 30, 38, 28), SHARP(50, 60, 44, 56), HEAR("Level", 86, 84, 66, 2, 140, 50), DLY(70, 110, 30, 18), DIST(62, 72), OUT(58)),
    P("Radio From Below", T(50, 57.4, 62, 66.3, 71, 74.6, 80, 87), SRC(*"lvlv"), MOD(48, 60, 44, 62), SHARP(60, 70, 40, 80), dict(total=1), HEAR("Level", 74, 74, 30, 3, 260, 48), IN(80, 300, 4200), DLY(180, 47, 46, 40, 30, 44, "Self"), DIST(48, 44), OUT(52)),
    P("Whole Loop", T(34, 41, 46, 53, 58, 61, 65, 70), SRC(*"lvlv"), dict(total=1, ring="One Ring"), MOD(50, 42, 46, 38), SHARP(28, 36, 22, 30), HEAR("Level", 70, 80, 0, 30, 1600, 52), DLY(230, 610, 44, 42, 22, 28, "Self"), DIST(38, 40), OUT(50)),
    P("Metal Mouth", J(45, .5, 1, 1.41, 2, 2.76, 3.5, 4.2, 5.4), OFF, SHARP(6, 8, 6, 8), HEAR("Level", 84, 84, 58, 2, 220, 50), DLY(19, 27, 44, 36), OUT(55)),
    P("Rust On Tape", T(33, 33.2, 45, 48.1, 57, 60.2, 69, 72.1), VOX, MOD(60, 56, 54, 50), SHARP(36, 48, 40, 52), HEAR("Level", 55, 64, 18, 10, 700, 50), IN(100, 80, 6000), DLY(320, 480, 42, 40, 16, 20), DIST(56, 60), OUT(50)),
    P("Pulse Under Glass", T(36, 43, 48, 51, 55, 60, 63, 67), SRC(*"llll"), MOD(38, 32, 28, 26), SHARP(36, 28, 24, 18), LFO(2, 3, "And"), HEAR("Level", 72, 78, 0, 20, 900, 50), DLY(333, 500, 40, 36), OUT(48, 20)),
    P("Insects In The Mix", T(64, 71.2, 80, 85.3, 88, 93.1, 98, 103.4), SRC(*"lllv"), MOD(70, 74, 78, 82), SHARP(30, 50, 40, 60), LFO(23, 7.3, "And", 1), HEAR("Level", 52, 60, 20, 5, 300, 45), DLY(33, 71, 42, 38, 40, 52, "LFO", "Square"), dict(width=70), OUT(40)),
    # ---- 17-24: space first, and drones that play while something plays
    P("Space Only", HEAR("Pitch", 0, 0), DLY(375, 560, 44, 50), OUT(60)),
    P("Selfish Echo", HEAR("Pitch", 0, 0), DLY(410, 270, 49, 58, 34, 42, "Self"), DIST(34, 30), OUT(60)),
    P("Tin Tube", HEAR("Pitch", 0, 0), DLY(9, 13, 50, 60, 12, 15), dict(width=60), OUT(60)),
    P("Broken Motor Echo", HEAR("Pitch", 40, 60), DLY(190, 285, 47, 60, 46, 52, "LFO", "Square"), LFO(5.2, 1.3, "Or", 1), DIST(52, 48), OUT(60)),
    P("Tide Bed", T(38, 45, 50, 57, 62, 66, 69, 74), SRC(*"vovo"), MOD(30, 0, 34, 0), SHARP(8, 12, 6, 10), HOLD(34, 26), HEAR("Pitch", 60, 72, 0, 80, 2600, 60), dict(breath=60, bspeed=0.09, width=60), DLY(24, 37, 40, 44, 30, 36), OUT(44, 40)),
    P("Engine Behind You", T(24, 24.12, 31, 36, 36.1, 43, 48, 55), SRC(*"vlvl"), MOD(46, 32, 42, 28), SHARP(74, 60, 66, 50), HOLD(44, 38), LFO(6.4, 0.8, "And"), HEAR("Level", 40, 66, 14, 10, 300), DLY(140, 210, 34, 20), DIST(50, 54), OUT(40, 45)),
    P("Low Prayer", T(24, 31, 36, 43, 48, 51, 55, 60), SRC(*"vvoo"), MOD(28, 20, 0, 0), SHARP(44, 28, 20, 14), HOLD(32, 0), HEAR("Pitch", 90, 82, 0, 200, 3800, 66, 20), dict(vib=1, warm=60, drift=45), DLY(860, 1240, 42, 38), OUT(48, 25)),
    P("Hands Only", FIFTHS, VOX, MOD(18, 16, 14, 14), SHARP(24, 22, 20, 18), HEAR("Pitch", 0, 90), DLY(410, 620, 38, 34), OUT(50)),
]
assert len(PROGRAMS) == 24, len(PROGRAMS)


def main():
    levels_file = root / "tools/bank_levels.json"
    levels = json.loads(levels_file.read_text()) if levels_file.exists() else {}
    if "--level" in sys.argv:
        for text in (root / "build/levels.txt").read_text().splitlines():
            parts = text.split("\t")
            if len(parts) < 3 or parts[0] != "LEVEL":
                continue
            name, step = parts[1], float(parts[2])           # how far the output lies from the input, dB
            levels[name] = round(max(-12.0, min(6.0, levels.get(name, 0.0) - step - 0.3)), 1)
        levels_file.write_text(json.dumps(levels, indent=1) + "\n")
    names = [n for n, _ in PROGRAMS]
    assert len(set(names)) == len(names)
    out = ["// Written by tools/bank.py: do not edit.", "#pragma once", '#include "or_params.h"', "namespace orf {",
           "struct BankValue { int id; float value; };", "struct BankProgram { const char* name; int count; BankValue values[64]; };",
           "static const BankProgram factoryBank[] = {"]
    for name, v in PROGRAMS:
        v = dict(v)
        if name in levels:
            v["machine"] = levels[name]
        for k, x in v.items():
            assert panel.params[panel.ID[k]][3] <= x <= panel.params[panel.ID[k]][4], (name, k, x)
        assert len(v) <= 64 and len(name) <= 24, name
        items = ", ".join("{k%s, %gf}" % (k, x) if x != int(x) else "{k%s, %d}" % (k, x) for k, x in v.items())
        out.append('    {"%s", %d, {%s}},' % (name, len(v), items))
    (root / "src/or_bank.h").write_text("\n".join(out + ["};", "}"]) + "\n")
    print("bank: %d programs%s" % (len(PROGRAMS), "" if levels else " (not levelled yet)"))


if __name__ == "__main__":
    main()
