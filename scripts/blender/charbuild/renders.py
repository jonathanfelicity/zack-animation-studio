"""Review renders of a built character (made after the asset is saved; nothing here is saved into it).

turnaround_*.png   EEVEE front / three-quarter / side / back, rest pose
face_*.png         EEVEE face close-up: neutral and every studio expression key
silhouette_*.png   Workbench flat black on white, 128 px tall (design-language silhouette test)
clip_*.png         EEVEE three-quarter view at three frames of each retargeted clip
"""
from __future__ import annotations

import math
import time
from pathlib import Path

import bpy
from mathutils import Vector


def _bounds(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        pts += [ev.matrix_world @ v.co for i, v in enumerate(me.vertices) if i % 5 == 0]
        ev.to_mesh_clear()
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


class Stage:
    def __init__(self, coll, rig, body, out: Path):
        self.sc = bpy.context.scene
        self.rig, self.body, self.out = rig, body, out
        out.mkdir(parents=True, exist_ok=True)
        self.meshes = [o for o in coll.all_objects if o.type == "MESH" and o.visible_get()]
        lo, hi = _bounds(self.meshes)
        self.lo, self.hi, self.H = lo, hi, hi.z - lo.z
        head = rig.pose.bones.get("DEF-spine.006") or rig.pose.bones.get("head")
        self.head = rig.matrix_world @ ((head.head + head.tail) / 2)
        cam_d = bpy.data.cameras.new("review_cam")
        self.cam = bpy.data.objects.new("review_cam", cam_d)
        self.sc.collection.objects.link(self.cam)
        self.sc.camera = self.cam
        self.timings: dict[str, float] = {}
        self._lights()

    def _lights(self):
        """The house three-point preset (sun key camera-left, cool area fill camera-right, warm rim behind)."""
        from lib.common import hex_rgba
        aim = Vector((0, 0, self.lo.z + self.H * 0.6))
        sun = bpy.data.lights.new("review_key", "SUN")
        sun.energy, sun.color, sun.angle = 3.5, hex_rgba("#FFD8B0")[:3], math.radians(3)
        o = bpy.data.objects.new("review_key", sun)
        self.sc.collection.objects.link(o)
        o.rotation_euler = (math.radians(50), 0, math.radians(-45))
        for name, loc, energy, color, size in (("fill", (2.6, -2.4, 0.75), 120, "#9FCFD4", 2.0),
                                               ("rim", (1.2, 2.3, 1.15), 350, "#FFF3E6", 1.0)):
            d = bpy.data.lights.new(f"review_{name}", "AREA")
            d.energy, d.color, d.size = energy, hex_rgba(color)[:3], size
            o = bpy.data.objects.new(f"review_{name}", d)
            self.sc.collection.objects.link(o)
            o.location = Vector((loc[0], loc[1], self.lo.z + self.H * loc[2]))
            o.rotation_euler = (aim - o.location).to_track_quat("-Z", "Y").to_euler()

    def eevee(self, w: int, h: int):
        sc = self.sc
        sc.render.engine = "BLENDER_EEVEE"
        sc.render.resolution_x, sc.render.resolution_y = w, h
        sc.render.film_transparent = False
        sc.view_settings.view_transform = "AgX"
        try:
            sc.view_settings.look = "AgX - Punchy"
        except TypeError:
            pass
        sc.world = sc.world or bpy.data.worlds.new("review_world")
        bg = sc.world.node_tree.nodes.get("Background")
        bg.inputs[0].default_value = (0.32, 0.34, 0.37, 1)
        bg.inputs[1].default_value = 0.5

    def shot(self, name: str, target: Vector, dist: float, yaw_deg: float, lens: float):
        yaw = math.radians(yaw_deg)
        self.cam.data.lens = lens
        self.cam.location = (target.x + dist * math.sin(yaw), target.y - dist * math.cos(yaw), target.z)
        self.cam.rotation_euler = (target - self.cam.location).to_track_quat("-Z", "Y").to_euler()
        self.sc.render.filepath = str(self.out / f"{name}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        self.timings[name] = round(time.time() - t, 2)


def _set_action(rig, action):
    ad = rig.animation_data or rig.animation_data_create()
    ad.action = action
    if action is not None and getattr(ad, "action_slot", None) is None and len(action.slots):
        ad.action_slot = action.slots[0]


def render_all(coll, rig, body, face_keys: list[str], actions: dict, out: Path) -> dict:
    st = Stage(coll, rig, body, out)
    mid = Vector((0, 0, st.lo.z + st.H * 0.5))
    dist = st.H * 2.35
    st.eevee(540, 960)
    for name, yaw in (("turnaround_front", 0), ("turnaround_threeq", -35), ("turnaround_side", -90),
                      ("turnaround_back", 180)):
        st.shot(name, mid, dist, yaw, 50)
    st.eevee(400, 400)
    face_target = st.head + Vector((0, -0.01, 0.0))
    st.shot("face_neutral", face_target, 0.95, -15, 85)
    bkeys = body.data.shape_keys.key_blocks
    for k in face_keys:
        if k not in bkeys:
            continue
        bkeys[k].value = 1.0
        st.shot(f"face_{k}", face_target, 0.95, -15, 85)
        bkeys[k].value = 0.0
    # silhouettes
    sc = st.sc
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light, sh.color_type, sh.single_color = "FLAT", "SINGLE", (0.0, 0.0, 0.0)
    sh.background_type = "VIEWPORT"
    sh.background_color = (1.0, 1.0, 1.0)
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.resolution_x, sc.render.resolution_y = 72, 128
    poses = [("rest", None, None)] + [(cid, act, int(act.frame_start + (act.frame_end - act.frame_start) * 0.4))
                                      for cid, act in actions.items()]
    for pose, act, frame in poses[:3]:
        _set_action(rig, act)
        if frame:
            sc.frame_set(frame)
        st.shot(f"silhouette_{pose}", mid, dist, -20, 50)
    _set_action(rig, None)
    # clip frames
    st.eevee(360, 640)
    for cid, act in actions.items():
        _set_action(rig, act)
        for i, frac in enumerate((0.0, 0.33, 0.66)):
            sc.frame_set(int(act.frame_start + (act.frame_end - act.frame_start) * frac))
            st.shot(f"clip_{cid}_{i}", mid, dist, -35, 50)
    _set_action(rig, None)
    return st.timings
