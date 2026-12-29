"""letters.py - Orpheuz's own lettering: thin, wide, square capitals drawn as strokes. Original work, no font file.

Every glyph is a list of strokes on a grid 5 wide and 6 high (0, 0 is the top left). A corner is rounded unless its point ends in "s".
"""
import math

from PIL import Image, ImageDraw

G = {
    "A": ["0,6 0,0 5,0 5,6", "0,3.6s 5,3.6s"], "B": ["0,0s 4.4,0 4.4,2.9s", "0,2.9s 5,2.9 5,6 0,6s", "0,0s 0,6s"], "C": ["5,0s 0,0 0,6 5,6s"],
    "D": ["0,0s 5,0 5,6 0,6s 0,0s"], "E": ["5,0s 0,0 0,6 5,6s", "0,3s 4.4,3s"], "F": ["5,0s 0,0 0,6s", "0,3s 4.4,3s"],
    "G": ["5,0s 0,0 0,6 5,6 5,3s 2.8,3s"], "H": ["0,0s 0,6s", "5,0s 5,6s", "0,3s 5,3s"], "I": ["0,0s 0,6s"], "J": ["5,0s 5,6 0,6 0,4.4s"],
    "K": ["0,0s 0,6s", "0,3s 1.8,3s 5,0s", "1.8,3s 5,6s"], "L": ["0,0s 0,6 5,6s"], "M": ["0,6s 0,0 6,0 6,6s", "3,0s 3,6s"], "N": ["0,6s 0,0 5,0 5,6s"],
    "O": ["2,0s 5,0 5,6 0,6 0,0 2,0s"], "P": ["0,6s 0,0 5,0 5,3.7 0,3.7s"], "Q": ["2,0s 5,0 5,6 0,6 0,0 2,0s", "3.2,4.3s 5.4,6.6s"],
    "R": ["0,6s 0,0 5,0 5,3.4 0,3.4s", "2.6,3.4s 5,6s"], "S": ["5,0s 0,0 0,3 5,3 5,6 0,6s"], "T": ["0,0s 5,0s", "2.5,0s 2.5,6s"], "U": ["0,0s 0,6 5,6 5,0s"],
    "V": ["0,0s 2.5,6s 5,0s"], "W": ["0,0s 0,6 6,6 6,0s", "3,0s 3,6s"], "X": ["0,0s 5,6s", "5,0s 0,6s"], "Y": ["0,0s 0,3 5,3 5,0s", "2.5,3s 2.5,6s"], "Z": ["0,0s 5,0s 0,6s 5,6s"],
    "0": ["2,0s 5,0 5,6 0,6 0,0 2,0s"], "1": ["0,0.9s 1.6,0s 1.6,6s"], "2": ["0,0s 5,0 5,3 0,3 0,6s 5,6s"], "3": ["0,0s 5,0 5,6 0,6s", "1,3s 5,3s"], "4": ["0,0s 0,3.8 5,3.8s", "4,1.6s 4,6s"],
    "5": ["5,0s 0,0s 0,2.7s 5,2.7 5,6 0,6s"], "6": ["4.6,0s 0,0 0,6 5,6 5,2.8 0,2.8s"], "7": ["0,0s 5,0 2,6s"], "8": ["2,0s 5,0 5,6 0,6 0,0 2,0s", "0,3s 5,3s"], "9": ["0.4,6s 5,6 5,0 0,0 0,3.2 5,3.2s"],
    "/": ["0,6.4s 3.4,-0.4s"], "-": ["0.4,3s 3.6,3s"], "+": ["0,3s 4,3s", "2,1s 2,5s"], ".": ["0,5.9s 0.05,5.9s"], ",": ["0.5,5.4s 0,6.8s"], "&": ["5,6s 0.6,1.4 2,0 3.4,1.2 0,4.4 1.6,6 5,3.6s"], "'": ["0,0s 0,1.4s"], ":": ["0,1.8s 0.05,1.8s", "0,5s 0.05,5s"],
}
WIDE = {"I": 0, "1": 1.6, "M": 6, "W": 6, ".": 0.1, "/": 3.4, "-": 4, "+": 4, ",": 0.5, "'": 0, ":": 0.1}


def _path(text, r=1.25):
    pts = [(tuple(map(float, t.rstrip("s").split(","))), t.endswith("s")) for t in text.split()]
    out = []
    for i, (p, sharp) in enumerate(pts):
        if sharp or i in (0, len(pts) - 1):
            out.append(p)
            continue
        a, b = pts[i - 1][0], pts[i + 1][0]
        la, lb = math.dist(a, p), math.dist(b, p)
        q = min(r, la / 2, lb / 2)
        s = [p[k] + (a[k] - p[k]) * q / la for k in (0, 1)]
        e = [p[k] + (b[k] - p[k]) * q / lb for k in (0, 1)]
        for n in range(9):
            t = n / 8.0
            out.append(tuple((1 - t) ** 2 * s[k] + 2 * t * (1 - t) * p[k] + t * t * e[k] for k in (0, 1)))
    return out


def width(s, cap, track=1.75):
    u = cap / 6.0
    return u * (sum(3.2 if c == " " else WIDE.get(c, 5) + track for c in s) - track)


def stroke(d, pts, w, fill):
    d.line(pts, fill=fill, width=max(1, int(round(w))), joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fill)


def text(d, x, y, s, cap, fill, S=3, anchor="l", weight=0.80, track=1.75):
    """Letters `cap` screen pixels high, centred on y. S: pixels of the picture for one screen pixel."""
    w = width(s, cap, track)
    u = cap / 6.0
    x = x - w / 2 if anchor == "m" else x - w if anchor == "r" else x
    for c in s:
        if c == " ":
            x += 3.2 * u
            continue
        for t in G[c]:
            stroke(d, [((x + px * u) * S, (y - cap / 2.0 + py * u) * S) for px, py in _path(t)], weight * u * S, fill)
        x += (WIDE.get(c, 5) + track) * u
    return w


if __name__ == "__main__":
    im = Image.new("RGB", (900, 300), (233, 230, 220))
    d = ImageDraw.Draw(im)
    for k, t in enumerate(("ABCDEFGHIJKLM", "NOPQRSTUVWXYZ", "0123456789 /-+.&'", "ORPHEUZ HOLD PITCH SHARP")):
        text(d, 20, 40 + 70 * k, t, 34, (22, 21, 22), 1)
    im.save("build/tmp/letters.png")
