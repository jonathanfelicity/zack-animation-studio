"""Character animation on the procedural rig: IK hands, fingers, head looks, breathing, poses,
look-at switches and holds (props carried by a hand).

Target forms (plans/animation.json `target`):
  <ref>                 armature object (location / rotation_deg keys, procedural recipes)
  <ref>.ik_hand_L|R     IK control location, character space (character faces -Y, left = +X)
  <ref>.ik_hands        both IK controls: the key is the midpoint, hands at +-HAND_SPREAD/2 in X
  <ref>.fingers[_L|_R]  finger curl value (0 open, 1 fist)
  <ref>.head | .neck    rotation_deg = [pitch up, yaw left, roll]
  <ref>.<bone>          rotation_deg = local Euler of that pose bone (e.g. theo.upper_arm.L)
"""
from __future__ import annotations

import math
import re

import bpy
from mathutils import Euler, Matrix, Vector

from ..characters.rig import FK_ARM_POSES, POSES, CharacterRig
from ..lib.common import BuildError, apply_easing, fcurves_of, find_fcurve, set_all_interp
from .recipes import frames_between, keyframe_track, params_of

HAND_SPREAD = 0.5
HEAD_LOCAL = Vector((0.0, -0.08, 1.645))  # eye point of a 1.78 m figure, character space


def split_target(ctx, target: str) -> tuple[CharacterRig | None, str | None]:
    if target in ctx.characters:
        return ctx.characters[target], None
    if "." in target:
        ref, sub = target.split(".", 1)
        if ref in ctx.characters:
            return ctx.characters[ref], sub
    return None, None


def _bone_name(rig: CharacterRig, sub: str) -> str:
    cand = [sub, re.sub(r"[_.]([LR])$", r".\1", sub), sub.replace("_l", ".L").replace("_r", ".R")]
    for c in cand:
        if c in rig.armature.pose.bones:
            return c
    raise BuildError(f"{rig.ref} has no control or bone '{sub}' (bones: {', '.join(b.name for b in rig.armature.pose.bones)})")


def _side(sub: str) -> str:
    m = re.search(r"[_.]?([LR])$", sub)
    if not m:
        raise BuildError(f"cannot tell the side of '{sub}' (expected a _L / _R suffix)")
    return m.group(1)


def _look_angles(pitch_up: float, yaw_left: float, roll: float):
    return (-math.radians(pitch_up), math.radians(yaw_left), math.radians(roll))


def apply_keyframes(ctx, rig: CharacterRig, sub: str | None, track: dict, res) -> None:
    arm = rig.armature
    if sub is None:
        for path in ("location", "rotation_euler", "scale"):
            field = {"location": "location", "rotation_euler": "rotation_deg", "scale": "scale"}[path]
            if any(field in k for k in track["keyframes"]):
                conv = (lambda v: [math.radians(a) for a in v]) if path == "rotation_euler" else (lambda v: v)
                keyframe_track(ctx, arm, path, track, conv)
        res.info(f"{track['id']}: {rig.ref} root keys ({len(track['keyframes'])})")
        return
    low = sub.lower()
    if low in ("ik_hand_l", "ik_hand_r"):
        ctrl = rig.ik[_side(sub)]
        keyframe_track(ctx, ctrl, "location", track, lambda v: Vector(v) * 1.0)
        res.info(f"{track['id']}: {rig.ref} {sub} -> {len(track['keyframes'])} IK keys")
        return
    if low == "ik_hands":
        for side, sx in (("L", 1.0), ("R", -1.0)):
            keyframe_track(ctx, rig.ik[side], "location", track,
                           lambda v, sx=sx: Vector(v) + Vector((sx * HAND_SPREAD / 2 * rig.scale, 0, 0)))
        res.info(f"{track['id']}: {rig.ref} both IK hands ({len(track['keyframes'])} keys, spread {HAND_SPREAD} m)")
        return
    if low.startswith("fingers"):
        sides = ["L", "R"] if low == "fingers" else [_side(sub)]
        for side in sides:
            axis, sign = rig.curl_axis[side]
            pb = arm.pose.bones[f"fingers.{side}"]
            frames = []
            for k in track["keyframes"]:
                if "value" not in k:
                    raise BuildError(f"{track['id']}: fingers keyframe needs 'value'")
                f = ctx.frame_f(float(k["t"]))
                pb.rotation_euler[axis] = sign * math.radians(85) * float(k["value"])
                pb.keyframe_insert("rotation_euler", index=axis, frame=f)
                frames.append((f, k.get("interpolation"), k.get("easing")))
            _ease_bone(arm, f"fingers.{side}", "rotation_euler", frames)
        res.info(f"{track['id']}: {rig.ref} finger curl {[k['value'] for k in track['keyframes']]}")
        return
    bone = _bone_name(rig, sub)
    pb = arm.pose.bones[bone]
    frames = []
    for k in track["keyframes"]:
        if "rotation_deg" not in k:
            raise BuildError(f"{track['id']}: {sub} keyframes need rotation_deg")
        f = ctx.frame_f(float(k["t"]))
        pb.rotation_euler = _look_angles(*k["rotation_deg"]) if bone in ("head", "neck") else \
            [math.radians(a) for a in k["rotation_deg"]]
        pb.keyframe_insert("rotation_euler", frame=f)
        frames.append((f, k.get("interpolation"), k.get("easing")))
    _ease_bone(arm, bone, "rotation_euler", frames)
    res.info(f"{track['id']}: {rig.ref}.{bone} rotation keys ({len(frames)})")


def _ease_bone(arm, bone: str, prop: str, frames) -> None:
    path = f'pose.bones["{bone}"].{prop}'
    for fc in fcurves_of(arm):
        if fc.data_path != path:
            continue
        for kp in fc.keyframe_points:
            for f, interp, ease in frames:
                if abs(kp.co.x - f) < 1e-3:
                    apply_easing(kp, interp, ease)


def apply_shape_key(ctx, rig: CharacterRig, track: dict, res) -> None:
    name = track["shape_key"]
    kb = rig.shape_key_block(name)
    if kb is None:
        raise BuildError(f"{track['id']}: {rig.ref} has no shape key '{name}' "
                         f"(has: {', '.join(rig.shape_keys) or 'none, no face rig'})")
    key_id = rig.face.data.shape_keys
    frames = []
    for k in track["keyframes"]:
        f = ctx.frame_f(float(k["t"]))
        kb.value = float(k["value"])
        kb.keyframe_insert("value", frame=f)
        frames.append((f, k.get("interpolation"), k.get("easing")))
    for fc in fcurves_of(key_id):
        if fc.data_path != f'key_blocks["{name}"].value':
            continue
        for kp in fc.keyframe_points:
            for f, interp, ease in frames:
                if abs(kp.co.x - f) < 1e-3:
                    apply_easing(kp, interp, ease)
    res.info(f"{track['id']}: {rig.ref} shape key {name} {[k['value'] for k in track['keyframes']]}")


def breathing_idle(ctx, rig: CharacterRig, track: dict, res) -> None:
    p = params_of(track)
    amount = float(p.get("amount", 0.01))
    period = float(p.get("period_s", 4.0))
    chest = rig.armature.pose.bones["chest"]
    spine = rig.armature.pose.bones["spine"]
    t0, t1 = float(track["start_s"]), float(track["end_s"])
    for f in range(ctx.frame(t0), ctx.frame(t1) + 1):
        w = math.sin(2 * math.pi * ((f - 1) / ctx.fps - t0) / period)
        chest.scale = (1 + 0.8 * amount * w, 1 + amount * w, 1 + 1.2 * amount * w)
        chest.keyframe_insert("scale", frame=f)
        spine.rotation_euler.x = math.radians(0.6) * w
        spine.keyframe_insert("rotation_euler", index=0, frame=f)
    res.info(f"{track['id']}: {rig.ref} breathing_idle {amount} every {period} s")


def pose(ctx, rig: CharacterRig, track: dict, res) -> None:
    p = params_of(track)
    name = p.get("pose")
    if name not in POSES:
        raise BuildError(f"{track['id']}: unknown pose '{name}' (poses: {', '.join(sorted(POSES))})")
    blend = float(p.get("blend_s", 0.3))
    blend_out = float(p.get("blend_out_s", 0.0))
    t0, t1 = float(track["start_s"]), float(track["end_s"])
    arm = rig.armature
    marks = [(t0, 0.0), (t0 + blend, 1.0), (t1 - blend_out, 1.0)]
    if blend_out > 0:
        marks.append((t1, 0.0))
    for bone, rot in POSES[name].items():
        pb = arm.pose.bones[bone]
        for t, w in marks:
            pb.rotation_euler = [math.radians(a) * w for a in rot]
            pb.keyframe_insert("rotation_euler", frame=ctx.frame_f(t))
    if name in FK_ARM_POSES:
        for side in ("L", "R"):
            con = arm.pose.bones[f"forearm.{side}"].constraints["IK"]
            for t, w in marks:
                con.influence = 1.0 - w
                con.keyframe_insert("influence", frame=ctx.frame_f(t))
    res.info(f"{track['id']}: {rig.ref} pose {name} {t0}-{t1} s (blend {blend} s)")


def tumble(ctx, rig: CharacterRig, track: dict, res) -> None:
    p = params_of(track)
    turns = float(p.get("turns_per_s", 0.5))
    axis = int(p.get("axis", 0))
    pose(ctx, rig, {**track, "procedural": {"recipe": "pose", "params": {"pose": p.get("pose", "fall_flail"),
                                                                           "blend_s": 0.25}}}, res)
    arm = rig.armature
    t0, t1 = float(track["start_s"]), float(track["end_s"])
    base = arm.rotation_euler[axis]
    arm.keyframe_insert("rotation_euler", index=axis, frame=ctx.frame_f(t0))
    arm.rotation_euler[axis] = base + 2 * math.pi * turns * (t1 - t0)
    arm.keyframe_insert("rotation_euler", index=axis, frame=ctx.frame_f(t1))
    set_all_interp(arm, "LINEAR", "rotation_euler", ctx.frame_f(t0), ctx.frame_f(t1))
    res.info(f"{track['id']}: {rig.ref} tumble {turns} turns/s about axis {axis}")


def look_at_switch(ctx, rig: CharacterRig, track: dict, res, point_of) -> None:
    """Head (65 %) and neck (35 %) turn toward each target in turn, blending over turn_s.

    Targets are object names, a character ref, 'camera' (planned shot camera position) or
    [x, y, z]. Baked per frame so moving targets are followed.
    """
    p = params_of(track)
    targets = p.get("targets") or []
    if not targets:
        raise BuildError(f"{track['id']}: look_at_switch needs params.targets [[t, target], ...]")
    turn = float(p.get("turn_s", 0.3))
    arm = rig.armature
    head, neck = arm.pose.bones["head"], arm.pose.bones["neck"]
    eye = HEAD_LOCAL * rig.scale
    t0, t1 = float(track["start_s"]), float(track["end_s"])

    def angles(target, t, frame):
        if target is None:
            return 0.0, 0.0
        world = point_of(target, t, frame)
        d = arm.matrix_world.inverted() @ world - eye
        yaw = math.atan2(d.x, -d.y)
        pitch = math.atan2(d.z, math.hypot(d.x, d.y))
        return max(-1.2, min(1.2, yaw)), max(-0.75, min(0.75, pitch))

    def smooth(u):
        u = max(0.0, min(1.0, u))
        return u * u * (3 - 2 * u)

    for f in range(ctx.frame(t0), ctx.frame(t1) + 1):
        t = (f - 1) / ctx.fps
        ctx.scene.frame_set(f)
        idx = max([i for i, (ts, _) in enumerate(targets) if ts <= t + 1e-6], default=-1)
        cur = targets[idx][1] if idx >= 0 else None
        prev = targets[idx - 1][1] if idx >= 1 else None
        w = smooth((t - targets[idx][0]) / turn) if idx >= 0 else 0.0
        y0, p0 = angles(prev, t, f)
        y1, p1 = angles(cur, t, f) if cur is not None else (0.0, 0.0)
        yaw, pitch = y0 + (y1 - y0) * w, p0 + (p1 - p0) * w
        for pb, share in ((head, 0.65), (neck, 0.35)):
            pb.rotation_euler.x = -pitch * share
            pb.rotation_euler.y = yaw * share
            pb.keyframe_insert("rotation_euler", index=0, frame=f)
            pb.keyframe_insert("rotation_euler", index=1, frame=f)
    res.info(f"{track['id']}: {rig.ref} look_at_switch {[t for _, t in targets]} (turn {turn} s)")


CHARACTER_RECIPES = {"breathing_idle": breathing_idle, "pose": pose, "tumble": tumble}


# --------------------------------------------------------------------------- holds
def hold_spec(ctx, track: dict) -> tuple[CharacterRig, str, float]:
    """(rig, side, release time) for a constraint track."""
    c = track.get("constraint") or {}
    parent = c.get("parent")
    if parent:
        rig, sub = split_target(ctx, parent)
        if rig is None or not sub:
            raise BuildError(f"{track['id']}: constraint.parent '{parent}' must be <character>.hand_L|hand_R")
        side = _side(sub)
    else:
        notes = (track.get("notes") or "").lower()
        m = re.search(r"\b(right|left)\s+(hand|glove)", notes)
        refs = [r for r in ctx.characters if r in notes] or list(ctx.characters)
        if not m or len(refs) != 1:
            raise BuildError(f"{track['id']}: constraint track needs constraint.parent (e.g. 'theo.hand_R'); "
                             f"could not infer it from the notes")
        rig, side = ctx.characters[refs[0]], "R" if m.group(1) == "right" else "L"
    release = float(track["end_s"])
    seen_on = False
    for k in sorted(track.get("keyframes", []), key=lambda k: k["t"]):
        v = float(k.get("value", 1.0))
        if v >= 0.5:
            seen_on = True
        elif seen_on:
            release = float(k["t"])
            break
    return rig, side, release


def bake_holds(ctx, holds: list[tuple[dict, bpy.types.Object]], res) -> None:
    """Key each held prop at the grip of its hand on every frame until release (one pass)."""
    plans = []
    for track, obj in holds:
        rig, side, release = hold_spec(ctx, track)
        fa = ctx.frame_f(float(track["start_s"]))
        fb = ctx.frame_f(release)
        extra = (track.get("constraint") or {}).get("rotation_deg") or (0.0, 0.0, 0.0)
        offset = Euler([math.radians(float(a)) for a in extra], "XYZ").to_matrix()
        base = Matrix.Rotation(math.pi if side == "R" else 0.0, 3, "Z")
        plans.append((track, obj, rig, side, fa, fb, frames_between(fa, fb), offset @ base))
        finger_fc = find_fcurve(rig.armature, f'pose.bones["fingers.{side}"].rotation_euler', rig.curl_axis[side][0])
        if finger_fc is None:
            rig.set_curl(side, 0.8, frame=1)
    all_frames = sorted({f for p in plans for f in p[6]})
    for f in all_frames:
        ctx.scene.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
        for track, obj, rig, side, fa, fb, frames, local in plans:
            if fa - 1e-6 <= f <= fb + 1e-6:
                obj.location = rig.grip_world(side)
                rot = Matrix.Rotation(rig.yaw(), 3, "Z") @ local
                obj.rotation_euler = rot.to_euler("XYZ", obj.rotation_euler)
                obj.keyframe_insert("location", frame=f)
                obj.keyframe_insert("rotation_euler", frame=f)
    for track, obj, rig, side, fa, fb, frames, _local in plans:
        set_all_interp(obj, "LINEAR", None, fa, fb)
        obj["studio_hold"] = {"track": track["id"], "character": rig.ref, "side": side, "release_frame": fb}
        res.info(f"{track['id']}: {obj.name} held in {rig.ref}'s {'right' if side == 'R' else 'left'} hand "
                 f"frames {fa:.1f}-{fb:.1f} ({len(frames)} keys)")
