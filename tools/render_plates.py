"""Orpheuz FX's panel, rendered in Blender 5.x (Cycles). Run it through tools/bake.py (one Blender at a time on this PC).

    python tools/bake.py [--draft] [ORPHEUZ GROUPS ...] [pointer]

Writes tools/chassis/plate_<page>_<k>.png: the page with every switch down (0), in the middle or up (1), up (2); and pointer.png: the
pointer knob in 61 places, cut out clear of the panel. The normal MPC build never runs Blender; the pictures are checked in.

One creamy-white panel, brushed steel contacts, engraved aluminium dials with a spun centre, small black knobs with a grey cap, black
pointer knobs, chrome bat switches. Soft light from the upper left, shadows down to the right. All geometry is original.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import panel_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
WANT = [a for a in ARGS if not a.startswith("--")] or G.PAGES + ["pointer"]
OUT = TOOLS / "chassis"
T = math.radians(G.TILT)
ST, CT, Z = math.sin(T), math.cos(T), G.PANEL_Z
FRAMES, FRAME = 61, 132


def wx(px): return (px - G.W / 2.0) / G.PPU
def wy(py, z=Z): return ((G.H / 2.0 - py) / G.PPU - z * ST) / CT
def srgb(c): return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def setup_scene(w=G.W, h=G.H, samples=200):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 40 if DRAFT else samples
    scene.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            if any(dev.type == backend for dev in prefs.devices):
                for dev in prefs.devices: dev.use = dev.type == backend
                scene.cycles.device = "GPU"
                break
        except (TypeError, RuntimeError):
            continue
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    # Soft daylight for the coat; what the metal and the black knobs mirror is a dim room, so the lamps fan out on the turned steel
    nt = scene.world.node_tree
    bg = nt.nodes["Background"]
    path, mix = nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value, mix.inputs["B"].default_value = (0.42, 0.435, 0.46, 1), (0.13, 0.134, 0.142, 1)
    nt.links.new(path.outputs["Is Glossy Ray"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bg.inputs[0])
    bg.inputs[1].default_value = 1.0
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.03
    return scene


def material(name, color, metal=0.0, rough=0.4, spec=None, aniso=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if spec is not None: p.inputs["Specular IOR Level"].default_value = spec
    if aniso: p.inputs["Anisotropic"].default_value = aniso
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


def panel_material(picture):
    """Powder-coated metal with the print on it; the black print is a little shinier than the coat."""
    m = material("Panel", srgb((234, 231, 222)), 0.0, 0.66, 0.12)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (G.PPU / G.W, G.PPU * CT / G.H, 1)
    mp.inputs["Location"].default_value = (0.5, 0.5 + Z * ST * G.PPU / G.H, 0)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / picture))
    tex.extension, tex.interpolation = "EXTEND", "Cubic"
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 330.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.035
    bump.inputs["Distance"].default_value = 0.01
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def box(name, loc, dims, mat, bevel=0.03, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name, o.dimensions = name, dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(mat)
    if bevel:
        mod = o.modifiers.new("Edge", "BEVEL")
        mod.width, mod.segments = bevel, segments
        o.modifiers.new("Normals", "WEIGHTED_NORMAL").keep_sharp = True
    return o


def lathe(name, x, y, z0, profile, mat, flutes=0, depth=0.0, seg=160):
    """A turned part: (z, radius, how much the flutes cut)."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in [p if len(p) == 3 else (*p, 0) for p in profile]:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            g = 0.5 - 0.5 * math.cos(flutes * a) if flutes else 0.0
            r = rf * (1.0 - depth * kw * g)
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    bm.faces.new(loops[-1])
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons: f.use_smooth = len(f.vertices) == 4
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    o.modifiers.new("Edges", "EDGE_SPLIT").split_angle = math.radians(32)
    return o


class Kit:
    def __init__(self):
        self.black = material("Moulded black", srgb((15, 15, 16)), 0.0, 0.36, 0.5)
        self.gloss = material("Polished black", srgb((9, 9, 10)), 0.0, 0.16, 0.5)
        self.grey = material("Grey cap", srgb((172, 180, 182)), 0.0, 0.42, 0.4)
        self.alu = material("Dial skirt", (0.72, 0.73, 0.74), 1.0, 0.34, None, 0.55)
        self.spun = material("Spun aluminium", (0.78, 0.78, 0.77), 1.0, 0.24, None, 0.90)
        self.steel = material("Contact steel", (0.66, 0.65, 0.63), 1.0, 0.25, None, 0.92)
        self.rim = material("Contact rim", (0.62, 0.62, 0.61), 1.0, 0.22)
        self.chrome = material("Nickel", (0.74, 0.72, 0.67), 1.0, 0.17)
        self.dark = material("Hole", (0.004, 0.004, 0.005), 0.0, 0.7)
        self.white = material("White line", srgb((244, 243, 238)), 0.0, 0.5, 0.2)
        self.lens = material("Lamp", (0.012, 0.010, 0.010), 0.0, 0.10, 0.6)

    def dial(self, px, py):
        x, y, R = wx(px), wy(py), G.DIAL
        lathe("Dial skirt", x, y, Z, [(0.012, 0.97 * R), (0.03, R), (0.065, R), (0.078, 0.985 * R), (0.155, 0.62 * R), (0.158, 0.60 * R), (0.158, 0.3 * R)], self.alu, seg=256)
        lathe("Dial grip", x, y, Z, [(0.14, 0.59 * R, 1), (0.40, 0.575 * R, 1), (0.42, 0.56 * R, .6), (0.43, 0.53 * R, 0), (0.43, 0.3 * R, 0)], self.black, 44, 0.05, 352)
        lathe("Dial centre", x, y, Z, [(0.42, 0.485 * R), (0.442, 0.482 * R), (0.455, 0.462 * R), (0.449, 0.25 * R), (0.447, 0.08 * R), (0.447, 0.01)], self.spun, seg=200)

    def star(self, px, py):
        x, y, R = wx(px), wy(py), G.STAR
        lathe("Knob", x, y, Z, [(0.01, 0.97 * R, 0), (0.02, R, 1), (0.27, 0.955 * R, 1), (0.30, 0.94 * R, .5), (0.315, 0.90 * R, 0), (0.312, 0.60 * R, 0), (0.312, 0.4 * R, 0)], self.black, 30, 0.045, 300)
        lathe("Knob cap", x, y, Z, [(0.30, 0.64 * R), (0.325, 0.64 * R), (0.338, 0.61 * R), (0.340, 0.3 * R), (0.340, 0.01)], self.grey, seg=128)

    def pointer_body(self, px, py, hidden=False):
        """The round part of the pointer knob; hidden: only its shadow is wanted (the turning knob is a film strip)."""
        x, y, R = wx(px), wy(py), G.POINT
        parts = [lathe("Knob foot", x, y, Z, [(0.01, 0.97 * R), (0.03, R), (0.12, R), (0.17, 0.97 * R), (0.235, 0.88 * R), (0.262, 0.74 * R), (0.268, 0.5 * R), (0.268, 0.01)], self.gloss, seg=200)]
        if hidden:
            parts.append(lathe("Bar shadow", x, y, Z, [(0.2, 0.6 * R), (0.46, 0.55 * R), (0.46, 0.01)], self.gloss, seg=64))
            for o in parts: o.visible_camera = False
        return parts

    def pointer_bar(self, px, py):
        x, y, R = wx(px), wy(py), G.POINT
        top = 0.47
        me = bpy.data.meshes.new("Bar")
        wl, wh, l0, l1 = 0.185, 0.125, 1.00 * R, 0.90 * R                    # half widths low and high, half lengths
        v = [(-wl, -l0, .13), (wl, -l0, .13), (wl, l0, .13), (-wl, l0, .13), (-wh, -l1, top), (wh, -l1, top), (wh, l1, top), (-wh, l1, top)]
        me.from_pydata(v, [], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        bar = bpy.data.objects.new("Bar", me)
        bpy.context.scene.collection.objects.link(bar)
        me.materials.append(self.black)
        mod = bar.modifiers.new("Edge", "BEVEL")
        mod.width, mod.segments = 0.035, 5
        for f in me.polygons: f.use_smooth = True
        bar.modifiers.new("Normals", "WEIGHTED_NORMAL").keep_sharp = True
        bar.location = (x, y, Z)
        parts = [bar]
        for sx in (-1, 1):                                                  # the worn-white edges of the bar
            parts.append(box("Edge line", (x + sx * 0.108, y, Z + top + 0.0005), (0.011, 1.62 * R, 0.004), self.white, 0))
        parts.append(box("Pointer", (x, y + 0.50 * R, Z + top + 0.001), (0.034, 0.70 * R, 0.006), self.white, 0))
        return parts

    def toggle(self, px, py, lean, k=1.0):
        """A bat switch: a nut, a bush and the lever, leaning up (1), down (-1) or straight out (0)."""
        x, y = wx(px), wy(py)
        before = set(bpy.data.objects)
        lathe("Washer", x, y, Z, [(0.0, 0.225), (0.016, 0.225), (0.022, 0.215), (0.022, 0.1)], self.chrome, seg=96)
        nut = lathe("Nut", x, y, Z, [(0.02, 0.192), (0.075, 0.192), (0.092, 0.176), (0.092, 0.10)], self.chrome, seg=6)
        nut.rotation_euler = (0, 0, math.radians(12))
        lathe("Bush", x, y, Z, [(0.08, 0.135), (0.165, 0.135), (0.180, 0.122), (0.180, 0.088), (0.150, 0.080)], self.chrome, seg=72)
        lathe("Hole", x, y, Z, [(0.14, 0.09), (0.158, 0.09), (0.158, 0.01)], self.dark, seg=48)
        bat = lathe("Lever", x, y, Z + 0.10, [(0, 0.036), (0.10, 0.042), (0.20, 0.066), (0.28, 0.074), (0.335, 0.066), (0.362, 0.042), (0.370, 0.01)], self.chrome, seg=64)
        bat.rotation_euler = (math.radians(-29 * lean), 0, 0)
        for o in set(bpy.data.objects) - before:                            # LATCH is a smaller one
            o.scale = (k, k, k)
            o.location.z = Z + (o.location.z - Z) * k

    def contact(self, px, py, r=0.272):
        x, y = wx(px), wy(py)
        lathe("Contact rim", x, y, Z, [(0, r), (0.05, r), (0.072, r - 0.012), (0.078, r - 0.03), (0.078, 0.1)], self.rim, seg=160)
        lathe("Contact", x, y, Z, [(0.07, r - 0.031), (0.080, r - 0.033), (0.083, 0.12), (0.083, 0.012), (0.081, 0.004)], self.steel, seg=160)

    def lamp(self, px, py):
        x, y = wx(px), wy(py)
        lathe("Lamp rim", x, y, Z, [(0, 0.125), (0.03, 0.125), (0.045, 0.112), (0.045, 0.085)], self.chrome, seg=72)
        lathe("Lamp", x, y, Z, [(0.02, 0.088), (0.055, 0.084), (0.085, 0.058), (0.098, 0.026), (0.100, 0.005)], self.lens, seg=72)


def lights():
    def area(loc, power, color, sx, sy, aim=(0, 0, 0.3)):
        bpy.ops.object.light_add(type="AREA", location=loc)
        o = bpy.context.object
        o.rotation_euler = (Vector(aim) - o.location).to_track_quat("-Z", "Y").to_euler()
        o.data.energy, o.data.color, o.data.shape, o.data.size, o.data.size_y = power, color, "RECTANGLE", sx, sy
    area((-11, 9, 11), 2350, (1.0, 0.965, 0.915), 2.4, 2.4)                    # the window, upper left: the shadows fall down to the right
    area((3, -13, 11), 270, (1.0, 0.985, 0.96), 14, 5)
    area((13, 4, 9), 150, (0.90, 0.95, 1.0), 2.4, 7)
    area((0, 11, 8), 200, (1.0, 0.97, 0.93), 14, 1.4)


def camera(scene, cx=0.0, cy=0.0, scale=G.W / G.PPU):
    bpy.ops.object.camera_add(location=(cx, cy - ST * 40, CT * 40), rotation=(T, 0, 0))
    cam = bpy.context.object
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = "ORTHO", scale, 500
    scene.camera = cam


def render_page(page, state):
    scene = setup_scene()
    kit = Kit()
    ya, yb = wy(-60), wy(G.H + 80)
    box("Panel", (0, (ya + yb) / 2, Z - 0.1), (G.W / G.PPU + 2, ya - yb, 0.2), panel_material("print_%s.png" % G.slug(page)), 0)
    for _, i, _, at, k, _ in G.cells(page):
        if k == "dial": kit.dial(*at)
        if k == "star": kit.star(*at)
        if k == "pointer": kit.pointer_body(*at, hidden=True)
    for i, at, n in G.toggles(page):
        k = min(state, n - 1)
        lean = (2.0 * k / (n - 1) - 1) * G.LEVER.get(G.pid(i), 1)
        kit.toggle(*at, lean, 0.80 if at == G.LATCH else 1.0)
    if page == "ORPHEUZ":
        for x in G.PLATE_X:
            for y in G.CONTACT: kit.contact(x, y)
    if page in G.RINGS:
        for v in range(8): kit.contact(*G.ring_at(v), 0.17)
    for _, at in G.LAMPS.get(page, []): kit.lamp(*at)
    lights()
    camera(scene)
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(OUT / ("%s_%s_%d.png" % ("draft" if DRAFT else "plate", G.slug(page), state)))
    bpy.ops.render.render(write_still=True)


def render_pointer():
    """The pointer knob alone, in the middle of a panel the camera does not see (its light still bounces)."""
    scene = setup_scene(FRAME, FRAME, 160)
    scene.render.film_transparent = True
    kit = Kit()
    px, py = G.W / 2.0, G.H / 2.0
    floor = box("Panel", (0, 0, Z - 0.1), (14, 9, 0.2), material("Floor", srgb((234, 231, 222)), 0, 0.6, 0.2), 0)
    floor.visible_camera = False
    kit.pointer_body(px, py)
    hub = bpy.data.objects.new("Hub", None)
    bpy.context.scene.collection.objects.link(hub)
    hub.location = (wx(px), wy(py), 0)
    bpy.context.view_layer.update()
    for o in kit.pointer_bar(px, py):
        o.parent = hub
        o.matrix_parent_inverse = hub.matrix_world.inverted()
    lights()
    camera(scene, scale=FRAME / G.PPU)                                        # the frame's middle is the knob's place on the panel
    scene.render.image_settings.color_mode = "RGBA"
    folder = TOOLS.parent / "build" / "tmp" / "pointer"
    folder.mkdir(parents=True, exist_ok=True)
    for f in range(0, FRAMES, 15 if DRAFT else 1):
        hub.rotation_euler = (0, 0, math.radians(G.SWEEP / 2 - G.SWEEP * f / (FRAMES - 1)))
        scene.render.filepath = str(folder / ("%02d.png" % f))
        bpy.ops.render.render(write_still=True)


for name in WANT:
    if name == "pointer":
        render_pointer()
        continue
    n = max([k for _, _, k in G.toggles(name)] or [1])
    for state in ([1] if DRAFT and n > 1 else range(n)):
        print("Rendering", name, state, flush=True)
        render_page(name, state)
