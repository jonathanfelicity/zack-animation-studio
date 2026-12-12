"""Clip retargeting onto the Rigify FK controls by world-space rotation deltas.

For a mapped pair (source bone s, target control t):
    A    = rotation turning s's rest direction onto t's rest direction (identity for bones in
           align_exclude, e.g. Rigify's reversed lower-spine FK bones), optionally with a twist that
           also lines up a second axis (twist_refs, used for the hands' palm plane)
    D(f) = Ps(f) . Rs^-1 . A^-1          (source rotation away from its aligned reference pose)
    Qt   = D(f) . Rt                      (applied to the target's rest rotation, in world space)
Controls are solved parent before child, one hierarchy level at a time, so every pb.matrix write sees
its parents' final pose. The root control (torso) gets the source root's translation scaled by the
ratio of root heights. Limb IK/FK switches are set to FK and keyed. The target's action is unassigned
while solving and the F-curves are written directly into a new slotted action at the end.
"""
from __future__ import annotations

import time

import bpy
from bpy_extras import anim_utils
from mathutils import Matrix, Quaternion, Vector


def import_source(path: str):
    before_obj, before_act = set(bpy.data.objects), set(bpy.data.actions)
    fps = bpy.context.scene.render.fps
    if path.lower().endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    elif path.lower().endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False)
    else:
        raise ValueError(f"unsupported clip file {path}")
    bpy.context.scene.render.fps = fps
    new = [o for o in bpy.data.objects if o not in before_obj]
    arm = next((o for o in new if o.type == "ARMATURE"), None)
    if arm is None:
        raise RuntimeError(f"{path}: no armature")
    for o in new:
        if o.type == "MESH":
            bpy.data.objects.remove(o)
    actions = [a for a in bpy.data.actions if a not in before_act]
    if arm.animation_data:
        for tr in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(tr)
    return arm, actions


def cleanup_source(arm, actions) -> None:
    for a in actions:
        if a.name in bpy.data.actions:
            bpy.data.actions.remove(a)
    data = arm.data
    bpy.data.objects.remove(arm)
    if data.users == 0:
        bpy.data.armatures.remove(data)


def _rot(m: Matrix) -> Quaternion:
    return m.to_3x3().normalized().to_quaternion()


def _depth(bone) -> int:
    d = 0
    while bone.parent:
        bone, d = bone.parent, d + 1
    return d


def _assign(arm, action) -> None:
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = action
    if getattr(ad, "action_slot", None) is None and len(action.slots):
        ad.action_slot = action.slots[0]


def _alignment(src, rig, s, t, bmap) -> Quaternion:
    if t in bmap.get("align_exclude", []):
        return Quaternion()
    Ws, Wt = src.matrix_world, rig.matrix_world
    bs, bt = src.data.bones[s], rig.data.bones[t]
    ds = (Ws @ bs.tail_local - Ws @ bs.head_local).normalized()
    dt = (Wt @ bt.tail_local - Wt @ bt.head_local).normalized()
    a = ds.rotation_difference(dt)
    ref = bmap.get("twist_refs", {}).get(t)
    if ref:
        sv = (Ws @ src.data.bones[ref["source"][1]].head_local - Ws @ src.data.bones[ref["source"][0]].head_local)
        tv = (Wt @ rig.data.bones[ref["target"][1]].head_local - Wt @ rig.data.bones[ref["target"][0]].head_local)
        sv = a @ sv
        sv -= dt * sv.dot(dt)
        tv -= dt * tv.dot(dt)
        if sv.length > 1e-6 and tv.length > 1e-6:
            a = sv.normalized().rotation_difference(tv.normalized()) @ a
    return a


def retarget(src, src_action, rig, bmap: dict, out_name: str, src_fps: float, dst_fps: float,
             loop: bool) -> tuple[bpy.types.Action, dict]:
    t0 = time.time()
    scene = bpy.context.scene
    view = bpy.context.view_layer
    pairs = [(s, t) for s, t in bmap["bones"] if s in src.data.bones and t in rig.pose.bones]
    missing = [(s, t) for s, t in bmap["bones"] if (s, t) not in pairs]
    root_s, root_t = bmap["root"]["source"], bmap["root"]["target"]
    Ws, Wt = src.matrix_world, rig.matrix_world
    Rs = {s: _rot(Ws @ src.data.bones[s].matrix_local) for s, _ in pairs}
    Rt = {t: _rot(Wt @ rig.data.bones[t].matrix_local) for _, t in pairs}
    A_inv = {(s, t): _alignment(src, rig, s, t, bmap).inverted() for s, t in pairs}
    src_root_rest = Ws @ src.data.bones[root_s].head_local
    tgt_root_rest = Wt @ rig.data.bones[root_t].head_local
    ratio = tgt_root_rest.z / src_root_rest.z if src_root_rest.z > 1e-4 else 1.0

    # phase 1: sample the source
    _assign(src, src_action)
    f0, f1 = src_action.frame_range
    n = int(round((f1 - f0) / src_fps * dst_fps)) + 1
    src_rot = []
    src_root = []
    for k in range(n):
        sf = f0 + k * src_fps / dst_fps
        scene.frame_set(int(sf), subframe=sf - int(sf))
        src_rot.append({s: _rot(Ws @ src.pose.bones[s].matrix) for s, _ in pairs})
        src_root.append((Ws @ src.pose.bones[root_s].matrix).to_translation())

    # phase 2: solve the target, level by level
    ad = rig.animation_data or rig.animation_data_create()
    ad.action = None
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
    for bone, props in bmap.get("switches", {}).items():
        for prop, val in props.items():
            rig.pose.bones[bone][prop] = val
    rig.update_tag()
    view.update()
    levels: dict[int, list] = {}
    for s, t in pairs:
        levels.setdefault(_depth(rig.data.bones[t]), []).append((s, t))
    order = [levels[d] for d in sorted(levels)]
    W_inv = Wt.inverted()
    root_pb = rig.pose.bones[root_t]
    root_rest_rot = rig.data.bones[root_t].matrix_local.to_3x3().to_4x4()
    samples: dict[str, list] = {t: [] for _, t in pairs}
    root_loc = []
    prev: dict[str, object] = {}
    for k in range(n):
        world = tgt_root_rest + (src_root[k] - src_root_rest) * ratio
        root_pb.matrix = Matrix.Translation(W_inv @ world) @ root_rest_rot
        root_loc.append(tuple(root_pb.location))
        view.update()
        for level in order:
            for s, t in level:
                pb = rig.pose.bones[t]
                q = src_rot[k][s] @ Rs[s].inverted() @ A_inv[(s, t)] @ Rt[t]
                head = Wt @ pb.head
                pb.matrix = W_inv @ Matrix.LocRotScale(head, q, Vector((1, 1, 1)))
                if t != root_t:
                    pb.location = (0, 0, 0)
                if pb.rotation_mode == "QUATERNION":
                    v = pb.rotation_quaternion.copy()
                    if t in prev and v.dot(prev[t]) < 0:
                        v.negate()
                else:
                    v = pb.rotation_euler.copy()
                    if t in prev:
                        v.make_compatible(prev[t])
                prev[t] = v
                samples[t].append(tuple(v))
            view.update()

    # phase 3: write the action
    act = bpy.data.actions.new(out_name)
    act.use_fake_user = True
    slot = act.slots.new(id_type="OBJECT", name=rig.name)
    bag = anim_utils.action_ensure_channelbag_for_slot(act, slot)
    frames = list(range(1, n + 1))

    def curve(path, index, values, group):
        fc = bag.fcurves.new(path, index=index)
        grp = bag.groups.get(group) or bag.groups.new(group)
        fc.group = grp
        fc.keyframe_points.add(len(values))
        co = [c for f, v in zip(frames, values) for c in (f, v)]
        fc.keyframe_points.foreach_set("co", co)
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.update()

    for _, t in pairs:
        pb = rig.pose.bones[t]
        prop = "rotation_quaternion" if pb.rotation_mode == "QUATERNION" else "rotation_euler"
        vals = samples[t]
        for i in range(len(vals[0])):
            curve(f'pose.bones["{t}"].{prop}', i, [v[i] for v in vals], t)
    for i in range(3):
        curve(f'pose.bones["{root_t}"].location', i, [v[i] for v in root_loc], root_t)
    for bone, props in bmap.get("switches", {}).items():
        for prop, val in props.items():
            curve(f'pose.bones["{bone}"]["{prop}"]', 0, [val] * n, bone)
    act.use_frame_range = True
    act.frame_start, act.frame_end = 1, n
    act.use_cyclic = bool(loop)
    act["studio_source_action"] = src_action.name
    act["studio_fps"] = dst_fps

    rest_pose(rig)
    return act, {"frames": n, "seconds": round((n - 1) / dst_fps, 3), "pairs": len(pairs),
                 "missing_pairs": missing, "root_height_ratio": round(ratio, 4), "solve_s": round(time.time() - t0, 2)}


def rest_pose(rig) -> None:
    ad = rig.animation_data
    if ad is not None:
        ad.action = None
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)
    rig.update_tag()
    bpy.context.view_layer.update()


def ground_check(rig, action, bones=("DEF-toe.L", "DEF-toe.R", "DEF-foot.L", "DEF-foot.R")) -> dict:
    """Lowest foot point per clip vs. rest (negative = below the floor)."""
    scene, view = bpy.context.scene, bpy.context.view_layer
    present = [b for b in bones if b in rig.pose.bones]
    if not present:
        return {}

    def lowest():
        return min(min((rig.matrix_world @ rig.pose.bones[b].head).z, (rig.matrix_world @ rig.pose.bones[b].tail).z)
                   for b in present)

    rest_pose(rig)
    rest = lowest()
    _assign(rig, action)
    lows = []
    for f in range(int(action.frame_start), int(action.frame_end) + 1):
        scene.frame_set(f)
        lows.append(lowest())
    rest_pose(rig)
    return {"rest_lowest_m": round(rest, 3), "clip_lowest_m": round(min(lows), 3), "clip_highest_low_m": round(max(lows), 3)}
