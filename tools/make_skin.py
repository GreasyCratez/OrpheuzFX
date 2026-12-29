"""Orpheuz FX's skin: the live parts on top of the rendered panel.

    python tools/make_skin.py build/params.json skins --preview docs/skin-preview

The pages are 3D plates baked once with Blender (tools/bake.py -> tools/chassis/, checked in). This script needs only Pillow + NumPy and
writes skins/ (TUI.json, Q-Links.json, PNGs):

  dials      the plate holds the dial; one film strip turns its engraved scale and the dot on its centre
  knobs      the plate holds the small knobs, a film strip their white line; the pointer knobs of SPACE are film strips of the whole knob
  switches   cut from the bakes with every lever down, in the middle and up; a clear button (three for SOURCE) takes the taps
  light      a sounding plate glows round its contacts, a routing line lights as far as its pair is bent, two lamps: display parameters
  plates     one XYPad each, on top of everything: X and Y go back to 0 when the finger lifts (ResetOnGestureEnd)

Six function keys, every page in vertical Q-Link columns (top knob = top control). Pages and parameter order come from tools/panel.py,
every position from tools/panel_geom.py.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

here = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(os.getenv("MPC_SDK", here.parents[2])) / "tools"))
from gen_ui import Obj, obj, entry, component_definition as comp, action, knob_filmstrip_data, overlay_component, knob_overlay_data, menu_overlay_data, dump_json, button_data  # noqa: E402
import art, gc_mark, panel, panel_paint  # noqa: E402  (gc_mark prints the Greasy.wtf mark through panel_paint.py)
import panel_geom as G  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("params", type=Path)
ap.add_argument("out", type=Path)
ap.add_argument("--preview", type=Path, required=True)
args = ap.parse_args()
for path in (args.out, args.preview): path.mkdir(parents=True, exist_ok=True)
P = json.loads(args.params.read_text(encoding="utf-8"))["params"]
assert len(P) == len(panel.params) and all(p["name"] == q[1] for p, q in zip(P, panel.params)), "tools/panel.py and %s disagree" % args.params
ID, CHASSIS = panel.ID, here / "chassis"
INK = "ff%02x%02x%02x" % art.INK
VALUE = 29

# What the pictures in docs/ show where the engine lights things while it plays: four plates held, two pairs bent
SHOW = {"glow1": .95, "glow3": .7, "glow6": 1, "glow8": .5, "flow12": .9, "flow56": .7, "lampa": .8, "lampb": .9, "lampc": .8, "src12": 1, "src56": 1, "src34": .5, "src78": 0,
        "mod12": .46, "mod56": .38, "mod34": .1, "mod78": .22}
SHOW = {ID[k]: v for k, v in SHOW.items()}
SHOW_TEXT = {ID["src12"]: "Voices", ID["src56"]: "Voices", ID["src78"]: "LFO CV", ID["mod12"]: "46 %", ID["mod56"]: "38 %", ID["mod34"]: "10 %", ID["mod78"]: "22 %"}


def handle(i): return "Parameter %d" % i
def rect(*v): return " ".join(str(int(round(x))) for x in v)
def norm(i): return SHOW.get(i, P[i]["default"])


assets, tabs, links, touch, placed_ids, wide = {}, [], [], [], set(), []
defs = {"knob overlay": overlay_component("KnobOverlay", knob_overlay_data(False), "ff1a1c1c"), "bipolar overlay": overlay_component("KnobOverlay", knob_overlay_data(True), "ff1a1c1c"),
        "menu overlay": overlay_component("MenuOverlay", menu_overlay_data(), "ff1a1c1c")}


def asset(name, make):
    if name not in assets: assets[name] = make()
    return name


def frame_of(name, frames, v):
    im = assets[name]
    h = im.height // frames
    f = min(frames - 1, max(0, int(round(v * (frames - 1)))))
    return im.crop((0, f * h, im.width, (f + 1) * h))


def film(file, frames): return Obj([("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", file), ("numFrames", frames), ("handleName", "Data")])


def picture(name, file, frames, i, x, y):
    im = assets[file]
    kids.append(entry(name, "Image", film(file, frames), rect(x, y, im.width, im.height // frames), "No", "Show", "Always", remap=[("Data", handle(i))]))
    fg.alpha_composite(frame_of(file, frames, norm(i)), (int(x), int(y)))


def label(size):
    return obj(("version", 1), ("textStyle", obj(("version", 1), ("font", obj(("version", 1), ("name", "Titillium Web"), ("style", "SemiBold"), ("height", float(size)))),
               ("colour", INK), ("justification", "left verticallyCentred"), ("case", "Original"))), ("type", "Value"), ("handleName", "Data"))


def focus(w, h):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "12ff9e2c"), ("outlineColour", "ffc05a00"), ("backgroundInset", 1.0), ("outlineThickness", 2.0)),
                 rect(0, 0, w, h), "No", "Show", "WhenFocussed")


plates = {}


def bake(page, k):
    f = CHASSIS / ("plate_%s_%d.png" % (G.slug(page), k))
    if f not in plates: plates[f] = Image.open(f).convert("RGBA")
    return plates[f]


def ground(page):
    """The page without the levers' moving shadows: the lightest of its bakes at every point."""
    out, k = bake(page, 0), 1
    while (CHASSIS / ("plate_%s_%d.png" % (G.slug(page), k))).exists():
        out, k = ImageChops.lighter(out, bake(page, k)), k + 1
    return out


def melted(page, k, box):
    """A switch cut from one bake; its edges melt into the ground, so a long shadow fades out instead of ending in a line."""
    w, h, e = box[2] - box[0], box[3] - box[1], 14
    mask = Image.new("L", (w, h))
    for d in range(e): ImageDraw.Draw(mask).rectangle((d // 4, d // 4, w - 1 - d, h - 1 - d), fill=int(255 * d / (e - 1)))
    return Image.composite(bake(page, k).crop(box), ground(page).crop(box), mask)


def lever(page, i, at, n):
    """A switch in all its places, cut from the bakes. Returns the picture's name, its size and its corner."""
    x, y = int(at[0]), int(at[1])
    box = (x - 27, y - 44, x + 46, y + 56) if at != G.LATCH else (x - 22, y - 31, x + 24, y + 17)
    name = asset("lever_%s_%s.png" % (G.slug(page), G.pid(i)), lambda: art.strip([melted(page, k, box) for k in range(n)]))
    return name, box


def clear(): return asset("hit_area.png", lambda: Image.new("RGBA", (8, 8)))


def cell(page, i, q, at, k, tx):
    """One control with its live value; the whole cell selects its Q-Link column."""
    x0, y0, x1, y1 = [int(v) for v in q]
    w, h = x1 - x0, y1 - y0
    n = G.positions(i)
    p = panel.params[i]
    over = "menu overlay" if p[6] == "choice" else "bipolar overlay" if p[3] < 0 and p[5] in ("ct", "st") and -p[3] == p[4] else "knob overlay"
    acts = [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", over), action("Enter Pressed", "Show Overlay", "Data", over)]
    parts = [focus(w, h)]
    if n:
        file, b = lever(page, i, at, n)
        parts.append(entry("lever", "Image", film(file, n), rect(b[0] - x0, b[1] - y0, b[2] - b[0], b[3] - b[1]), "No", "Show", "Always"))
        fg.alpha_composite(frame_of(file, n, norm(i)), b[:2])
    else:
        file, box, frames = {"dial": ("dial.png", art.DIAL_BOX, art.FRAMES), "star": ("star.png", art.STAR_BOX, art.FRAMES), "pointer": ("pointer.png", 132, 61)}[k]
        asset(file, {"dial": art.dial, "star": art.star, "pointer": lambda: Image.open(CHASSIS / "pointer.png").convert("RGBA")}[k])
        kx, ky = at[0] - box / 2, at[1] - box / 2
        parts.append(entry("knob", "Knob", knob_filmstrip_data(file, frames), rect(kx - x0, ky - y0, box, box), "No", "Show", "Always"))
        fg.alpha_composite(frame_of(file, frames, norm(i)), (int(kx), int(ky)))
    vx, vy, vw, vh = int(tx[0]), int(tx[1]) + 19, int(tx[2] - tx[0]), 34
    parts.append(entry("value", "Label", label(VALUE), rect(vx - x0, vy - y0, vw, vh), "No", "Show", "Always"))
    if n == 2:
        parts.append(entry("tap", "Button", button_data(clear(), clear(), 1, 1), rect(at[0] - x0 - 50, 6, 100, h - 12), "No", "Show", "Always"))
    if n == 3:
        z = (h - 4) / 3.0
        for s in range(3): parts.append(entry("tap %d" % s, "Button", button_data(clear(), clear(), 2 - s, 3), rect(at[0] - x0 - 50, 2 + z * s, 100, z), "No", "Show", "Always"))
    key = "%s cell" % P[i]["name"]
    if key in defs: key += " " + page.lower()
    defs[key] = comp(acts, parts, "00000000")
    kids.append(entry(P[i]["name"], key, obj(("version", 1), ("handleName", "Data")), rect(x0, y0, w, h), "Yes", "Hide", "Always", remap=[("Data", handle(i))]))
    touch.append((len(tabs), P[i]["name"], x0, y0, w, h))
    placed_ids.add(i)
    f = art.font(int(round(VALUE * .72)))
    s = SHOW_TEXT.get(i, P[i]["display"])
    for t in [s] + list(p[7] or []):
        if f.getlength(t) > vw: wide.append((P[i]["name"], t))
    ImageDraw.Draw(fg).text((vx, vy + vh / 2), s, font=f, fill=art.INK, anchor="lm")


def tap(i, k, n, box):
    kids.append(entry("%s %d" % (P[i]["name"], k), "Button", button_data(clear(), clear(), k, n), rect(box[0], box[1], box[2] - box[0], box[3] - box[1]), "No", "Show", "Always", remap=[("Data", handle(i))]))
    touch.append((len(tabs), "%s %d" % (P[i]["name"], k), box[0], box[1], box[2] - box[0], box[3] - box[1]))


def first_page(page):
    """The switches between the columns, the light on the lines and plates, and last the plates' own touch pads."""
    at_of = {G.pid(i): at for _, i, _, at, _, _ in G.cells(page)}
    for i, at, n, box in G.extras(page):
        file, b = lever(page, i, at, n)
        picture(P[i]["name"] + " lever", file, n, i, *b[:2])
        if G.pid(i).startswith("src"):
            path = panel_paint.flow_path(i, at, at_of["mod" + G.pid(i)[3:]])
            fb = (int(path[2][0]) - 7, int(path[0][1]) - 6, int(path[0][0]) + 13, int(path[1][1]) + 13)
            f2 = asset("flow.png", lambda: art.flow([(x, y) for x, y in path], fb))        # the same line in all four boxes
            picture("flow " + G.pid(i)[3:], f2, panel.FLOWS, ID["flow" + G.pid(i)[3:]], fb[0], fb[1])
        if n == 2: tap(i, 1, 1, box)
        else:
            z = (box[3] - box[1]) // 3
            for s in range(3): tap(i, 2 - s, 3, (box[0], box[1] + z * s, box[2], box[1] + z * (s + 1)))
    w, h = art.GLOW_BOX
    for k, x in enumerate(G.PLATE_X):
        picture("glow %d" % (k + 1), asset("glow.png", art.glow), panel.GLOWS, ID["glow%d" % (k + 1)], round(x - w / 2), G.PLATE_Y - 1)
    lamps(page)
    for k, x in enumerate(G.PLATE_X):
        x0, y0, up = round(x - 76), G.PLATE_Y + 1, "ResetOnGestureEnd/"
        kids.append(entry("Plate %d" % (k + 1), "XYPad", obj(("version", 1), ("xPositionHandle", up + handle(ID["x%d" % (k + 1)])), ("yPositionHandle", up + handle(ID["y%d" % (k + 1)])), ("image", clear())),
                          rect(x0, y0, 152, G.H - y0), "No", "Show", "Always"))
        touch.append((len(tabs), "Plate %d" % (k + 1), x0, y0, 152, G.H - y0))


def lamps(page):
    for id, (x, y) in G.LAMPS.get(page, []):
        picture(id, asset(id + ".png", lambda: art.lamp(art.AMBER if id != "lampb" else art.GREEN)), panel.LAMPS, ID[id], x - 24, y - 24)


def qmap(groups):
    q = {13 + c - 4 * r: v for c, col in enumerate(groups) for r, v in enumerate(col)}
    return Obj(("Q-Link %d" % n, q.get(n, -1)) for n in range(1, 17))


for num, page in enumerate(G.PAGES):
    bg = ground(page).copy()
    assert bg.size == (G.W, G.H)
    fg = Image.new("RGBA", bg.size)
    kids = []
    groups, boxes = [[] for _ in panel.pages[page]], []
    span = [None] * len(groups)
    if page != "ORPHEUZ": lamps(page)                                      # before the controls: a picture on top would take their taps
    for c, i, q, at, k, tx in G.cells(page):
        cell(page, i, q, at, k, tx)
        groups[c].append(i)
        a = span[c] or q
        span[c] = (min(a[0], q[0]), min(a[1], q[1]), max(a[2], q[2]), max(a[3], q[3]))
    boxes = [rect(a[0] - 2, a[1] - 2, a[2] - a[0] + 4, a[3] - a[1] + 4) for a in span]
    if page == "ORPHEUZ": first_page(page)
    if page in G.RINGS:
        for v in range(8):
            x, y = G.ring_at(v)
            picture("ring %d" % (v + 1), asset("ring.png", art.ring_glow), panel.GLOWS, ID["glow%d" % (v + 1)], round(x - 32), round(y - 33))
    _, key, sub = panel.TABS[num]
    file = "page_%d.png" % num
    assets[file] = bg.convert("RGB")
    tabs.append(obj(("version", 1), ("tabName", page), ("fnKeyIndex", key), ("fnKeySubIndex", sub), ("componentDefinition", comp([], kids, "ffeae7de", bg_image=file)), ("qlinkBoundsData", boxes)))
    links.append(obj(("Tab", key + 1), ("SubTab", sub + 1), ("Bank Direction", "Column"), ("Q-Links", qmap(groups))))
    im = bg.copy(); im.alpha_composite(fg)
    im.convert("RGB").save(args.preview / ("%d-%s.png" % (num + 1, page)))
    if page == "INPUT": program_mode = groups
    d = ImageDraw.Draw(im)
    for b in boxes:
        x, y, w, h = map(int, b.split())
        d.rounded_rectangle((x, y, x + w, y + h), 6, outline=(210, 60, 30), width=2)
    im.convert("RGB").save(args.preview / ("%d-%s (Q-Link frames).png" % (num + 1, page)))

# ---- checks ---------------------------------------------------------------------------------------------------
for a in range(len(touch)):
    for b in range(a + 1, len(touch)):
        ta, na, ax, ay, aw, ah = touch[a]; tb, nb, bx, by, bw, bh = touch[b]
        if ta == tb and ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah: sys.exit("touch areas overlap on page %d: %s / %s" % (ta + 1, na, nb))
        if ta == tb and min(aw, ah) < 48: sys.exit("too small to touch: %s" % na)
assert not wide, "values too wide for their place: %s" % sorted(set(wide))
missing = [p[1] for i, p in enumerate(panel.params[:panel.SOUND]) if i not in placed_ids]
assert not missing, "not on any page: %s" % missing

total = 0
for name, im in assets.items():
    im.save(args.out / name, optimize=True)
    if not name.startswith("page_"): total += im.width * im.height * 4
print("skin: %d images, film strips and pictures unpack to %.1f MB (pages %.1f MB)" % (len(assets), total / 1e6, len(tabs) * G.W * G.H * 4 / 1e6))
strings = [obj(("key", handle(p["index"])), ("value", p["choices"])) for p in P if p["choices"] and panel.params[p["index"]][6] == "choice"]
info = obj(("version", 1), ("type", "CompleteDescription"))
tui = obj(("version", 1), ("componentDefinitions", obj(("version", 2), ("importFiles", []), ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs.items()]))),
          ("replacementStrings", strings), ("info", info), ("tabs", tabs))
q = obj(("version", 4), ("info", info), ("Screen Mode Q-Links", obj(("version", 4), ("map", links))), ("Program Mode Q-Links", qmap(program_mode)))
for fn, data in (("TUI", obj(("pageData", tui))), ("Q-Links", q)):
    (args.out / (fn + ".json")).write_text(dump_json(data) + "\n", encoding="utf8")
