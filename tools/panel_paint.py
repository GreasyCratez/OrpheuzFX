"""panel_paint.py - the print on Orpheuz FX's panel, one picture per page, drawn from code (Pillow only).

    python tools/panel_paint.py          writes tools/chassis/print_<page>.png (3 x screen pixels)

Fine black ink on creamy white: rounded section boxes that share their lines, black title tabs, rays with ball ends round the small
knobs, thin routing lines with arrows, and the lettering of tools/letters.py. The only maker's mark is our own.
"""
import math
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gc_mark  # noqa: E402
import letters  # noqa: E402
import panel  # noqa: E402
import panel_geom as G  # noqa: E402

S = 3
PANEL = (236, 232, 221)
INK = (13, 12, 12)
PAPER = (240, 238, 231)
LINE = 1.7
CAP = 13.5
OUT = os.path.join(HERE, "chassis")


def word(d, x, y, s, cap=CAP, fill=INK, anchor="l", **kw): return letters.text(d, x, y, s, cap, fill, S, anchor, **kw)


def line(d, pts, r=9, w=LINE, fill=INK):
    """A routing line with rounded bends."""
    out = []
    for i, p in enumerate(pts):
        if i in (0, len(pts) - 1): out.append(p); continue
        a, b = pts[i - 1], pts[i + 1]
        la, lb = math.dist(a, p), math.dist(b, p)
        q = min(r, la / 2, lb / 2)
        s, e = [[p[k] + (v[k] - p[k]) * q / l for k in (0, 1)] for v, l in ((a, la), (b, lb))]
        out += [tuple((1 - t) ** 2 * s[k] + 2 * t * (1 - t) * p[k] + t * t * e[k] for k in (0, 1)) for t in [n / 10 for n in range(11)]]
    letters.stroke(d, [(x * S, y * S) for x, y in out], w * S, fill)
    return out


def head(d, x, y, way, n=6.5, fill=INK):
    """An arrow head with its tip at x, y."""
    dx, dy = {"l": (-1, 0), "r": (1, 0), "u": (0, -1), "d": (0, 1)}[way]
    b = (x - dx * n * 1.7, y - dy * n * 1.7)
    d.polygon([(x * S, y * S), ((b[0] - dy * n * .8) * S, (b[1] - dx * n * .8) * S), ((b[0] + dy * n * .8) * S, (b[1] + dx * n * .8) * S)], fill=fill)


def star(d, at, rays=7):
    x, y = at
    for k in range(rays):
        a = math.radians(-G.SWEEP / 2 + G.SWEEP * k / (rays - 1))
        dx, dy = math.sin(a), -math.cos(a)
        letters.stroke(d, [((x + dx * 34) * S, (y + dy * 34) * S), ((x + dx * G.STAR_OUT) * S, (y + dy * G.STAR_OUT) * S)], 1.9 * S, INK)
        q = 2.9
        d.ellipse(((x + dx * G.STAR_OUT - q) * S, (y + dy * G.STAR_OUT - q) * S, (x + dx * G.STAR_OUT + q) * S, (y + dy * G.STAR_OUT + q) * S), fill=INK)


def box(d, x0, y0, x1, y1, r=11):
    d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), r * S, outline=INK, width=int(LINE * S))


def tab(d, x0, x1, y, s, h=29):
    d.rounded_rectangle((x0 * S, y * S, x1 * S, (y + h) * S), 8 * S, fill=INK)
    d.rectangle((x0 * S, y * S, x1 * S, (y + 10) * S), fill=INK)
    word(d, (x0 + x1) / 2, y + h / 2 + 0.5, s, 14.5, PAPER, "m", weight=1.15)


def wave(d, x, y, square):
    a, h = 7, 5.5
    pts = [(-a * 1.5, h), (-a * .5, h), (-a * .5, -h), (a * .5, -h), (a * .5, h), (a * 1.5, h), (a * 1.5, -h)] if square else [(-a * 1.6, h), (-a * .8, -h), (0, h), (a * .8, -h), (a * 1.6, h)]
    letters.stroke(d, [((x + p) * S, (y + q) * S) for p, q in pts], 1.9 * S, INK)


def header(d, im, page):
    gc_mark.stamp(im, 16 * S, 6 * S, 118 * S, INK)
    w = word(d, 1264, G.HEADER_Y, "ORPHEUZ FX", 24, anchor="r", weight=0.78)
    word(d, 1264 - w - 18, G.HEADER_Y + 5.5, "PLAYS WHAT IT HEARS", 12.5, anchor="r")


def words(d, i, at):
    """What stands above and below a switch."""
    id = G.pid(i)
    up, down = G.WORDS.get(id, ("", ""))
    if id in G.UP: up, down = G.UP[id], "LFO CV"
    x, y = at
    for s, yy in ((up, y - 52), (down, y + 40)):
        if s.startswith("~"): wave(d, x, yy, s == "~sq")
        elif s: word(d, x, yy, s, 12.5, anchor="m")
    if id == "ring":
        for k, (a, b) in enumerate((("34", "56"), ("78", "12"))):
            yy = y - 62 + 17 * k
            word(d, x - 14, yy, a, 12.5, anchor="r"); word(d, x + 14, yy, b, 12.5)
            line(d, [(x - 8, yy), (x + 2, yy)]); head(d, x + 8.5, yy, "r", 5)


def page_print(page):
    im = Image.new("RGB", (G.W * S, G.H * S), PANEL)
    d = ImageDraw.Draw(im)
    header(d, im, page)
    X = G.X
    cells = {G.pid(i): (at, k) for _, i, _, at, k, _ in G.cells(page)}
    if page == "ORPHEUZ":
        for c in range(4): box(d, X[c], 49, X[c + 1], G.PLATE_Y - 1)
        word(d, G.LATCH[0] - 28, G.HEADER_Y, "LATCH", 13, anchor="r")
        for i, at, n, _ in G.extras(page):
            id = G.pid(i)
            if id == "latch": continue
            words(d, i, at)
            if id.startswith("src"):                                      # the switch decides what reaches MOD
                (mx, my), _ = cells["mod" + id[3:]]
                line(d, flow_path(i, at, (mx, my)))
                head(d, mx + G.STAR_OUT + 15, my, "l")
        for k, x in enumerate(G.PLATE_X):                                  # the plates are print too; the contacts stand on them
            w = G.PLATE_W / 2
            d.rounded_rectangle(((x - w) * S, G.PLATE_Y * S, (x + w) * S, G.PLATE_B * S), 13 * S, fill=INK)
            d.rectangle(((x - w) * S, (G.PLATE_Y - 1) * S, (x + w) * S, (G.PLATE_Y + 16) * S), fill=INK)
            word(d, x, G.PLATE_Y + 11.5, str(k + 1), 14, PAPER, "m", weight=1.2)
    elif page == "GROUPS":
        for c, p in ((0, "12"), (0, "34"), (2, "56"), (2, "78")):          # from every source switch to its MOD, over the edge of this cut
            (x, y), _ = cells["src" + p]
            first = p in ("12", "56")
            lx = X[c] + (290 if first else 266)
            line(d, [(x + 25, y), (lx, y), (lx, 603)])
            head(d, lx, 613, "d")
        for c in (0, 2):
            word(d, X[c] + 254, 603, "MOD", 12.5, anchor="r")
        for c in (1, 2, 3):
            line(d, [(X[c], 56), (X[c], 612)], w=1.2)
    else:
        boxes = [(0, 1), (1, 3), (3, 4)] if page == "SPACE" else [(0, 1), (1, 2), (2, 3), (3, 4)]
        titles = ["HYPER LFO", "MOD DELAY", "DISTORTION"] if page == "SPACE" else [t for t, _ in panel.pages[page]] + ["HEARS" if page == "INPUT" else "THE RING"]
        for (a, b), t in zip(boxes, titles):
            box(d, X[a], 47, X[b], 591)
            w = letters.width(t, 14.5) + 34
            left = X[a] if a == 0 else X[b] - w if b == 4 else (X[a] + X[b] - w) / 2
            tab(d, left, left + w, 590, t)
    if page == "SPACE":
        def side(k, dx): return cells[k][0][0] + dx, cells[k][0][1]
        r = G.POINT * G.PPU + 5
        bx, by = side("freqb", r); lx, ly = side("link", 25); ax, ay = side("freqa", r)
        line(d, [(bx, by), (X[0] + 280, by), (X[0] + 280, ly - 9), (lx + 6, ly - 9)]); head(d, lx, ly - 9, "l")        # B, through LINK, bends A
        line(d, [(lx, ly + 9), (X[0] + 300, ly + 9), (X[0] + 300, ay), (ax + 6, ay)]); head(d, ax, ay, "l")
        for m, t in (("dmod1", "time1"), ("dmod2", "time2")):
            y = cells[m][0][1]
            line(d, [(X[2] + 8, y), (cells[t][0][0] + r + 6, y)]); head(d, cells[t][0][0] + r, y, "l")
        sx, sy = side("self", 25); mx, m1 = side("dmod1", r); _, m2 = side("dmod2", r)
        line(d, [(sx, sy), (X[2] + 292, sy), (X[2] + 292, m1), (mx + 6, m1)]); head(d, mx, m1, "l")
        line(d, [(X[2] + 292, m2), (mx + 6, m2)]); head(d, mx, m2, "l")
        wx, wy = side("wave", 25)
        line(d, [(wx, wy), (X[2] + 280, wy), (X[2] + 280, sy + 40), (wx + 8, sy + 40)]); head(d, wx + 2, sy + 40, "l")
        word(d, X[3] + 16, 515, "OUTPUT")
    if page in G.RINGS: the_ring(d)
    if page == "EXTRA": the_loops(d)
    if page == "INPUT": the_way(d)
    for _, i, (x0, y0, x1, y1), at, k, (tx, ty, _, _) in G.cells(page):
        id = G.pid(i)
        if k == "star": star(d, at)
        if k == "toggle": words(d, i, at)
        w = word(d, tx, ty + 9, G.NAMES[id])
        if id in G.SUB: word(d, tx + w + 10, ty + 9, G.SUB[id], CAP)
    return im


def flow_path(i, at, mod):
    """From a source switch down and across into its MOD knob."""
    return [(at[0], at[1] + 51), (at[0], mod[1]), (mod[0] + G.STAR_OUT + 21, mod[1])]


def the_ring(d):
    """The eight voices as one loop."""
    x, y, r = G.RING
    d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), outline=INK, width=int(LINE * S))
    for v in range(8):
        cx, cy = G.ring_at(v)
        d.ellipse(((cx - 23) * S, (cy - 23) * S, (cx + 23) * S, (cy + 23) * S), fill=INK)
        ix, iy = x + (cx - x) * .60, y + (cy - y) * .60
        word(d, ix, iy, str(v + 1), 13, anchor="m")


def the_way(d):
    """INPUT: the two lamps, and the three ways the sound takes: past the machine, into the voices, straight to the delay."""
    (ax, ay), (bx, by) = [at for _, at in G.LAMPS["INPUT"]]
    word(d, ax, ay - 34, "IN", 12.5, anchor="m"); word(d, bx, by - 34, "OUT", 12.5, anchor="m")
    line(d, [(ax + 20, ay), (bx - 27, ay)]); head(d, bx - 20, ay, "r", 5)
    word(d, (ax + bx) / 2, ay - 14, "CLEAN", 12.5, anchor="m")
    vx, sx, y, y2 = 1080, 1142, 492, 548
    word(d, vx, y, "VOICES", 12.5, anchor="m"); word(d, sx, y2, "SPACE", 12.5, anchor="m")
    line(d, [(ax, ay + 22), (ax, y2), (sx - 44, y2)]); head(d, sx - 38, y2, "r", 5)
    line(d, [(ax, y), (vx - 48, y)]); head(d, vx - 41, y, "r", 5)
    line(d, [(vx + 41, y), (sx, y), (sx, y2 - 20)]); head(d, sx, y2 - 12, "d", 5)
    line(d, [(sx + 38, y2), (bx, y2), (bx, by + 28)]); head(d, bx, by + 21, "u", 5)


def the_loops(d):
    """EXTRA: which pair bends which."""
    x = G.RING[0]
    word(d, x, 402, "TWO LOOPS", 12.5, anchor="m")
    word(d, x, 500, "ONE RING", 12.5, anchor="m")
    def loop(y, items):
        w = 54
        for n, s in enumerate(items):
            cx = x + (n - (len(items) - 1) / 2) * w
            word(d, cx, y, s, 12.5, anchor="m")
        return [x + (n - (len(items) - 1) / 2) * w for n in range(len(items))]
    q = loop(434, ["12", "34", "56", "78"])
    for a, b in ((0, 1), (2, 3)):
        line(d, [(q[a] + 16, 431), (q[b] - 22, 431)]); head(d, q[b] - 16, 431, "r", 5)
        line(d, [(q[b], 446), (q[b], 458), (q[a], 458), (q[a], 452)]); head(d, q[a], 445, "u", 5)
    q = loop(532, ["12", "34", "56", "78"])
    for a in range(3):
        line(d, [(q[a] + 16, 532), (q[a + 1] - 22, 532)]); head(d, q[a + 1] - 16, 532, "r", 5)
    line(d, [(q[3], 544), (q[3], 558), (q[0], 558), (q[0], 550)]); head(d, q[0], 543, "u", 5)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for page in G.PAGES:
        page_print(page).save(os.path.join(OUT, "print_%s.png" % G.slug(page)))
    print("print: %d pages" % len(G.PAGES))
