"""Rig sanity check on a comparison .blend: armatures, IK/FK props and drivers, and whether posing deforms
the body. Run: Blender -b file.blend --python rig_check.py -- RIGNAME BODYNAME"""
import bpy, json, sys
import numpy as np
from mathutils import Euler
a = sys.argv[sys.argv.index("--") + 1:]
out = {"armatures": [(o.name, len(o.data.bones), sum(b.use_deform for b in o.data.bones), bool(o.data.get("rig_id"))) for o in bpy.data.objects if o.type == "ARMATURE"]}
rig = bpy.data.objects[a[0]]; body = bpy.data.objects[a[1]]
out["drivers_on_rig"] = len(rig.animation_data.drivers) if rig.animation_data else 0
out["ikfk_props"] = {pb.name: round(float(pb["IK_FK"]), 2) for pb in rig.pose.bones if "IK_FK" in pb.keys()}
dg = bpy.context.evaluated_depsgraph_get()
def verts():
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); n = len(ev.data.vertices)
    co = np.empty(n * 3, np.float32); ev.data.vertices.foreach_get("co", co); return co.reshape(-1, 3)
def switch(val, names=("upper_arm_parent.L", "upper_arm_parent.R", "thigh_parent.L", "thigh_parent.R")):
    for n in names:
        if n in rig.pose.bones: rig.pose.bones[n]["IK_FK"] = val
    rig.update_tag(); bpy.context.view_layer.update()
switch(1.0)
v0 = verts()
res = {}
for bone in ["upper_arm_fk.L", "forearm_fk.L", "head", "thigh_fk.L"]:
    pb = rig.pose.bones.get(bone)
    if not pb: res[bone] = "missing"; continue
    pb.rotation_mode = "XYZ"; pb.rotation_euler = Euler((0.6, 0, 0)); bpy.context.view_layer.update()
    d = np.linalg.norm(verts() - v0, axis=1); res[bone] = {"moved_verts": int((d > 0.005).sum()), "max_m": round(float(d.max()), 3)}
    pb.rotation_euler = Euler((0, 0, 0)); bpy.context.view_layer.update()
# IK: move the hand IK control and see whether the arm follows with IK_FK at 0 (IK)
ik = rig.pose.bones.get("hand_ik.L"); par = rig.pose.bones.get("upper_arm_parent.L")
if ik and par:
    switch(0.0, ("upper_arm_parent.L",)); ik.location = (0, 0, 0.15); rig.update_tag(); bpy.context.view_layer.update()
    d = np.linalg.norm(verts() - v0, axis=1); res["hand_ik.L @IK"] = {"moved_verts": int((d > 0.005).sum()), "max_m": round(float(d.max()), 3)}
    switch(1.0, ("upper_arm_parent.L",))
    d = np.linalg.norm(verts() - v0, axis=1); res["hand_ik.L @FK"] = {"moved_verts": int((d > 0.005).sum()), "max_m": round(float(d.max()), 3)}
out["deform_tests"] = res
print("RIGCHECK", json.dumps(out))
