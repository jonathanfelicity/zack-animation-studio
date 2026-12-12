"""Render a comparison sheet of a character .blend: front, three-quarter, face close-up neutral and
expression. Run: Blender -b file.blend --python render_check.py -- OUTPREFIX "key=val,key=val" [head_z]
"""
import json
import math
import sys
import time

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
OUT = args[0]
EXPR = dict(kv.split("=") for kv in args[1].split(",")) if len(args) > 1 and args[1] else {}

sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 720, 1280
sc.render.fps = 30
sc.view_settings.view_transform = "AgX"
try:
    sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
sc.world = sc.world or bpy.data.worlds.new("W")
sc.world.use_nodes = True
bg = sc.world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.32, 0.34, 0.37, 1)
bg.inputs[1].default_value = 0.6

meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
dg = bpy.context.evaluated_depsgraph_get()
pts = []
for o in meshes:
    ev = o.evaluated_get(dg)
    pts += [ev.matrix_world @ v.co for i, v in enumerate(ev.data.vertices) if i % 7 == 0]
zmin = min(p.z for p in pts); zmax = max(p.z for p in pts)
H = zmax - zmin


def light(name, kind, loc, energy, color, size=1.0):
    d = bpy.data.lights.new(name, kind)
    d.energy = energy
    d.color = color
    if kind == "AREA":
        d.size = size
    o = bpy.data.objects.new(name, d)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, zmin + H * 0.6)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


light("key", "AREA", (-1.6, -2.4, zmin + H * 1.1), 450, (1.0, 0.92, 0.82), 1.5)
light("fill", "AREA", (2.0, -1.8, zmin + H * 0.7), 150, (0.75, 0.88, 1.0), 2.0)
light("rim", "AREA", (0.8, 2.2, zmin + H * 1.2), 350, (1.0, 0.95, 0.9), 1.0)
cam_d = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam

face = [k for o in meshes if o.data.shape_keys for k in o.data.shape_keys.key_blocks]
timings = {}


def shot(name, target, dist, yaw_deg, lens):
    yaw = math.radians(yaw_deg)
    cam_d.lens = lens
    cam.location = (target.x + dist * math.sin(yaw), target.y - dist * math.cos(yaw), target.z)
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = f"{OUT}_{name}.png"
    t = time.time()
    bpy.ops.render.render(write_still=True)
    timings[name] = round(time.time() - t, 2)


mid = Vector((0, 0, zmin + H * 0.5))
head = Vector((0, -0.02, zmin + H * 0.93))
shot("front", mid, 4.2, 0, 50)
shot("threeq", mid, 4.2, -35, 50)
shot("face", head, 1.0, -15, 85)
for o in meshes:
    if o.data.shape_keys:
        for k in o.data.shape_keys.key_blocks:
            if k.name in EXPR:
                k.value = float(EXPR[k.name])
shot("face_expr", head, 1.0, -15, 85)
print("RENDER", json.dumps({"timings_s": timings, "height_m": round(H, 3)}))
