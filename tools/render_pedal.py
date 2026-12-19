"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --parts] [-- --dry] [-- --cpu]
(Blender 5.x), after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/:
  pedal.png, pedal_lit.png   the plate, 1280 x 628 RGBA on a transparent film with the pedal's own shadow: once with
                             every lamp dark, once with every lamp lit (make_skin.py cuts the live lamps out of it)
  desk.png (--desk)          the butcher-block desk alone under the same lights: the background of every page
  knob_top.png (--parts)     one knob from straight above, for the flat pages and the deck
  anchors.json               where every live part sits on the screen
All geometry, materials and lighting are original. Positions come from face_geom.py. Same route as Prismz 0.1.1
(handbook pedal-3d-process.md, desk-and-margins.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS          # the desk alone (desk.png)
PARTS = "--parts" in ARGS        # knob_top.png
DRY = "--dry" in ARGS            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
SUFFIX = "_draft" if DRAFT else ""


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 11.0))
DIST = arg("dist", 27.4)
LENS = arg("lens", 70.0)
SHX = arg("shx", 0.2015)
SHY = arg("shy", -0.042)
KEY = arg("key", 0.82)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 32 if DRAFT else int(arg("samples", 220))
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in (() if "--cpu" in ARGS else ("OPTIX", "CUDA", "HIP", "METAL")):     # --cpu when the GPU is busy
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 1.15 if PARTS else 0.40
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0, aniso=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    if aniso:           # spun metal: the two bright lobes of a turned aluminium cap
        p.inputs["Anisotropic"].default_value = aniso
        tan = nt.nodes.new("ShaderNodeTangent")
        tan.direction_type = "RADIAL"
        tan.axis = "Z"
        nt.links.new(tan.outputs["Tangent"], p.inputs["Tangent"])
    return m


def glow(mat, color, strength):
    """Turn a material's own light on (the lit plate) or off (strength 0)."""
    p = mat.node_tree.nodes["Principled BSDF"]
    p.inputs["Emission Color"].default_value = (*srgb(color), 1)
    p.inputs["Emission Strength"].default_value = strength
    p.inputs["Base Color"].default_value = (*(c * 0.25 for c in srgb(color)), 1)


ENAMEL = srgb((230, 229, 226))
chrome = material("Chrome", (0.84, 0.84, 0.83), 1.0, 0.10)
nickel = material("Satin nickel", (0.66, 0.66, 0.65), 1.0, 0.30)
alu_top = material("Spun aluminium", (0.66, 0.66, 0.65), 0.85, 0.40, 0.2, aniso=0.8)
alu_side = material("Knurled aluminium", (0.54, 0.54, 0.55), 0.85, 0.32)
black = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
dark = material("Dark well", srgb((52, 52, 56)), 0.0, 0.45)


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def mesh_object(name, bm, loc, mats, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = smooth and len(f.vertices) <= 4
    o = bpy.data.objects.new(name, me)
    o.location = loc
    scene.collection.objects.link(o)
    for m in mats:
        me.materials.append(m)
    return o


def lathe(name, x, y, z0, profile, mats, seg=128, cap=True):
    """A turned part from a profile [(z, r, material index)]; cap=True closes the top with a point on the axis."""
    bm = bmesh.new()
    loops = []
    for z, r, _ in profile:
        loops.append([bm.verts.new((r * math.cos(i * math.tau / seg), r * math.sin(i * math.tau / seg), z)) for i in range(seg)])
    for k, (la, lb) in enumerate(zip(loops, loops[1:])):
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((la[i], la[j], lb[j], lb[i]))
            f.material_index = profile[k + 1][2]
    if cap:
        top = bm.verts.new((0, 0, profile[-1][0] + 0.001))
        for i in range(seg):
            f = bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
            f.material_index = profile[-1][2]
    return mesh_object(name, bm, (x, y, z0), mats)


def dome(R, h, z0=0.0, mat=0, n=8, power=1.0):
    """A domed top as profile points: from radius R at z0 up to the centre at z0 + h."""
    pts = []
    for i in range(1, n):
        a = i / n * math.pi / 2
        pts.append((z0 + h * math.sin(a) ** power, R * math.cos(a), mat))
    return pts


def fluted(name, x, y, z0, r0, r1, h, flutes, depth, mat, bevel=0.004):
    """A knurled skirt: a tapered prism whose rim waves in and out `flutes` times."""
    bm = bmesh.new()
    seg = flutes * 4
    lo, hi = [], []
    for i in range(seg):
        a = i * math.tau / seg
        k = 1.0 - depth * (0.5 + 0.5 * math.cos(flutes * a))
        lo.append(bm.verts.new((r0 * k * math.cos(a), r0 * k * math.sin(a), 0)))
        hi.append(bm.verts.new((r1 * k * math.cos(a), r1 * k * math.sin(a), h)))
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
    me_obj = mesh_object(name, bm, (x, y, z0), [mat], smooth=False)
    mod = me_obj.modifiers.new("Rolled edge", "BEVEL")
    mod.width = bevel
    mod.segments = 2
    return me_obj


def knob(name, x, y, z0, R, h, flutes=64):
    """The machined knob: a knurled side, a bright chamfer, a spun flat top. Returns the top's z."""
    lathe(name + " collar", x, y, z0, [(0.0, R * 1.04, 0), (0.018, R * 1.03, 0), (0.022, R * 0.9, 0)], [nickel], cap=False)
    fluted(name + " skirt", x, y, z0 + 0.018, R, R * 0.965, h * 0.78, flutes, 0.028, alu_side)
    zs = z0 + 0.018 + h * 0.78
    prof = [(0.0, R * 0.94, 0), (h * 0.10, R * 0.935, 0), (h * 0.20, R * 0.875, 0), (h * 0.222, R * 0.82, 1),
            (h * 0.228, R * 0.45, 1)]
    lathe(name + " top", x, y, zs - 0.004, prof, [chrome, alu_top])
    return zs - 0.004 + h * 0.228 + 0.002


def area(name, loc, power, color, size, height, aim=(0, 0, 0.6)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


def footswitch(x, y, z0, turn=0.0):
    """Washer, hex nut, threaded bushing, a domed chrome button."""
    R = G.FS_D / 2 * G.UNIT
    cyl("Switch washer", (x, y, z0 + 0.011), R, 0.022, nickel, bevel=0.005)
    o = cyl("Switch nut", (x, y, z0 + 0.06), R * 0.88, 0.076, chrome, bevel=0.012, n=6)
    o.rotation_euler = (0, 0, math.radians(turn))
    cyl("Switch bushing", (x, y, z0 + 0.125), R * 0.52, 0.055, black, bevel=0.008)
    rb = R * 0.42
    prof = [(0.0, rb, 0), (0.11, rb, 0)] + dome(rb, 0.075, 0.11, 0, 10, 0.8)
    lathe("Switch button", x, y, z0 + 0.14, prof, [chrome])
    return z0 + 0.14 + 0.185


# ---------------------------------------------------------------------------------------------------------------
# one knob from straight above, for the flat pages and the deck
# ---------------------------------------------------------------------------------------------------------------
if PARTS:
    def top_camera(half):
        bpy.ops.object.camera_add(location=(0, 0, 10))
        cam = bpy.context.object
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = half * 2
        scene.camera = cam

    scene.render.resolution_x = scene.render.resolution_y = 512
    area("Key softbox", (-6, 5, 7), 700 * KEY, (1.0, 0.97, 0.92), 6, 5, (0, 0, 0))
    area("Front fill", (4, -6, 5), 190 * KEY, (1.0, 0.98, 0.95), 5, 3, (0, 0, 0))
    area("Back strip", (2, 7, 4), 170 * KEY, (1.0, 0.92, 0.82), 8, 1.2, (0, 0, 0))
    R = G.KNOB_D / 2 * G.UNIT
    knob("Knob", 0, 0, 0.0, R, G.KNOB_H)
    top_camera(R * 1.06)
    scene.render.filepath = str(OUT / "knob_top.png")
    bpy.ops.render.render(write_still=True)
    sys.exit(0)

# ---------------------------------------------------------------------------------------------------------------
# the box: satin pearl enamel, the painted face on top
# ---------------------------------------------------------------------------------------------------------------
enamel = material("Pearl enamel", ENAMEL, 0.0, 0.42, 0.22)
nt = enamel.node_tree
bsdf = nt.nodes["Principled BSDF"]
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rng_ = nt.nodes.new("ShaderNodeMapRange")
rng_.inputs["From Min"].default_value = 0.55
rng_.inputs["From Max"].default_value = 0.90
mixn = nt.nodes.new("ShaderNodeMix")
mixn.data_type = "RGBA"
mixn.inputs["A"].default_value = (*ENAMEL, 1)
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])

# the desk (tools/desk_wood.py, 192 px per inch): the shadow catcher under the pedal, the background with --desk
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 2.85
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

H = G.PED_H
U = G.UNIT
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK
box("Die-cast box", (0, 0, H / 2 + 0.03), (G.PED_W, G.PED_L, H - 0.06), enamel, 0.10, 10)
box("Base plate", (0, 0, 0.03), (G.PED_W - 0.10, G.PED_L - 0.10, 0.06), black, 0.015)

anchors = {"knobs": {}}

# ---- eight knobs and the selector ----
for name, (x, y, _, _) in G.KNOBS.items():
    mx, my = G.model_xy(x, y)
    R = G.KNOB_D / 2 * U
    zt = knob("Knob " + name, mx, my, H, R, G.KNOB_H)
    anchors["knobs"][name] = dict(c=(mx, my, zt), ex=(mx + R, my, zt), ey=(mx, my + R, zt))
mx, my = G.model_xy(G.EX, G.EY)
R = G.ED / 2 * U
zt = knob("Selector", mx, my, H, R, G.ENC_H, 72)
anchors["knobs"]["Effect"] = dict(c=(mx, my, zt), ex=(mx + R, my, zt), ey=(mx, my + R, zt))

# ---- lamps: each has its own dark material and its own lit colour ----
LIT = []        # (material, colour, strength)
LED_Z = H + 0.055


def led(name, x, y, colour):
    mx, my = G.model_xy(x, y)
    r = G.LED_R * U
    lathe("LED bezel " + name, mx, my, H, [(0.0, r, 0), (0.030, r, 0), (0.038, r * 0.86, 0), (0.030, r * 0.72, 0)], [nickel], 64, False)
    lens = material("LED " + name, srgb((226, 228, 226)), 0.0, 0.22, 0.6)
    prof = [(0.0, r * 0.72, 0), (0.030, r * 0.70, 0)] + dome(r * 0.70, 0.034, 0.030, 0, 8)
    lathe("LED lens " + name, mx, my, H, prof, [lens], 64)
    LIT.append((lens, colour, 1.05))


def push(name, x, y, d, colour):
    mx, my = G.model_xy(x, y)
    R = d / 2 * U
    ring = material("Bezel " + name, srgb(colour), 0.3, 0.25, 0.6) if name == "tempo" else chrome
    lathe("Button bezel " + name, mx, my, H, [(0.0, R, 0), (0.045, R, 0), (0.062, R * 0.88, 0), (0.055, R * 0.74, 0),
                                              (0.012, R * 0.70, 1)], [ring, dark], 96, False)
    tint = tuple(int(226 * 0.76 + c * 0.24) for c in colour)
    lens = material("Button " + name, srgb(tint), 0.0, 0.20, 0.7)
    prof = [(0.0, R * 0.64, 0), (0.070, R * 0.63, 0)] + dome(R * 0.63, 0.055, 0.070, 0, 10)
    lathe("Button lens " + name, mx, my, H, prof, [lens], 96)
    LIT.append((lens, colour, 1.05))


for i, (_, _, _, names) in enumerate(G.LISTS):
    for k, fx in enumerate(names):
        x, y = G.list_led(i, k)
        led("list %d %d" % (i, k), x, y, (250, 130, 26))
for name, (x, y, colour) in G.LEDS.items():
    led(name, x, y, colour)
for name, (x, y, d, colour) in G.BUTTONS.items():
    push(name, x, y, d, colour)

# the four bar lights: ice blue when another variation is chosen, warm white when this one is
BARMATS = []
for i in range(4):
    bx, by, bw, bh = G.bar_rect(i)
    cx, cy = G.model_xy(bx + bw / 2, by + bh / 2)
    m = material("Bar %d" % i, srgb((200, 214, 222)), 0.0, 0.30, 0.5)
    glow(m, (172, 228, 250), 0.95)
    box("Bar light %d" % i, (cx, cy, H + 0.02), (bw * U, bh * U, 0.07), m, 0.030, 4)
    box("Bar frame %d" % i, (cx, cy, H + 0.004), ((bw + 3) * U, (bh + 3) * U, 0.02), nickel, 0.008, 2)
    BARMATS.append(m)

# the light ring round the bypass footswitch
ringm = material("Light ring", srgb((150, 154, 160)), 0.0, 0.30, 0.6)
mx, my = G.model_xy(*G.FS["bypass"])
r0, r1 = G.RING_R0 * U, G.RING_R1 * U
lathe("Engage ring", mx, my, H, [(0.002, r1, 0), (0.026, r1 - 0.006, 0), (0.030, (r0 + r1) / 2, 0), (0.026, r0 + 0.006, 0),
                                 (0.002, r0, 0)], [ringm], 128, False)
LIT.append((ringm, (168, 232, 255), 1.0))

# the TIME ring: 24 slabs of light pipe
segm = material("TIME segments", srgb((20, 150, 216)), 0.0, 0.30, 0.6)
glow(segm, (20, 150, 216), 0.55)
tx, ty = G.KNOBS["Time"][:2]
mx, my = G.model_xy(tx, ty)


def arc_point(deg, r, z):
    a = math.radians(deg)
    return (r * math.sin(a), r * math.cos(a), z)


step = (G.TIME_SPAN[1] - G.TIME_SPAN[0]) / G.TIME_SEGS
for s in range(G.TIME_SEGS):
    d0, d1 = G.TIME_SPAN[0] + s * step + 0.9, G.TIME_SPAN[0] + (s + 1) * step - 0.9
    bm = bmesh.new()
    loops = []
    for z in (0.0, 0.020):
        pts = [arc_point(d0 + (d1 - d0) * j / 4, G.SEG_R1 * U, z) for j in range(5)]
        pts += [arc_point(d1 - (d1 - d0) * j / 4, G.SEG_R0 * U, z) for j in range(5)]
        loops.append([bm.verts.new(p) for p in pts])
    n = len(loops[0])
    for j in range(n):
        bm.faces.new((loops[0][j], loops[0][(j + 1) % n], loops[1][(j + 1) % n], loops[1][j]))
    bm.faces.new(loops[1])
    mesh_object("TIME seg %d" % s, bm, (mx, my, H), [segm], smooth=False)

# ---- footswitches ----
for i, (name, (x, y)) in enumerate(G.FS.items()):
    mx, my = G.model_xy(x, y)
    footswitch(mx, my, H, (14.0, 3.0, 22.0)[i])

# ---- jacks on the back edge, as on the real box: two in, two out, DC ----
for jx in (-2.9, -2.2, 1.6, 2.3, 3.0):
    y = G.PED_L / 2
    rot = (math.pi / 2, 0, 0)
    cyl("Jack washer", (jx, y + 0.008, H * 0.55), 0.21, 0.016, black, rot, bevel=0.004)
    cyl("Jack nut", (jx, y + 0.05, H * 0.55), 0.19, 0.07, nickel, rot, bevel=0.010, n=6)
    cyl("Jack sleeve", (jx, y + 0.13, H * 0.55), 0.13, 0.10, chrome, rot, bevel=0.012)

area("Key softbox", (-7.5, 4.0, 12), 1420 * KEY, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 430 * KEY, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (10, 1, 5.5), 400 * KEY, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 380 * KEY, (1.0, 0.92, 0.82), 10, 1.2)
area("Overhead", (1.0, 0.0, 14.0), 260 * KEY, (1.0, 0.98, 0.96), 8, 6)

# camera: in front of and above the pedal, the pedal framed on the left of the screen
target = Vector((0.0, 0.0, H * 0.55))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors["knobs"].items()}}
layout["plane"] = [pixel((*G.model_xy(x, y), H)) for x, y in
                   ((G.OX, G.OY), (G.OX + G.FW, G.OY), (G.OX + G.FW, G.OY + G.FH), (G.OX, G.OY + G.FH))]
layout["plane_up"] = [pixel((*G.model_xy(x, y), H + 0.06)) for x, y in
                      ((G.OX, G.OY), (G.OX + G.FW, G.OY), (G.OX + G.FW, G.OY + G.FH), (G.OX, G.OY + G.FH))]
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk%s.png" % SUFFIX))
    bpy.ops.render.render(write_still=True)
    sys.exit(0)
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal%s.png" % SUFFIX))
bpy.ops.render.render(write_still=True)
# ---- every lamp on ----
for mat, colour, strength in LIT:
    glow(mat, colour, strength)
glow(segm, (196, 244, 255), 1.05)
for m in BARMATS:
    glow(m, (255, 230, 164), 1.12)
scene.render.filepath = str(OUT / ("pedal_lit%s.png" % SUFFIX))
bpy.ops.render.render(write_still=True)
