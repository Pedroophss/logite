"""blender -b -P render.py : builds the model, saves mouse.blend and dist/mouse-3d.png."""
import math
import os
import sys
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from shapes import *

D = np.load(os.path.join(HERE, "height.npz"))
z, body = D["z"], D["body"]
S = z.shape[1] // W
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def material(name, color, rough, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


def add(name, verts, faces, mats, index=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for m in mats:
        me.materials.append(m)
    if index is not None:
        me.polygons.foreach_set("material_index", index)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return o


shell = material("shell", (0.040, 0.037, 0.052), 0.45)
rubber = material("rubber", (0.014, 0.013, 0.019), 0.6)
wall = material("wall", (0.095, 0.090, 0.120), 0.30, 0.5)
rim = material("rim", (0.24, 0.23, 0.28), 0.32, 0.8)
button = material("button", (0.10, 0.095, 0.125), 0.4, 0.4)
steel = material("steel", (0.72, 0.70, 0.76), 0.24, 1.0)
dark = material("dark", (0.008, 0.008, 0.011), 0.6)
led = material("led", (0.35, 0.80, 0.03), 0.4, emit=2.5)

# body: only cells inside the outline
h, w = z.shape
ids = -np.ones((h, w), int)
inside = body > 0.5
ids[inside] = np.arange(inside.sum())
ys, xs = np.nonzero(inside)
verts = np.stack([xs / S, H - ys / S, z[inside]], 1)
q = np.stack([ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:]], -1)
ok = (q >= 0).all(-1)
cy, cx = np.nonzero(ok)
kind = np.where(D["dark"][cy, cx] > .5, 5, np.where(D["keys"][cy, cx] > .5, 4, np.where(D["rim"][cy, cx] > .5, 3, np.where(D["wall"][cy, cx] > .5, 2, np.where(D["rest"][cy, cx] > .5, 1, 0)))))
add("body", verts.tolist(), q[ok].tolist(), [shell, rubber, wall, rim, button, dark], kind.tolist())


def height_at(x, y):
    return float(z[int(y * S), int(x * S)])


def gear(name, w_, radius, axis_along, teeth, lift):
    """A ribbed cylinder. axis_along: its axis runs along the slot (thumb wheel) or across it."""
    (cx, cy), (sx, sy), turn = w_["c"], w_["size"], math.radians(-w_["turn"])
    length = sy if axis_along else sx
    n = teeth * 4
    v, f = [], []
    rings = [(-.5, .93), (-.46, 1)] + ([(-.05, 1), (-.045, .86), (.045, .86), (.05, 1)] if axis_along else [(-.08, 1), (-.07, .95), (.07, .95), (.08, 1)]) + [(.46, 1), (.5, .93)]
    for t, k in rings:
        for i in range(n):
            a = 2 * math.pi * i / n
            r = radius * k * (1 if i % 4 < 2 else .945)
            p = (r * math.cos(a), r * math.sin(a))
            local = (p[0], t * length, p[1]) if axis_along else (t * length, p[0], p[1])
            v.append((local[0] * math.cos(turn) - local[1] * math.sin(turn) + cx,
                      local[0] * math.sin(turn) + local[1] * math.cos(turn) + H - cy, local[2] + lift))
    for r in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            f.append((r * n + i, r * n + j, (r + 1) * n + j, (r + 1) * n + i))
    f += [tuple(range(n)), tuple(range((len(rings) - 1) * n, len(rings) * n))]
    add(name, v, f, [steel], smooth=False)


gear("wheel", WHEEL, 27, False, 46, height_at(*WHEEL["c"]) + 9 - 21)
gear("thumb", THUMB, 11.5, True, 26, height_at(*THUMB["c"]) + 9 - 7)
(x0, y0), (x1, y1) = LED
lz = max(height_at(x0, y0), height_at(x1, y1))
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=((x0 + x1) / 2, H - (y0 + y1) / 2, lz))
o = bpy.context.object
o.scale, o.rotation_euler = (1.6, 6, 1.0), (0, 0, math.radians(16))
o.data.materials.append(led)

# camera straight above, so positions match the SVG space
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.type, cam.data.ortho_scale = "ORTHO", H
cam.data.clip_end = 2000
cam.location = (W / 2, H / 2, 600)
scene.collection.objects.link(cam)
scene.camera = cam


def area(loc, size, power, color=(1, 1, 1)):
    l = bpy.data.lights.new("area", "AREA")
    l.size, l.energy, l.color = size, power, color
    o = bpy.data.objects.new("area", l)
    o.location = loc
    v = np.array([W / 2, H / 2, 20]) - np.array(loc)
    from mathutils import Vector
    o.rotation_euler = Vector(v).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(o)


area((-160, 560, 330), 220, 2.9e6)
area((480, 330, 260), 160, 1.3e6, (.88, .84, 1))
area((120, -190, 200), 200, .7e6, (.9, .87, 1))
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (.62, .6, .72, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = .3

scene.render.engine = "CYCLES"
scene.cycles.samples = 64
scene.cycles.use_denoising = True
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            if any(d.use for d in prefs.devices):
                scene.cycles.device = "GPU"
                break
        except TypeError:
            continue
except KeyError:
    pass
print("device", scene.cycles.device)
scene.render.film_transparent = True
scene.render.resolution_x, scene.render.resolution_y = W * 3, H * 3
scene.view_settings.view_transform = "AgX"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.filepath = os.path.join(HERE, "raw.png")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "mouse.blend"))
bpy.ops.render.render(write_still=True)
