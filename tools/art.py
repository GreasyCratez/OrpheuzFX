"""Orpheuz artwork that is not part of the rendered panel, drawn from code (Pillow + NumPy): the turning scale of the big dials, the white
line of the small knobs, the light round the contacts and along the routing lines, the two lamps, and the Sounds mode tile's background."""
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import letters
import panel
import panel_geom as G

HERE = Path(__file__).resolve().parent
INK = (24, 22, 23)
AMBER = (255, 158, 44)
GREEN = (120, 236, 92)
FRAMES = 101
DIAL_BOX, STAR_BOX, GLOW_BOX = 112, 84, (150, 142)


@lru_cache(None)
def font(size):
    return ImageFont.truetype(str(HERE / "fonts" / "TitilliumWeb-SemiBold.ttf"), size)


def strip(frames):
    w, h = frames[0].size
    im = Image.new("RGBA", (w, h * len(frames)))
    for i, f in enumerate(frames): im.paste(f, (0, i * h))
    return im


def _turn(box, draw, s=5):
    """101 pictures; draw(at, d, s) where at(r, z, a) is the picture place of a point r pixels out, z pixels up, at angle a on the turned knob."""
    out, c = [], box * s / 2.0
    for f in range(FRAMES):
        t = math.radians(-G.SWEEP / 2 + G.SWEEP * f / (FRAMES - 1))
        im = Image.new("RGBA", (box * s, box * s), INK + (0,))
        def at(r, z, a, off=0.0):
            b = a + t
            x, y = r * math.sin(b) + off * math.cos(b), r * math.cos(b) - off * math.sin(b)
            return c + x * s, c - (y * G.CT + z * G.ST) * s
        im = draw(at, im, s) or im
        out.append(im.resize((box, box), Image.LANCZOS))
    return strip(out)


def dial():
    """The engraved scale on the skirt (fifty marks, ten numbers) and the dot on the spun centre."""
    R = G.DIAL * G.PPU
    def z(r): return 15.5 + (r / R - 0.62) / (0.985 - 0.62) * (7.8 - 15.5)
    def draw(at, im, s):
        d = ImageDraw.Draw(im)
        for k in range(50):
            a, big = k * math.tau / 50, k % 5 == 0
            r0, r1 = (0.83 if big else 0.90) * R, 0.985 * R
            letters.stroke(d, [at(r0, z(r0), a), at(r1, z(r1), a)], (1.5 if big else 0.9) * s, INK + (235 if big else 190,))
        for n in range(10):
            a = n * math.tau / 10
            for t in letters.G[str(n)]:
                u = 1.02
                w = letters.WIDE.get(str(n), 5)
                pts = [at(0.745 * R - (py - 3) * u, z(0.745 * R), a, (px - w / 2) * u) for px, py in letters._path(t)]
                letters.stroke(d, pts, 1.15 * s, INK + (240,))
        hide = Image.new("L", im.size, 0)                                  # what the grip hides from the camera
        h = ImageDraw.Draw(hide)
        for zz, r in ((14, .59), (24, .585), (33, .58), (40, .575), (43, .55)):
            (x, y), rr = at(0, zz, 0), r * R * s + s * 0.6
            h.ellipse((x - rr, y - rr * G.CT, x + rr, y + rr * G.CT), fill=255)
        im.paste(INK + (0,), (0, 0), hide)
        x, y = at(0.335 * R, 45, 0)
        d.ellipse((x - 2.7 * s, y - 2.7 * s, x + 2.7 * s, y + 2.7 * s), fill=INK + (255,))
        d.arc((x - 2.9 * s, y - 2.9 * s, x + 2.9 * s, y + 2.9 * s), 20, 160, fill=(255, 255, 255, 150), width=int(.7 * s))
        return im
    return _turn(DIAL_BOX, draw)


def star():
    """The white line from the grey cap to the knob's edge, and down its side."""
    R = G.STAR * G.PPU
    def draw(at, im, s):
        d = ImageDraw.Draw(im)
        letters.stroke(d, [at(0.70 * R, 31.2, 0), at(0.90 * R, 31.2, 0)], 3.7 * s, (248, 247, 242, 255))
        letters.stroke(d, [at(0.90 * R, 31.2, 0), at(0.955 * R, 28, 0)], 3.7 * s, (225, 223, 216, 255))
    return _turn(STAR_BOX, draw)


def _light(size, shapes, col, blur, core):
    """A soft glow of `shapes` (an "L" picture 3x as large) with a bright core."""
    a = np.asarray(shapes.filter(ImageFilter.GaussianBlur(blur * 3)).resize(size, Image.LANCZOS)).astype(np.float32) / 255
    b = np.asarray(shapes.filter(ImageFilter.GaussianBlur(core * 3)).resize(size, Image.LANCZOS)).astype(np.float32) / 255
    al = np.clip(1.5 * a + 0.75 * b, 0, 1)
    mix = np.clip(b, 0, 1)[..., None] * 0.62
    rgb = np.array(col, np.float32) * (1 - mix) + np.array((255, 244, 214), np.float32) * mix
    return rgb, al


def _levels(rgb, al, frames, gamma=1.0, top=1.0):
    out = []
    for f in range(frames):
        k = (f / (frames - 1.0)) ** gamma * top
        out.append(Image.fromarray(np.dstack([rgb, al * k * 255]).clip(0, 255).astype(np.uint8), "RGBA"))
    return strip(out)


def glow():
    """A sounding plate: warm light comes out round the two contacts and lies on the black plate."""
    w, h = GLOW_BOX
    im = Image.new("L", (w * 3, h * 3))
    d = ImageDraw.Draw(im)
    top = G.PLATE_Y - 1
    for y in G.CONTACT:
        r = 29.5
        yy = y - 1 - top
        d.ellipse(((w / 2 - r) * 3, (yy - r) * 3, (w / 2 + r) * 3, (yy + r) * 3), outline=255, width=9)
    rgb, al = _light((w, h), im, AMBER, 6.5, 0.8)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for y in G.CONTACT:                                                    # the steel itself stays steel, only its edge catches the light
        dist = np.hypot(xx - w / 2 + .5, yy - (y - 3 - top))
        al *= np.clip(0.30 + (dist - 17) / 12, 0.22, 1)
    ax = np.clip((G.PLATE_W / 2 - 1 - np.abs(xx - w / 2 + .5)) / 3, 0, 1) * np.clip((G.PLATE_B - 2 - top - yy) / 3, 0, 1)
    return _levels(rgb, al * ax, panel.GLOWS, 0.9)


def ring_glow():
    im = Image.new("L", (64 * 3, 64 * 3))
    ImageDraw.Draw(im).ellipse((13 * 3, 12 * 3, 51 * 3, 50 * 3), outline=255, width=8)
    rgb, al = _light((64, 64), im, AMBER, 4, 0.8)
    return _levels(rgb, al, panel.GLOWS, 0.9)


def flow(path, box):
    """The routing line itself lights up as far as the pair is bent: a warm core in the black line and a soft edge on the panel."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    out = []
    dense = []
    for a, b in zip(path, path[1:]):
        n = max(1, int(math.dist(a, b)))
        dense += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    for f in range(panel.FLOWS):
        k = f / (panel.FLOWS - 1.0)
        im = Image.new("L", (w * 3, h * 3))
        if f:
            pts = [((x - x0) * 3, (y - y0) * 3) for x, y in dense]
            letters.stroke(ImageDraw.Draw(im), pts, (2.2 + 1.6 * k) * 3, 255)
        rgb, al = _light((w, h), im, (255, 122, 0), 3.4, 0.35)
        out.append(Image.fromarray(np.dstack([rgb, np.clip(al * (0.45 + 0.55 * k) * 1.25, 0, 1) * 255]).clip(0, 255).astype(np.uint8), "RGBA"))
    return strip(out)


def lamp(col):
    im = Image.new("L", (48 * 3, 48 * 3))
    ImageDraw.Draw(im).ellipse((15.5 * 3, 13.0 * 3, 32.5 * 3, 30.0 * 3), fill=255)
    rgb, al = _light((48, 48), im, col, 5.0, 1.3)
    al = np.clip(al * 1.15, 0, 1)
    return _levels(rgb, al, panel.LAMPS, 0.8)


def tile_art(page, w=810, h=330):
    """The Sounds mode tile: the black plate with its steel contacts, some alight, under a strip of the white panel; the name goes on the black."""
    im = Image.new("RGB", (w, h), (17, 17, 17))
    top = page.crop((330, 60, 330 + 6, 60 + 6)).resize((w, 54), Image.LANCZOS)
    im.paste(top, (0, 0))
    ImageDraw.Draw(im).rectangle((0, 50, w, 54), fill=(120, 116, 106))
    size, r = 150, 31
    y = G.CONTACT[1] - 1
    for n, k in enumerate((0, 1, 5, 3, 2, 7)):
        x = int(round(G.PLATE_X[k]))
        c = page.crop((x - r, y - r + 1, x + r, y + r + 1)).resize((size, size), Image.LANCZOS)
        mask = Image.new("L", (size * 3, size * 3))
        ImageDraw.Draw(mask).ellipse((6, 6, size * 3 - 6, size * 3 - 6), fill=255)
        im.paste(c, (int(w * (n + .5) / 6 - size / 2), h - 98), mask.resize((size, size), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2)))
    return im
