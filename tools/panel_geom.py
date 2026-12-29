"""panel_geom.py - where everything sits on Orpheuz FX's pages, in final screen pixels (1280 x 628).

The print painter (panel_paint.py), the Blender bake (render_plates.py) and the skin (make_skin.py) all read this one file, so
the art, the hardware and the touch areas cannot drift apart. The bake's camera is orthographic and tilted TILT degrees; a point of
the panel's top lands exactly where it is written here.

The instrument: one creamy-white metal panel; the pages are cuts of it. ORPHEUZ is its lower half (four boxes, a pair of voices
each, and the eight contact plates), GROUPS its middle, SPACE its top row; TUNING and EXTRA are ours and use the same parts.
"""
import math

import panel

W, H, PPU, TILT, PANEL_Z = 1280, 628, 100.0, 15.0, 0.42
CT, ST = math.cos(math.radians(TILT)), math.sin(math.radians(TILT))
PAGES = [t[0] for t in panel.TABS]
P = panel.params
COL = 315                                          # four boxes share their upright lines, as on the original
X = [10 + COL * k for k in range(5)]
DIAL, STAR, POINT = 0.52, 0.35, 0.46               # radii in units: the engraved dial, the small black knob, the pointer knob
STAR_IN, STAR_OUT = 40, 49                         # the printed rays round a small knob, pixels
SWEEP = 270.0
HEADER_Y = 23
LATCH = (452, 31)
PLATE_Y, PLATE_B, PLATE_W, CONTACT = 486, 624, 120, (537, 594)
PLATE_X = [X[0] + COL / 4.0 + COL / 2.0 * k for k in range(8)]
LAMPS = {"INPUT": [("lampc", (1010, 432)), ("lampb", (1214, 432))], "ORPHEUZ": [("lampb", (640, 565))], "SPACE": [("lampa", (222, 456)), ("lampb", (1167, 515))]}      # amber, green
RINGS = ("INPUT", "EXTRA")                          # pages whose fourth box shows the eight voices as a circle
TOGGLES = {"src": 3}                               # how many positions; every other switch has two


RING = (1112, 232, 98)                              # the eight voices as a circle


def ring_at(v):
    a = math.radians(45 * v - 90)
    return RING[0] + RING[2] * math.cos(a), RING[1] + RING[2] * math.sin(a)


def slug(page): return page.lower()
def pid(i): return P[i][0]


def kind(i):
    id = pid(i)
    if id[0] == "t" and id[1:].isdigit(): return "dial"
    if P[i][6] == "choice" and len(P[i][7]) == 2: return "toggle"
    if id.startswith("src"): return "toggle"
    return "star"


ROWS = {"ORPHEUZ": [(54, 110), (166, 110), (278, 100), (380, 100)], "SPACE": [(50 + 135 * r, 131) for r in range(4)],
        "GROUPS": [(50, 116), (168, 116), (286, 149), (437, 149)]}      # three finger-high places for a SOURCE switch
OTHER = [(50 + 135 * r, 131) for r in range(4)]


def positions(i): return len(P[i][7]) if kind(i) == "toggle" else 0


def cells(page):
    """[(column, parameter, cell box, part's centre, part, text box)] of the Q-Linked controls."""
    out = []
    for c, (_, ids) in enumerate(panel.pages[page]):
        for r, i in enumerate(ids):
            y, h = (ROWS.get(page) or OTHER)[r]
            x0 = X[c] + 5
            if page == "ORPHEUZ":
                w, kx, text = 210, X[c] + 158, (X[c] + 12, X[c] + 104)
            else:
                w, kx, text = COL - 10, X[c] + 212, (X[c] + 16, X[c] + 156)
            k = kind(i)
            if page == "SPACE" and k == "star": k = "pointer"
            out.append((c, i, (x0, y, x0 + w, y + h), (kx, y + h / 2.0), k, (text[0], y + h / 2.0 - 22, text[1], y + h / 2.0 + 30)))
    return out


def extras(page):
    """Touch switches that are not on this page's Q-Links (they are on GROUPS): [(parameter, centre, positions, box)]."""
    if page != "ORPHEUZ": return []
    out = [(panel.ID["latch"], LATCH, 2, (LATCH[0] - 88, 0, LATCH[0] + 34, 49))]
    for c, p in enumerate(panel.PAIRS):
        x = X[c] + 267
        out.append((panel.ID["fast" + p], (x, 146), 2, (x - 39, 92, x + 39, 200)))
        out.append((panel.ID["src" + p], (x, 322), 3, (x - 39, 246, x + 39, 396)))
    return out


def toggles(page):
    return [(i, at, positions(i)) for _, i, _, at, k, _ in cells(page) if k == "toggle"] + [(i, at, n) for i, at, n, _ in extras(page)]


# What a source switch is set to when it is up, as printed on the original
UP = {"src12": "34", "src34": "12", "src56": "78", "src78": "56"}
WORDS = {"logic": ("AND", "OR"),
         "listen": ("PITCH", "LEVEL"), "self": ("SELF", "LFO"), "wave": ("~sq", "~tri")}
WORDS.update({"fast" + p: ("", "FAST") for p in panel.PAIRS})
LEVER = {"fast12": -1, "fast34": -1, "fast56": -1, "fast78": -1}      # -1: on is DOWN, as the word under it says

NAMES = {"holda": "HOLD", "holdb": "HOLD", "pitcha": "PITCH", "pitchb": "PITCH", "total": "TOTAL FB", "vib": "VIBRATO", "ring": "STRUCTURE", "latch": "LATCH",
         "freqa": "FREQ A", "freqb": "FREQ B", "logic": "AND/OR", "link": "LINK", "time1": "TIME 1", "time2": "TIME 2", "fb": "FB", "dmix": "MIX", "dmod1": "MOD 1", "dmod2": "MOD 2",
         "self": "SELF/LFO", "wave": "WAVE", "drive": "DRIVE", "xmix": "MIX", "volume": "VOLUME", "set": "SET", "root": "ROOT", "snap": "SNAP", "scale": "SCALE",
         "spread": "SPREAD", "fine": "FINE", "glide": "GLIDE", "drift": "DRIFT", "bleed": "BLEED", "slow": "SLOW HAND", "warm": "WARMTH", "width": "WIDTH",
         "breath": "BREATH", "bspeed": "SPEED", "wakes": "WAKES",
         "input": "INPUT", "locut": "LOW CUT", "hicut": "HIGH CUT", "space": "TO SPACE", "follow": "FOLLOW", "voices": "VOICES", "inbend": "BEND", "listen": "LISTEN",
         "duck": "DUCK", "machine": "MACHINE", "mix": "MIX", "sense": "SENSE", "rise": "RISE", "fall": "FALL", "focus": "FOCUS"}
SUB = {"holda": "1234", "pitcha": "1234", "holdb": "5678", "pitchb": "5678"}
for _p in panel.PAIRS:
    NAMES["sharp" + _p], NAMES["mod" + _p], NAMES["src" + _p], NAMES["fast" + _p] = "SHARP", "MOD", "SOURCE", "FAST"
    SUB["src" + _p] = SUB["fast" + _p] = _p
for _k in range(8):
    NAMES["t%d" % (_k + 1)] = "TUNE %d" % (_k + 1)

if __name__ == "__main__":
    for page in PAGES:
        for _, i, box, at, k, _ in cells(page): print(page, pid(i), box, at, k)
