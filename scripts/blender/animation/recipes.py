"""Procedural animation recipes (animation-director/references/procedural-actions.md).

All recipes take scene-local seconds (plan time) and key the Blender 5.2 channelbag F-curves
through keyframe_insert. Local frame f is at t = (f - 1) / fps. Physics recipes bake one key per
frame (LINEAR) plus exact keys at the release and landing instants, so the curve passes
through the analytic solution at every integer frame:

- ballistic_fall: z(t) = z0 + v0 tau - g tau^2 / 2, tau = (t - t0) * time_scale (constant g,
  no drag). The prop lands when its lowest point reaches ground_z, then tips over onto its side
  (studio_settle_deg) unless params.settle is false.
- flutter_fall: drag-limited fall with linear drag, tau_c = v_t / g,
  z(t) = z0 - v_t (t - tau_c (1 - e^(-t / tau_c))); sway x = A sin(2 pi f t) and a tilt
  oscillation 90 deg out of phase (the feather leans into its swing).
- spin, shake (F-curve NOISE), float_bob, squash_bounce, path_follow_ease, breathing_idle.
"""
from __future__ import annotations

import math

import bpy
from mathutils import Euler, Vector

from ..lib.common import (BuildError, apply_easing, clear_keys, find_fcurve, gn_input_ids, set_all_interp,
                          set_gn_input)


# --------------------------------------------------------------------------- helpers
def fc_value(id_data, data_path: str, index: int, frame: float, default: float) -> float:
    fc = find_fcurve(id_data, data_path, index)
    return fc.evaluate(frame) if fc is not None else default


def vec_at(obj, data_path: str, frame: float) -> Vector:
    cur = getattr(obj, data_path)
    return Vector([fc_value(obj, data_path, i, frame, cur[i]) for i in range(3)])


def key(obj, data_path: str, frame: float, value) -> None:
    setattr(obj, data_path, value)
    obj.keyframe_insert(data_path, frame=frame)


def frames_between(fa: float, fb: float) -> list[float]:
    """Exact fa, every integer frame strictly inside, exact fb."""
    inner = [float(f) for f in range(math.floor(fa) + 1, math.ceil(fb)) if fa + 1e-6 < f < fb - 1e-6]
    return [fa, *inner, fb] if fb > fa + 1e-6 else [fa]


def lowest_point(obj: bpy.types.Object, rotation) -> float:
    if obj.type != "MESH" or not obj.data.vertices:
        return 0.0
    rot = Euler(rotation).to_matrix()
    s = obj.scale
    return min((rot @ Vector((v.co.x * s.x, v.co.y * s.y, v.co.z * s.z))).z for v in obj.data.vertices)


def params_of(track: dict) -> dict:
    return dict((track.get("procedural") or {}).get("params") or {})


def _settle(ctx, obj, f_land: float, time_scale: float, rot0: Vector, loc_land: Vector, ground_z: float,
            params: dict) -> float | None:
    settle = obj.get("studio_settle_deg")
    if not params.get("settle", True) or not settle or not any(abs(a) > 1e-6 for a in settle):
        return None
    dur_s = float(params.get("settle_s", 0.2)) / time_scale
    f_end = f_land + dur_s * ctx.fps
    rot1 = Vector(rot0) + Vector([math.radians(a) for a in settle])
    z1 = ground_z - lowest_point(obj, rot1)
    key(obj, "rotation_euler", f_land, rot0)
    key(obj, "rotation_euler", f_end, rot1)
    key(obj, "location", f_end, Vector((loc_land.x, loc_land.y, z1)))
    for fc_path in ("location", "rotation_euler"):
        for i in range(3):
            fc = find_fcurve(obj, fc_path, i)
            if fc is None:
                continue
            for kp in fc.keyframe_points:
                if abs(kp.co.x - f_land) < 1e-3:
                    kp.interpolation = "QUAD"
                    kp.easing = "EASE_IN"
    return f_end


# --------------------------------------------------------------------------- falls
def ballistic_fall(ctx, obj, track: dict, res) -> dict:
    p = params_of(track)
    g = float(p.get("g", 9.81))
    if g <= 0:
        raise BuildError(f"{track['id']}: ballistic_fall needs g > 0")
    ts = float(p.get("time_scale", 1.0))
    v0 = float(p.get("v0_mps", 0.0))
    vxy = Vector(p.get("v0_xy_mps", (0.0, 0.0)))
    ground = float(p.get("ground_z", 0.0))
    t0 = float(track["start_s"])
    fa = ctx.frame_f(t0)
    loc0 = vec_at(obj, "location", fa)
    rot0 = vec_at(obj, "rotation_euler", fa)
    z_land = ground - lowest_point(obj, rot0)
    drop = loc0.z - z_land
    if drop <= 0:
        raise BuildError(f"{track['id']}: {obj.name} starts at or below the ground (drop {drop:.3f} m)")
    tau = (v0 + math.sqrt(v0 * v0 + 2 * g * drop)) / g
    t_land = t0 + tau / ts
    fb = ctx.frame_f(t_land)
    clear_keys(obj, "location", fa - 1e-3, 1e9)
    clear_keys(obj, "rotation_euler", fa - 1e-3, 1e9)
    for f in frames_between(fa, fb):
        tt = ((f - 1) / ctx.fps - t0) * ts
        z = loc0.z + v0 * tt - 0.5 * g * tt * tt if f < fb else z_land
        key(obj, "location", f, Vector((loc0.x + vxy.x * tt, loc0.y + vxy.y * tt, z)))
    key(obj, "rotation_euler", fa, rot0)
    set_all_interp(obj, "LINEAR", "location", fa, fb)
    loc_land = Vector((loc0.x + vxy.x * tau, loc0.y + vxy.y * tau, z_land))
    f_settled = _settle(ctx, obj, fb, ts, rot0, loc_land, ground, p)
    obj["studio_fall"] = {"track": track["id"], "recipe": "ballistic_fall", "g": g, "time_scale": ts, "t0": t0,
                          "z0": loc0.z, "z_land": z_land, "t_land": t_land, "v0": v0}
    if "drop_height_m" in p and abs(drop - float(p["drop_height_m"])) > 0.05:
        res.warn(f"{track['id']}: actual drop {drop:.3f} m vs plan drop_height_m {p['drop_height_m']} "
                 f"(prop bottom at release vs ground_z)", ctx)
    if abs(t_land - float(track["end_s"])) > 2.0 / ctx.fps:
        res.warn(f"{track['id']}: {obj.name} lands at {t_land:.3f} s, plan end_s {track['end_s']}", ctx)
    res.info(f"{track['id']}: ballistic_fall {obj.name} g={g} x{ts}: {drop:.3f} m in {tau:.3f} s physical, "
             f"lands t={t_land:.3f} s (frame {fb:.2f}){', settles by frame %.1f' % f_settled if f_settled else ''}")
    return {"t_land": t_land, "loc_land": loc_land}


def flutter_fall(ctx, obj, track: dict, res) -> dict:
    p = params_of(track)
    g = float(p.get("g", 9.81))
    vt = float(p.get("v_terminal", 0.5))
    amp = float(p.get("sway_m", 0.15))
    hz = float(p.get("sway_hz", 0.8))
    tilt = math.radians(float(p.get("tilt_deg", 20)))
    ts = float(p.get("time_scale", 1.0))
    ground = float(p.get("ground_z", 0.0))
    axis = {"x": 0, "y": 1}.get(str(p.get("sway_axis", "x")).lower(), 0)
    t0 = float(track["start_s"])
    fa = ctx.frame_f(t0)
    loc0 = vec_at(obj, "location", fa)
    rot0 = vec_at(obj, "rotation_euler", fa)
    z_land = ground - lowest_point(obj, rot0)
    tau_c = vt / g

    def z_at(tt: float) -> float:
        return loc0.z - vt * (tt - tau_c * (1 - math.exp(-tt / tau_c)))

    if z_at(0) <= z_land:
        raise BuildError(f"{track['id']}: {obj.name} starts at or below the ground")
    lo, hi = 0.0, 1.0
    while z_at(hi) > z_land:
        hi *= 2
        if hi > 3600:
            raise BuildError(f"{track['id']}: flutter_fall never lands (v_terminal {vt})")
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if z_at(mid) > z_land else (lo, mid)
    tau = hi
    t_land = t0 + tau / ts
    fb = ctx.frame_f(t_land)
    clear_keys(obj, "location", fa - 1e-3, 1e9)
    clear_keys(obj, "rotation_euler", fa - 1e-3, 1e9)
    last_loc, last_rot = loc0, rot0
    for f in frames_between(fa, fb):
        tt = min(((f - 1) / ctx.fps - t0) * ts, tau)
        ramp = 1 - math.exp(-tt / 0.3)
        z = z_at(tt) if f < fb else z_land
        near = max(0.0, min(1.0, (z - z_land) / 0.25))
        loc = loc0.copy()
        loc[axis] += amp * math.sin(2 * math.pi * hz * tt) * ramp
        loc.z = z
        rot = rot0.copy()
        rot.y += tilt * math.cos(2 * math.pi * hz * tt) * ramp * near
        key(obj, "location", f, loc)
        key(obj, "rotation_euler", f, rot)
        last_loc, last_rot = loc, rot
    set_all_interp(obj, "LINEAR", None, fa, fb)
    f_settled = _settle(ctx, obj, fb, ts, last_rot, last_loc, ground, p)
    obj["studio_fall"] = {"track": track["id"], "recipe": "flutter_fall", "g": g, "v_terminal": vt, "t0": t0,
                          "z0": loc0.z, "z_land": z_land, "t_land": t_land}
    if abs(t_land - float(track["end_s"])) > 2.0 / ctx.fps and t_land < float(track["end_s"]):
        res.info(f"{track['id']}: {obj.name} lands at {t_land:.3f} s and rests until {track['end_s']} s")
    res.info(f"{track['id']}: flutter_fall {obj.name} v_t={vt} m/s, {loc0.z - z_land:.3f} m in {tau:.3f} s, "
             f"lands t={t_land:.3f} s{', settles by frame %.1f' % f_settled if f_settled else ''}")
    return {"t_land": t_land, "loc_land": last_loc}


# --------------------------------------------------------------------------- loops and noise
def spin(ctx, obj, track: dict, res) -> None:
    p = params_of(track)
    turns = float(p.get("turns_per_s", 0.25))
    axis = int(p.get("axis", 2))
    t0, t1 = float(track["start_s"]), float(track["end_s"])
    fa, fb = ctx.frame_f(t0), ctx.frame_f(t1)
    rot = vec_at(obj, "rotation_euler", fa)
    obj.rotation_euler = rot
    obj.keyframe_insert("rotation_euler", index=axis, frame=fa)
    obj.rotation_euler[axis] = rot[axis] + 2 * math.pi * turns * (t1 - t0)
    obj.keyframe_insert("rotation_euler", index=axis, frame=fb)
    set_all_interp(obj, "LINEAR", "rotation_euler", fa, fb)
    res.info(f"{track['id']}: spin {obj.name} {turns} turns/s about axis {axis}")


def shake(ctx, obj, track: dict, res) -> None:
    p = params_of(track)
    strength = float(p.get("strength", 0.05))
    freq = float(p.get("frequency_hz", 2.0))
    blend = float(p.get("blend_s", 0.2)) * ctx.fps
    seed = int(p.get("seed", 0))
    t0, t1 = float(track["start_s"]), float(track["end_s"])
    fa, fb = ctx.frame_f(t0), ctx.frame_f(t1)
    # Geometry-nodes wind (environment grass): drive its modifier inputs instead of the transform.
    for mod in obj.modifiers:
        if mod.type == "NODES" and mod.node_group is not None:
            ids = gn_input_ids(mod)
            if "Wind Strength" in ids:
                set_gn_input(mod, "Wind Strength", strength)
                if "Wind Frequency" in ids:
                    set_gn_input(mod, "Wind Frequency", freq)
                obj.update_tag()
                res.info(f"{track['id']}: shake {obj.name} -> GN wind strength {strength}, {freq} Hz")
                return
    path = p.get("data_path", "location")
    if path not in ("location", "rotation_euler", "scale"):
        raise BuildError(f"{track['id']}: shake data_path '{path}' not supported (location|rotation_euler|scale)")
    for i in range(3):
        if find_fcurve(obj, path, i) is None:
            obj.keyframe_insert(path, index=i, frame=fa)
        fc = find_fcurve(obj, path, i)
        mod = fc.modifiers.new("NOISE")
        mod.strength = strength
        mod.scale = max(1.0, ctx.fps / max(freq, 0.01))
        mod.phase = seed * 7.0 + i * 13.0
        mod.use_restricted_range = True
        mod.frame_start, mod.frame_end = fa, fb
        mod.blend_in = mod.blend_out = min(blend, (fb - fa) / 2)
    res.info(f"{track['id']}: shake {obj.name}.{path} strength {strength} at {freq} Hz (F-curve noise)")


def _bake(ctx, obj, track: dict, fn) -> None:
    t0, t1 = float(track["start_s"]), float(track["end_s"])
    for f in frames_between(ctx.frame_f(t0), ctx.frame_f(t1)):
        fn(f, (f - 1) / ctx.fps - t0)


def float_bob(ctx, obj, track: dict, res) -> None:
    p = params_of(track)
    amp = float(p.get("amplitude_m", 0.05))
    period = float(p.get("period_s", 2.0))

    def step(f, tt):
        base = vec_at(obj, "location", f)
        base.z += amp * math.sin(2 * math.pi * tt / period)
        key(obj, "location", f, base)
    _bake(ctx, obj, track, step)
    res.info(f"{track['id']}: float_bob {obj.name} +-{amp} m every {period} s")


def squash_bounce(ctx, obj, track: dict, res) -> None:
    p = params_of(track)
    h0 = float(p.get("height_m", 0.5))
    restitution = float(p.get("restitution", 0.55))
    g = float(p.get("g", 9.81))
    squash = float(p.get("squash", 0.25))
    fa = ctx.frame_f(float(track["start_s"]))
    base = vec_at(obj, "location", fa)
    v = math.sqrt(2 * g * h0)
    segments, t = [], 0.0
    while v > 0.15 and len(segments) < 12:
        dur = 2 * v / g
        segments.append((t, dur, v))
        t += dur
        v *= restitution

    def step(f, tt):
        z, sq = 0.0, 0.0
        for s0, dur, vv in segments:
            if s0 <= tt < s0 + dur:
                u = tt - s0
                z = vv * u - 0.5 * g * u * u
                contact = min(u, dur - u)
                sq = squash * max(0.0, 1 - contact / 0.05) * (vv / segments[0][2])
                break
        key(obj, "location", f, Vector((base.x, base.y, base.z + z)))
        key(obj, "scale", f, Vector((1 + sq * 0.5, 1 + sq * 0.5, 1 - sq)))
    _bake(ctx, obj, track, step)
    res.info(f"{track['id']}: squash_bounce {obj.name} from {h0} m, {len(segments)} bounces")


def path_follow_ease(ctx, obj, track: dict, res) -> None:
    p = params_of(track)
    pts = [Vector(v) for v in p.get("points", [])]
    if len(pts) < 2:
        raise BuildError(f"{track['id']}: path_follow_ease needs params.points (2+ positions)")
    lengths = [0.0]
    for a, b in zip(pts, pts[1:]):
        lengths.append(lengths[-1] + (b - a).length)
    total = lengths[-1]
    from ..cameras.rigs import EASING
    easing = EASING.get(p.get("easing", "ease_in_out"), EASING["ease_in_out"])
    span = float(track["end_s"]) - float(track["start_s"])

    def step(f, tt):
        d = easing(max(0.0, min(1.0, tt / span))) * total
        for i in range(len(pts) - 1):
            if d <= lengths[i + 1] or i == len(pts) - 2:
                seg = max(lengths[i + 1] - lengths[i], 1e-9)
                key(obj, "location", f, pts[i].lerp(pts[i + 1], (d - lengths[i]) / seg))
                break
    _bake(ctx, obj, track, step)
    res.info(f"{track['id']}: path_follow_ease {obj.name} along {len(pts)} points ({total:.2f} m)")


def breathing_object(ctx, obj, track: dict, res) -> None:
    p = params_of(track)
    amount = float(p.get("amount", 0.01))
    period = float(p.get("period_s", 4.0))
    base = Vector(obj.scale)
    _bake(ctx, obj, track, lambda f, tt: key(obj, "scale", f, base * (1 + amount * math.sin(2 * math.pi * tt / period))))
    res.info(f"{track['id']}: breathing_idle {obj.name} (scale) {amount} every {period} s")


OBJECT_RECIPES = {
    "ballistic_fall": ballistic_fall,
    "flutter_fall": flutter_fall,
    "spin": spin,
    "shake": shake,
    "float_bob": float_bob,
    "squash_bounce": squash_bounce,
    "path_follow_ease": path_follow_ease,
    "breathing_idle": breathing_object,
}


def keyframe_track(ctx, id_data, data_path: str, track: dict, convert=lambda v: v, index: int | None = None) -> None:
    """Plan keyframes -> keys on id_data.data_path (with per-key interpolation/easing)."""
    field = {"location": "location", "rotation_euler": "rotation_deg", "scale": "scale"}.get(data_path, "value")
    frames = []
    for k in track["keyframes"]:
        if field not in k:
            raise BuildError(f"{track['id']}: keyframe at t={k['t']} has no '{field}'")
        f = ctx.frame_f(float(k["t"]))
        value = convert(k[field])
        if index is None:
            setattr(id_data, data_path, value) if not data_path.startswith("[") else id_data.__setitem__(data_path[2:-2], value)
            id_data.keyframe_insert(data_path, frame=f)
        else:
            getattr(id_data, data_path)[index] = value
            id_data.keyframe_insert(data_path, index=index, frame=f)
        frames.append((f, k.get("interpolation"), k.get("easing")))
    from ..lib.common import fcurves_of
    for fc in fcurves_of(id_data):
        if fc.data_path != data_path:
            continue
        for kp in fc.keyframe_points:
            for f, interp, ease in frames:
                if abs(kp.co.x - f) < 1e-3:
                    apply_easing(kp, interp, ease)
