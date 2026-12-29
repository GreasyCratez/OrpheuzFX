"""One ordered contract for Orpheuz FX: the parameter list (order and ids are permanent once released), which page and Q-Link
column each parameter is on, and src/or_params.h for the engine. tools/make_skin.py imports it to draw the skin.

    python tools/panel.py        writes src/or_params.h and refreshes plugin.json
"""
import json
import pathlib

VERSION = "0.1.0"
UID = "OrFx"
DESCRIPTION = ("The Orpheuz drone machine with an audio input. What you play into it opens its eight voices, by loudness or because it hears "
               "each voice's own pitch, bends them with audio-rate FM, and runs through the same two cross-coupled lo-fi delays and "
               "distortion. Touch the eight steel plates to play over the track. A governor keeps it as loud as the input. 24 programs.")
root = pathlib.Path(__file__).resolve().parents[1]

PAIRS = ("12", "34", "56", "78")
SOURCES = ["LFO CV", "Off", "Voices"]                        # the switch: down, middle, up
STRUCT = ["Two Loops", "One Ring"]
ONOFF = ["Off", "On"]
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
SETS = ["Own", "Scale", "Fifths", "Just Drone", "Raga", "Harmonics", "Minor", "Cluster", "Octaves"]
SNAPS = ["Free", "Semitones", "Scale"]
SCALES = ["Major", "Minor", "Pentatonic", "Dorian", "Phrygian", "Harmonic", "Bhairav", "Whole"]
LISTENS = ["Level", "Pitch"]
WAKES = ["Always", "With Sound", "With MPC"]
TUNES = (36, 43, 48, 55, 60, 64, 67, 72)
LOW = (15, 15, 27, 27, 27, 27, 39, 39)

params = []     # (id, name, default, lo, hi, unit, kind, choices, decimals, skew)


def add(id, name, val, lo=0, hi=100, unit="%", kind="float", choices=None, dec=0, skew=1.0):
    params.append((id, name, val, lo, hi, unit, kind, choices, dec, skew))


def choice(id, name, opts, index=0):
    add(id, name, opts.index(index) if isinstance(index, str) else index, 0, len(opts) - 1, "", "choice", opts)


add("volume", "Volume", 0, -60, 6, "dB", dec=1, skew=2.0)         # the whole output, clean sound too. Parameter 0: the MPC nudges it on every load
for k in range(8):
    add("t%d" % (k + 1), "Tune %d" % (k + 1), TUNES[k], LOW[k], LOW[k] + 72, "note", dec=2)
for p in PAIRS:
    add("sharp" + p, "Sharp " + p, 20)
for p in PAIRS:
    add("mod" + p, "Mod " + p, 0)
for p in PAIRS:
    choice("src" + p, "Source " + p, SOURCES, "Off")
for p in PAIRS:
    choice("fast" + p, "Fast " + p, ONOFF)
add("holda", "Hold 1234", 0)
add("pitcha", "Pitch 1234", 0, -36, 3, "st", dec=1, skew=2.0)     # near the top: unshifted
add("holdb", "Hold 5678", 0)
add("pitchb", "Pitch 5678", 0, -36, 3, "st", dec=1, skew=2.0)
choice("total", "Total FB", ONOFF)
choice("vib", "Vibrato", ONOFF)
choice("ring", "Structure", STRUCT)
choice("latch", "Latch", ONOFF)
add("freqa", "Freq A", 1.6, 0.05, 60, "Hz", "log", dec=2)
add("freqb", "Freq B", 0.7, 0.05, 60, "Hz", "log", dec=2)
choice("logic", "And / Or", ["Or", "And"])
choice("link", "Link", ONOFF)
add("time1", "Time 1", 240, 5, 1500, "ms", "log")
add("time2", "Time 2", 370, 5, 1500, "ms", "log")
add("fb", "Feedback", 30)
add("dmix", "Delay Mix", 25)
add("dmod1", "Delay Mod 1", 0)
add("dmod2", "Delay Mod 2", 0)
choice("self", "Self / LFO", ["LFO", "Self"])
choice("wave", "LFO Wave", ["Triangle", "Square"])
add("drive", "Drive", 30)
add("xmix", "Dist Mix", 0)
# ---- ours
choice("set", "Tuning Set", SETS)                         # turning it (or Root) writes the eight tunings
choice("root", "Root", NOTES)
choice("snap", "Snap", SNAPS)
choice("scale", "Scale", SCALES, "Minor")
add("spread", "Spread", 0, 0, 100, "ct")
add("glide", "Glide", 40, 0, 2000, "ms", skew=0.4)
add("fine", "Fine Tune", 0, -50, 50, "ct", dec=1)
add("drift", "Drift", 20)
add("bleed", "Bleed", 15)
add("slow", "Slow Hand", 0)
add("warm", "Warmth", 20)
add("width", "Width", 15)
add("breath", "Breath", 0)
add("bspeed", "Breath Speed", 0.12, 0.02, 2, "Hz", "log", dec=2)
choice("wakes", "Hold Wakes", WAKES, "With Sound")           # Hold sounds while something comes in, and fades 2 s after it stops
# ---- the way in: what makes it an effect
add("input", "Input", 0, -24, 24, "dB", dec=1)            # what the machine hears; the clean sound is not touched
add("locut", "Low Cut", 40, 20, 1000, "Hz", "log")
add("hicut", "High Cut", 20000, 500, 20000, "Hz", "log")
add("space", "To Space", 100)                             # the input into the delay and the distortion
add("follow", "Follow", 80)                               # how far the input opens the voices
add("voices", "Voices", 80)
add("inbend", "Input Bend", 0)                            # the input as FM on all eight voices
choice("listen", "Listen", LISTENS, "Pitch")
add("duck", "Duck", 0)
add("machine", "Machine", 0, -24, 12, "dB", dec=1)        # the machine's own level, before Mix
add("mix", "Mix", 50)
add("sense", "Sense", 50)
add("rise", "Rise", 20, 1, 2000, "ms", "log")
add("fall", "Fall", 600, 10, 10000, "ms", "log")
add("focus", "Focus", 40)                                 # Listen > Pitch: how narrow each voice's ear is
SOUND = len(params)
for k in range(8):                                        # an XY pad over every plate; both go back to 0 when the finger lifts
    add("x%d" % (k + 1), "Plate %d Across" % (k + 1), 0, 0, 1, "", dec=3)
    add("y%d" % (k + 1), "Plate %d Up" % (k + 1), 0, 0, 1, "", dec=3)
LIVE = len(params)
for k in range(8):
    add("glow%d" % (k + 1), "Glow %d" % (k + 1), 0, 0, 1, "", dec=3)
for p in PAIRS:
    add("flow" + p, "Flow " + p, 0, 0, 1, "", dec=3)
add("lampa", "LFO Lamp", 0, 0, 1, "", dec=3)
add("lampb", "Output Lamp", 0, 0, 1, "", dec=3)
add("lampc", "Input Lamp", 0, 0, 1, "", dec=3)

ID = {p[0]: i for i, p in enumerate(params)}
GLOWS, FLOWS, LAMPS = 12, 8, 6                            # frames of the three kinds of live picture


def cols(*groups):
    return [(caption, [ID[k] for k in ids.split()]) for caption, ids in groups]


pages = {
    "INPUT": cols(("SOUND IN", "input locut hicut space"), ("VOICES", "follow voices inbend listen"), ("SOUND OUT", "duck machine mix volume")),
    "ORPHEUZ": cols(("12", "t1 t2 sharp12 mod12"), ("34", "t3 t4 sharp34 mod34"), ("56", "t5 t6 sharp56 mod56"), ("78", "t7 t8 sharp78 mod78")),
    "GROUPS": cols(("VOICES 1234", "holda pitcha src12 src34"), ("STRUCTURE", "total vib ring latch"), ("VOICES 5678", "holdb pitchb src56 src78"),
                   ("RELEASE", "fast12 fast34 fast56 fast78")),
    "SPACE": cols(("HYPER LFO", "freqa freqb logic link"), ("MOD DELAY", "time1 time2 fb dmix"), ("DELAY MOD", "dmod1 dmod2 self wave"), ("DISTORTION", "drive xmix volume")),
    "TUNING": cols(("VOICES 1234", "t1 t2 t3 t4"), ("VOICES 5678", "t5 t6 t7 t8"), ("TUNING", "set root snap scale"), ("WANDER", "spread fine glide drift")),
    "EXTRA": cols(("LIFE", "bleed slow warm width"), ("BREATH", "breath bspeed wakes"), ("LISTENING", "sense rise fall focus")),
}
# MPC Sample: three knobs, and three more with SHIFT. As permanent as the parameter order.
KNOBS = [("follow", "Follow"), ("fb", "Feedback"), ("mix", "Mix")]
SHIFT = [("inbend", "Bend"), ("dmix", "Delay"), ("xmix", "Dist")]
TABS = [(n, i, 0) for i, n in enumerate(pages)]
_on = {i for t in TABS for _, ids in pages[t[0]] for i in ids}
assert _on == set(range(SOUND)), [params[i][1] for i in set(range(SOUND)) ^ _on]
assert len({p[1] for p in params}) == len(params), "two parameters share a name"


def generate():
    path = root / "plugin.json"
    p = json.loads(path.read_text())
    p.update(name="Orpheuz FX", manufacturer="GreasyCratez", author="GreasyCratez", version=VERSION, uid=UID, category="Effect", shortName="ORPHEUZ FX",
             knobs=[{"parameter": ID[k], "label": t} for k, t in KNOBS], shiftKnobs=[{"parameter": ID[k], "label": t} for k, t in SHIFT],
             url="https://greasy.wtf/cratez", description=DESCRIPTION, license="MIT")
    path.write_text(json.dumps(p, indent=2) + "\n")
    enum = ", ".join("k" + a[0] for a in params)
    src = ["// Written by tools/panel.py: do not edit. The order and the ids are permanent.", "#pragma once", '#include "mpc_plugin.h"', "namespace orf {",
           "enum Param { " + enum + ", Count };",
           "constexpr int kSound = %d, kTouch = %d, kLive = %d, kGlows = %d, kFlows = %d, kLamps = %d;" % (SOUND, SOUND, LIVE, GLOWS, FLOWS, LAMPS),
           "inline mpc::Param descriptor(int i) {", "    switch (i) {"]
    for i, (id, name, v, lo, hi, u, k, c, dec, skew) in enumerate(params):
        a = '%s,%s,%s,""' % (lo, hi, v)                   # no unit field: units are written into the value's own text
        if k in ("float", "log"):
            a += ",%d" % dec
        if k == "float" and skew != 1:
            a += ",%.2ff" % skew
        if k == "choice":
            a = "{" + ",".join(json.dumps(t) for t in c) + "}," + str(v)
        src.append('    case %d: return mpc::%sParam("%s","%s",%s);' % (i, k, id, name, a))
    (root / "src/or_params.h").write_text("\n".join(src + ["    default: return {};", "    }", "}",
                       "static const char* const kUnit[Count] = {%s};" % ", ".join(json.dumps(p[5]) for p in params), "}"]) + "\n")
    print("panel: %d parameters (%d sound, %d touch, %d display), %d pages" % (len(params), SOUND, LIVE - SOUND, len(params) - LIVE, len(TABS)))


if __name__ == "__main__":
    generate()
