"""Comparison build: the sample character (Theo spec) with MPFB 2, headless.

Run: Blender --background --factory-startup --python mpfb_sample.py -- OUTDIR
Writes OUTDIR/mpfb_sample.blend and OUTDIR/mpfb_metrics.json.
"""
import json
import resource
import sys
import time

import addon_utils
import bpy
from mathutils import Vector

OUT = sys.argv[sys.argv.index("--") + 1]
T0 = time.time()
metrics = {"generator": "MPFB", "steps": {}, "notes": []}


def step(name, t):
    metrics["steps"][name] = round(time.time() - t, 2)


addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)
addon_utils.enable("rigify", default_set=True)
from bl_ext.user_default.mpfb.services import (AssetService, FaceService,  # noqa: E402
                                              HumanService, RigService, TargetService)

metrics["mpfb_version"] = ".".join(str(v) for v in addon_utils.module_bl_info(
    sys.modules["bl_ext.user_default.mpfb"])["version"])
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)

# 1. base human from macro sliders (Theo: male, ~28, lanky, average muscle)
t = time.time()
macro = TargetService.get_default_macro_info_dict()
macro.update({"gender": 1.0, "age": 0.523, "muscle": 0.5, "weight": 0.40, "height": 0.62, "proportions": 0.5})
bm = HumanService.create_human(scale=0.1, macro_detail_dict=macro)
TargetService.bake_targets(bm)
step("base_human", t)

# 2. stylise: house proportions via a temporary skinned rig (head x1.12, hands x1.10)
t = time.time()
tmp = HumanService.add_builtin_rig(bm, "default")
bpy.context.view_layer.objects.active = tmp
bpy.ops.object.mode_set(mode="POSE")
tmp.pose.bones["head"].scale = (1.12, 1.12, 1.12)
for side in "LR":
    tmp.pose.bones[f"wrist.{side}"].scale = (1.10, 1.10, 1.10)
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.update()
mod = next(m for m in bm.modifiers if m.type == "ARMATURE")
bpy.context.view_layer.objects.active = bm
bpy.ops.object.modifier_apply(modifier=mod.name)
mw = bm.matrix_world.copy()
bm.parent = None
bm.matrix_world = mw
bpy.data.objects.remove(tmp)
for g in list(bm.vertex_groups):
    if not (g.name.startswith(("helper-", "joint-")) or g.name in {"body", "HelperGeometry", "JointCubes",
                                                                   "Left", "Mid", "Right", "lips", "scalp", "ears",
                                                                   "fingernails", "toenails", "nipple", "nippleTip",
                                                                   "genitals"}):
        bm.vertex_groups.remove(g)

# eyes +10 %: scale eyeball helpers and sockets about each eye centre with a soft falloff
me = bm.data
for side in "lr":
    gi = bm.vertex_groups[f"helper-{side}-eye"].index
    pts = [v.co for v in me.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)]
    c = sum(pts, Vector()) / len(pts)
    r = max((p - c).length for p in pts)
    for v in me.vertices:
        d = (v.co - c).length
        if d < r * 2.0:
            w = 1.0 if d <= r * 1.15 else 1.0 - (d - r * 1.15) / (r * 0.85)
            v.co = c + (v.co - c) * (1.0 + 0.10 * w)
# back to the spec height, feet on the ground
zs = [v.co.z for v in me.vertices]
s = 1.78 / (max(zs) - min(zs))
for v in me.vertices:
    v.co = Vector((v.co.x * s, v.co.y * s, (v.co.z - min(zs)) * s))
me.update()
step("stylise", t)

# 3. body parts (all CC0 system assets)
t = time.time()
parts = [("eyes", "high-poly/high-poly.mhclo", "Eyes"), ("eyebrows", "eyebrow001/eyebrow001.mhclo", "Eyebrows"),
         ("eyelashes", "eyelashes01/eyelashes01.mhclo", "Eyelashes"), ("teeth", "teeth_base/teeth_base.mhclo", "Teeth"),
         ("tongue", "tongue01/tongue01.mhclo", "Tongue"), ("hair", "short02/short02.mhclo", "Hair")]
added = {}
for sub, frag, kind in parts:
    path = AssetService.find_asset_absolute_path(frag, sub)
    if path is None:
        metrics["notes"].append(f"asset not found: {sub}/{frag}")
        continue
    obj = HumanService.add_mhclo_asset(path, bm, asset_type=kind, subdiv_levels=0, material_type="MAKESKIN",
                                       set_up_rigging=False)
    added[kind] = obj.name if obj else None
metrics["bodyparts"] = added
skin = AssetService.find_asset_absolute_path("young_caucasian_male/young_caucasian_male.mhmat", "skins")
HumanService.set_character_skin(skin, bm, skin_type="MAKESKIN")
step("bodyparts_and_skin", t)

# 4. facial controls: ARKit face units (CC0 faceunits01) as shape keys, copied to brows/lashes
t = time.time()
FaceService.load_targets(bm, load_microsoft_visemes=False, load_arkit_faceunits=True)
FaceService.interpolate_targets(bm)
keys = [k.name for k in bm.data.shape_keys.key_blocks] if bm.data.shape_keys else []
metrics["face_shape_keys"] = len(keys) - 1
metrics["face_shape_key_sample"] = keys[1:8]
step("face_units", t)

# 5. Rigify: MPFB metarig fitted to the stylised mesh, weights from MPFB, then generate
t = time.time()
meta = HumanService.add_builtin_rig(bm, "rigify.human")
step("metarig", t)
t = time.time()
rig = RigService.generate_rigify_rig(meta, name="RIG-mpfb_sample", meta_rig_action="delete")
step("rigify_generate", t)
metrics["rig_bones"] = len(rig.data.bones) if rig else 0
metrics["deform_bones"] = sum(1 for b in rig.data.bones if b.use_deform) if rig else 0
metrics["face_controls"] = sum(1 for b in rig.data.bones if b.name.startswith(("lip", "brow", "lid", "jaw", "nose",
                                                                               "cheek", "chin", "teeth", "tongue")))\
    if rig else 0
arm_mods = [(o.name, m.object.name if m.object else None) for o in bpy.data.objects if o.type == "MESH"
            for m in o.modifiers if m.type == "ARMATURE"]
metrics["armature_modifiers"] = arm_mods

# 6. measurements
body = bm.data
metrics["body_verts"] = len(body.vertices)
metrics["body_faces"] = len(body.polygons)
metrics["body_quads"] = sum(1 for p in body.polygons if len(p.vertices) == 4)
metrics["scene_verts"] = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH")
dg = bpy.context.evaluated_depsgraph_get()
ev = bm.evaluated_get(dg)
zs = [(ev.matrix_world @ v.co).z for v in ev.data.vertices]
metrics["height_m"] = round(max(zs) - min(zs), 3)
metrics["materials"] = sorted({s.material.name for o in bpy.data.objects if o.type == "MESH"
                               for s in o.material_slots if s.material})
metrics["objects"] = sorted(o.name for o in bpy.data.objects)
metrics["total_s"] = round(time.time() - T0, 2)
metrics["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024, 1)
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/mpfb_sample.blend")
json.dump(metrics, open(f"{OUT}/mpfb_metrics.json", "w"), indent=1)
print("METRICS", json.dumps(metrics))
