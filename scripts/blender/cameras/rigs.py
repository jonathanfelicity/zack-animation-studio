"""Shot cameras from plans/shots.json: one camera per shot, baked per frame.

Contract (cinematography-director references): camera `sNN__cam__shMM` with an aim empty
`sNN__cam__shMM_target` and a DAMPED_TRACK (TRACK_NEGATIVE_Z) to it; a timeline marker at
frame_at(start_s) bound to the camera; keys from frame_at(start_s) to frame_at(end_s) - 1.

Movement: the camera position eases from start.position to end.position (orbit: around the
look-at point). The aim direction is slerped from the start aim to the end aim (per frame,
so moving look-at objects are followed), which avoids the sweep you get from interpolating a
near aim point toward a far one. The base rotation is keyed to the exact aim (with roll), so
the DAMPED_TRACK is a no-op at build time but keeps the camera on target if the target moves.
Handheld/shake: NOISE modifiers on the aim empty and camera location.
Composition: subject_screen_pos (x, y from the top-left) becomes lens shift with the camera
aimed at the subject: shift_y = y - 0.5, shift_x = -(x - 0.5) * width / height (sensor fit
AUTO on a vertical frame = the height is the 36 mm side).
"""
from __future__ import annotations

import math

import bpy
from mathutils import Quaternion, Vector

from ..lib.common import BuildError, apply_easing, new_empty, new_object

EASING = {
    "linear": lambda u: u,
    "ease_in": lambda u: u * u * u,
    "ease_out": lambda u: 1 - (1 - u) ** 3,
    "ease_in_out": lambda u: u * u * (3 - 2 * u),
    "constant_then_snap": lambda u: 0.0 if u < 0.85 else ((u - 0.85) / 0.15) ** 2 * (3 - 2 * (u - 0.85) / 0.15),
}
CLIP_START, CLIP_END = 0.05, 4000.0


def short_id(shot_id: str) -> str:
    return shot_id.split("_", 1)[1] if "_" in shot_id else shot_id


def shots_of(ctx) -> list[dict]:
    sc = ctx.scene_entry("shots")
    return sc.get("shots", []) if sc else []


def ease(movement: dict, u: float) -> float:
    return EASING.get(movement.get("easing", "ease_in_out"), EASING["ease_in_out"])(max(0.0, min(1.0, u)))


def shot_at(ctx, t: float) -> dict | None:
    shots = shots_of(ctx)
    for shot in shots:
        if shot["start_s"] - 1e-6 <= t < shot["end_s"] - 1e-6:
            return shot
    return shots[-1] if shots else None


def _orbit_position(p0: Vector, p1: Vector, centre: Vector, u: float) -> Vector:
    a0 = math.atan2(p0.y - centre.y, p0.x - centre.x)
    a1 = math.atan2(p1.y - centre.y, p1.x - centre.x)
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    r0 = (p0.xy - centre.xy).length
    r1 = (p1.xy - centre.xy).length
    a, r = a0 + da * u, r0 + (r1 - r0) * u
    return Vector((centre.x + r * math.cos(a), centre.y + r * math.sin(a), p0.z + (p1.z - p0.z) * u))


def planned_position(ctx, t: float, look_point=None) -> Vector | None:
    """Camera position at scene time t from the plan alone (no Blender objects needed)."""
    shot = shot_at(ctx, t)
    if shot is None:
        return None
    start = shot["start"]
    end = shot.get("end") or start
    span = max(shot["end_s"] - shot["start_s"], 1e-6)
    u = ease(shot["movement"], (t - shot["start_s"]) / span)
    p0, p1 = Vector(start["position"]), Vector(end["position"])
    if shot["movement"]["type"] == "orbit" and look_point is not None:
        return _orbit_position(p0, p1, Vector(look_point), u)
    return p0.lerp(p1, u)


def look_point(ctx, look, frame: float) -> Vector:
    """World point for a look_at value (vec3 or object/character name) at `frame` (scene already set)."""
    if isinstance(look, (list, tuple)):
        return Vector(look)
    rig = ctx.characters.get(look)
    if rig is not None and rig.aim is not None:
        return rig.aim.matrix_world.translation.copy()
    obj = ctx.resolve(look)
    if obj is None:
        raise BuildError(f"camera look_at '{look}' does not exist in {ctx.scene_id}")
    if obj.type == "MESH" and obj.data.vertices:
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        return sum(corners, Vector()) / 8
    return obj.matrix_world.translation.copy()


def _look_rotation(direction: Vector, roll_deg: float = 0.0) -> Quaternion:
    q = direction.to_track_quat("-Z", "Y")
    if roll_deg:
        q = q @ Quaternion((0, 0, 1), math.radians(roll_deg))
    return q


def _slerp_dir(d0: Vector, d1: Vector, u: float) -> Vector:
    q = d0.rotation_difference(d1)
    return (Quaternion().slerp(q, u) @ d0).normalized()


def build_shot(ctx, shot: dict, sensor_width: float, res, is_last: bool) -> bpy.types.Object:
    scene = ctx.scene
    coll = ctx.colls["CAM"]
    sid = short_id(shot["id"])
    name = ctx.name("cam", sid)
    cam_data = bpy.data.cameras.new(name)
    cam = new_object(name, cam_data, coll)
    target = new_empty(f"{name}_target", coll, size=0.1, display="SPHERE")
    target.hide_render = True
    cam_data.sensor_fit = "AUTO"
    cam_data.sensor_width = sensor_width
    cam_data.clip_start, cam_data.clip_end = CLIP_START, CLIP_END
    lens0 = float(shot["start"].get("lens_mm", shot["lens_mm"]))
    end = shot.get("end") or shot["start"]
    lens1 = float(end.get("lens_mm", lens0))
    cam_data.lens = lens0
    comp = shot.get("composition", {})
    sx, sy = comp.get("subject_screen_pos", (0.5, 0.5))
    cam_data.shift_y = sy - 0.5
    cam_data.shift_x = -(sx - 0.5) * ctx.width / ctx.height
    mv = shot["movement"]
    f0 = ctx.frame(shot["start_s"])
    f1 = ctx.frames if is_last else ctx.frame(shot["end_s"]) - 1
    if f1 < f0:
        raise BuildError(f"shot {shot['id']} covers no frames ({shot['start_s']}-{shot['end_s']} s)")
    follow = mv.get("follow_target")
    look0 = follow or shot["start"]["look_at"]
    look1 = follow or end["look_at"]
    roll0 = float(shot["start"].get("roll_deg", 0.0))
    roll1 = float(end.get("roll_deg", roll0))
    span = max(shot["end_s"] - shot["start_s"], 1e-6)
    p0, p1 = Vector(shot["start"]["position"]), Vector(end["position"])
    dof = shot.get("dof", {"enabled": False})
    focus_obj = None
    if dof.get("enabled"):
        cam_data.dof.use_dof = True
        cam_data.dof.aperture_fstop = float(dof.get("f_stop", 4.0))
        ft = dof.get("focus_target")
        if ft:
            rig = ctx.characters.get(ft)
            focus_obj = rig.aim if rig is not None else ctx.resolve(ft)
            if focus_obj is None:
                raise BuildError(f"shot {shot['id']} focus_target '{ft}' does not exist")
            if not dof.get("rack_to"):
                cam_data.dof.focus_object = focus_obj
    rack = ctx.resolve(dof["rack_to"]) if dof.get("rack_to") else None
    if dof.get("rack_to") and rack is None:
        raise BuildError(f"shot {shot['id']} rack_to '{dof['rack_to']}' does not exist")
    for f in range(f0, f1 + 1):
        t = (f - 1) / ctx.fps
        u = ease(mv, (t - shot["start_s"]) / span)
        scene.frame_set(f)
        a0 = look_point(ctx, look0, f)
        a1 = look_point(ctx, look1, f)
        if mv["type"] == "orbit":
            pos = _orbit_position(p0, p1, a0.lerp(a1, u), u)
        else:
            pos = p0.lerp(p1, u)
        d0, d1 = (a0 - pos), (a1 - pos)
        if d0.length < 1e-6 or d1.length < 1e-6:
            raise BuildError(f"shot {shot['id']}: camera sits on its look-at point at frame {f}")
        direction = _slerp_dir(d0.normalized(), d1.normalized(), u)
        dist = d0.length + (d1.length - d0.length) * u
        cam.location = pos
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = _look_rotation(direction, roll0 + (roll1 - roll0) * u)
        target.location = pos + direction * dist
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        target.keyframe_insert("location", frame=f)
        if lens1 != lens0:
            cam_data.lens = lens0 + (lens1 - lens0) * u
            cam_data.keyframe_insert("lens", frame=f)
        if rack is not None and focus_obj is not None:
            fa = (focus_obj.matrix_world.translation - pos).length
            fb = (rack.matrix_world.translation - pos).length
            cam_data.dof.focus_distance = fa + (fb - fa) * u
            cam_data.dof.keyframe_insert("focus_distance", frame=f)
    con = cam.constraints.new("DAMPED_TRACK")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    shake = mv.get("shake") or ({"amplitude": 0.25, "frequency_hz": 1.5} if mv["type"] == "handheld" else None)
    if shake and shake.get("amplitude", 0) > 0:
        _add_shake(cam, target, f0, f1, float(shake["amplitude"]), float(shake.get("frequency_hz", 1.5)), ctx.fps,
                   ctx.seed("shake", shot["id"]))
    marker = scene.timeline_markers.new(shot["id"], frame=f0)
    marker.camera = cam
    cam["studio_shot"] = shot["id"]
    cam["studio_frames"] = [f0, f1]
    ctx.register(shot["id"], cam)
    res.info(f"{shot['id']}: {mv['type']} {lens0:g}->{lens1:g} mm, frames {f0}-{f1}, look {look0} -> {look1}"
             f"{', DOF f/' + str(dof.get('f_stop')) if dof.get('enabled') else ''}{', shake' if shake else ''}")
    return cam


def _add_shake(cam, target, f0: int, f1: int, amplitude: float, freq: float, fps: int, seed: int) -> None:
    from ..lib.common import fcurves_of
    for obj, strength in ((target, 0.06 * amplitude), (cam, 0.02 * amplitude)):
        for fc in fcurves_of(obj):
            if fc.data_path != "location":
                continue
            mod = fc.modifiers.new("NOISE")
            mod.strength = strength
            mod.scale = max(1.0, fps / max(freq, 0.01))
            mod.phase = (seed % 997) + fc.array_index * 13
            mod.use_restricted_range = True
            mod.frame_start, mod.frame_end = f0, f1
            mod.blend_in = mod.blend_out = min(6.0, (f1 - f0) / 4)
