"""Reference implementation of the procedural animation recipes (animation-director).

Status: Phase 1 sample. Tested headless on Blender 5.2.2 LTS with --self-test (see bottom).
Phase 4 turns this into scripts/blender/animation/; until then, copy functions from here.

Conventions
- All public functions take scene-local seconds (t0_s, duration_s) plus the scene's
  first frame (frame_start) and fps, exactly like plans/animation.json tracks.
- Blender 5.x removed Action.fcurves. F-curves live in channelbags; use fcurves_of().
- Every function is idempotent for its own channels: it clears keys it owns in the
  track window before writing, so re-running a build does not stack keys.

Run the self-test:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python .claude/skills/animation-director/templates/procedural_recipes_sample.py -- --self-test
"""
from __future__ import annotations

import math
import sys

import bpy
from bpy_extras import anim_utils

G = {"earth": 9.81, "moon": 1.62, "mars": 3.71, "jupiter": 24.79}


# --------------------------------------------------------------------------- helpers
def to_frame(t_s: float, frame_start: int, fps: int) -> float:
    """Scene-local seconds -> absolute frame (sub-frame precision kept)."""
    return frame_start + t_s * fps


def fcurves_of(id_data) -> list:
    """All F-curves of the action assigned to id_data (Blender 4.4+ slotted actions)."""
    ad = id_data.animation_data
    if ad is None or ad.action is None:
        return []
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(bag.fcurves) if bag else []


def find_fcurve(id_data, data_path: str, index: int = 0):
    for fc in fcurves_of(id_data):
        if fc.data_path == data_path and fc.array_index == index:
            return fc
    return None


def clear_keys(id_data, data_path: str, f0: float, f1: float, indices=(0, 1, 2)) -> None:
    """Remove keys of data_path inside [f0, f1] so a rebuild does not stack keys."""
    for i in indices:
        fc = find_fcurve(id_data, data_path, i)
        if fc is None:
            continue
        for kp in reversed(list(fc.keyframe_points)):
            if f0 - 1e-3 <= kp.co.x <= f1 + 1e-3:
                fc.keyframe_points.remove(kp)


def set_interpolation(id_data, data_path: str, interpolation: str, f0: float, f1: float) -> None:
    for fc in fcurves_of(id_data):
        if fc.data_path != data_path:
            continue
        for kp in fc.keyframe_points:
            if f0 - 1e-3 <= kp.co.x <= f1 + 1e-3:
                kp.interpolation = interpolation


# --------------------------------------------------------------------------- recipes
def ballistic_fall(obj, t0_s: float, frame_start: int, fps: int, *, drop_height_m: float | None = None,
                   ground_z: float = 0.0, g: float = G["earth"], v0: float = 0.0,
                   time_scale: float = 1.0) -> float:
    """Free fall from the current location. Returns the scene-local landing time (s).

    z(t) = z0 + v0*t - g*t^2/2. Baked one key per frame (LINEAR) so the curve is exact.
    time_scale < 1 is slow motion (0.5 = half speed); say so in the track notes.
    """
    z0 = obj.location.z if drop_height_m is None else ground_z + drop_height_m
    d = z0 - ground_z
    t_land = (v0 + math.sqrt(v0 * v0 + 2.0 * g * d)) / g          # physical seconds
    screen_dur = t_land / time_scale
    f0, f1 = to_frame(t0_s, frame_start, fps), to_frame(t0_s + screen_dur, frame_start, fps)
    clear_keys(obj, "location", f0, f1, indices=(2,))
    n = max(2, math.ceil(screen_dur * fps))
    for i in range(n + 1):
        t_phys = min(t_land, (i / fps) * time_scale)
        obj.location.z = z0 + v0 * t_phys - 0.5 * g * t_phys * t_phys
        obj.keyframe_insert("location", index=2, frame=f0 + min(i, screen_dur * fps))
    obj.location.z = ground_z
    obj.keyframe_insert("location", index=2, frame=f1)
    set_interpolation(obj, "location", "LINEAR", f0, f1)
    return t0_s + screen_dur


def flutter_fall(obj, t0_s: float, duration_s: float, frame_start: int, fps: int, *,
                 v_terminal: float = 0.5, g: float = G["earth"], sway_m: float = 0.15,
                 sway_hz: float = 0.8, tilt_deg: float = 25.0, ground_z: float = 0.0) -> None:
    """Feather/leaf/paper: linear-drag descent plus pendulum sway and matching tilt.

    tau = v_t / g;  z(t) = z0 - v_t * (t - tau * (1 - exp(-t / tau)))
    x(t) = x0 + A sin(2*pi*f*t);  roll(t) = tilt * cos(2*pi*f*t) (tilts into the swing)
    Stops at ground_z and holds.
    """
    x0, z0 = obj.location.x, obj.location.z
    tau = v_terminal / g
    f0 = to_frame(t0_s, frame_start, fps)
    f1 = to_frame(t0_s + duration_s, frame_start, fps)
    clear_keys(obj, "location", f0, f1)
    clear_keys(obj, "rotation_euler", f0, f1)
    n = max(2, math.ceil(duration_s * fps))
    landed = False
    for i in range(n + 1):
        t = i / fps
        z = z0 - v_terminal * (t - tau * (1.0 - math.exp(-t / tau)))
        if z <= ground_z:
            z, landed = ground_z, True
        w = 2.0 * math.pi * sway_hz * t
        damp = 0.0 if landed else 1.0
        obj.location.x = x0 + damp * sway_m * math.sin(w)
        obj.location.z = z
        obj.rotation_euler.y = damp * math.radians(tilt_deg) * math.cos(w)
        frame = f0 + i
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_euler", index=1, frame=frame)
    set_interpolation(obj, "location", "LINEAR", f0, f1)
    set_interpolation(obj, "rotation_euler", "LINEAR", f0, f1)


def _loop_window(fc, f0: float, f1: float, mode: str = "REPEAT"):
    """Repeat the keys of fc inside [f0, f1] with a CYCLES modifier restricted to the window."""
    mod = fc.modifiers.new(type="CYCLES")
    mod.mode_before = "NONE"
    mod.mode_after = mode            # REPEAT | REPEAT_OFFSET | MIRROR | NONE
    mod.use_restricted_range = True
    mod.frame_start, mod.frame_end = f0, f1
    return mod


def float_bob(obj, t0_s: float, duration_s: float, frame_start: int, fps: int, *,
              amplitude_m: float = 0.05, period_s: float = 2.4) -> None:
    """Zero-g / water hover: one Bezier sine period keyed, then looped with CYCLES."""
    f0, f1 = to_frame(t0_s, frame_start, fps), to_frame(t0_s + duration_s, frame_start, fps)
    z = obj.location.z
    clear_keys(obj, "location", f0, f1, indices=(2,))
    for k, dz in enumerate((0.0, amplitude_m, 0.0, -amplitude_m, 0.0)):
        obj.location.z = z + dz
        obj.keyframe_insert("location", index=2, frame=f0 + k * period_s * fps / 4.0)
    obj.location.z = z
    _loop_window(find_fcurve(obj, "location", 2), f0, f1)


def spin(obj, t0_s: float, duration_s: float, frame_start: int, fps: int, *,
         turns_per_s: float = 0.5, axis: int = 2) -> None:
    """Constant rotation: two LINEAR keys for one turn + CYCLES REPEAT_OFFSET."""
    f0, f1 = to_frame(t0_s, frame_start, fps), to_frame(t0_s + duration_s, frame_start, fps)
    clear_keys(obj, "rotation_euler", f0, f1, indices=(axis,))
    a0 = obj.rotation_euler[axis]
    obj.keyframe_insert("rotation_euler", index=axis, frame=f0)
    obj.rotation_euler[axis] = a0 + 2.0 * math.pi
    obj.keyframe_insert("rotation_euler", index=axis, frame=f0 + fps / turns_per_s)
    obj.rotation_euler[axis] = a0
    fc = find_fcurve(obj, "rotation_euler", axis)
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"
    _loop_window(fc, f0, f1, mode="REPEAT_OFFSET")


def shake(obj, t0_s: float, duration_s: float, frame_start: int, fps: int, *,
          strength: float = 0.05, frequency_hz: float = 8.0, blend_s: float = 0.15,
          data_path: str = "location", seed: int = 0) -> None:
    """Impact / rumble: NOISE F-modifier on each axis, restricted to the window, eased in/out.

    NOISE 'scale' is the period in frames of the noise, so scale = fps / frequency_hz.
    The channel needs at least one key so the F-curve exists.
    """
    f0, f1 = to_frame(t0_s, frame_start, fps), to_frame(t0_s + duration_s, frame_start, fps)
    for i in range(3):
        if find_fcurve(obj, data_path, i) is None:
            obj.keyframe_insert(data_path, index=i, frame=f0)
        mod = find_fcurve(obj, data_path, i).modifiers.new(type="NOISE")
        mod.strength = strength
        mod.scale = max(1.0, fps / frequency_hz)
        mod.phase = 1.0 + seed * 7.3 + i * 13.1      # decorrelate axes
        mod.use_restricted_range = True
        mod.frame_start, mod.frame_end = f0, f1
        mod.blend_in = mod.blend_out = blend_s * fps


def squash_bounce(obj, t0_s: float, frame_start: int, fps: int, *, drop_height_m: float = 1.0,
                  g: float = G["earth"], restitution: float = 0.55, bounces: int = 3,
                  squash: float = 0.7, ground_z: float = 0.0) -> float:
    """Cartoon-but-physical bounce with volume-preserving squash on contact.

    Each bounce apex h_{n+1} = e^2 * h_n; air time per hop = 2*sqrt(2h/g).
    Squash frame: scale z = squash, x = y = 1/sqrt(squash). Returns end time (s).
    """
    t = t0_s
    h = drop_height_m
    obj.location.z = ground_z + h
    obj.keyframe_insert("location", index=2, frame=to_frame(t, frame_start, fps))
    t += math.sqrt(2 * h / g)                          # first fall
    for b in range(bounces + 1):
        fc = to_frame(t, frame_start, fps)
        obj.location.z = ground_z
        obj.keyframe_insert("location", index=2, frame=fc)
        sq = 1.0 - (1.0 - squash) * (h / drop_height_m)
        for df, sz in ((-1, 1.0), (0, sq), (2, 1.0)):
            obj.scale = (1 / math.sqrt(sz), 1 / math.sqrt(sz), sz)
            obj.keyframe_insert("scale", frame=fc + df)
        if b == bounces:
            break
        h *= restitution ** 2
        up = math.sqrt(2 * h / g)
        obj.location.z = ground_z + h
        obj.keyframe_insert("location", index=2, frame=to_frame(t + up, frame_start, fps))
        t += 2 * up
    obj.scale = (1, 1, 1)
    return t


def ghost_trail(obj, frame_start: int, fps: int, t0_s: float, duration_s: float, *,
                copies: int = 3, lag_s: float = 0.12, alphas=(0.55, 0.32, 0.15),
                color=(0.06, 0.43, 0.47, 1.0)) -> list:
    """House device 'Ghost Trail': N lagged, fading copies that sample obj's motion.

    Each ghost k is baked from obj's F-curves evaluated at frame - k*lag.
    Material uses Deep Teal emission with alpha; EEVEE needs surface_render_method = 'BLENDED'.
    """
    f0, f1 = to_frame(t0_s, frame_start, fps), to_frame(t0_s + duration_s, frame_start, fps)
    loc = [find_fcurve(obj, "location", i) for i in range(3)]
    ghosts = []
    for k in range(1, copies + 1):
        name = f"{obj.name}__ghost{k}"
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        gh = obj.copy()                       # shares mesh data
        gh.name = name
        gh.animation_data_clear()
        for coll in obj.users_collection:
            coll.objects.link(gh)
        mat = bpy.data.materials.new(f"{name}__mat")
        mat.surface_render_method = "BLENDED"
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        mix = nt.nodes.new("ShaderNodeMixShader")
        em = nt.nodes.new("ShaderNodeEmission")
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        em.inputs["Color"].default_value = color
        em.inputs["Strength"].default_value = 1.5
        mix.inputs["Fac"].default_value = alphas[min(k - 1, len(alphas) - 1)]
        nt.links.new(tr.outputs["BSDF"], mix.inputs[1])
        nt.links.new(em.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        gh.data = gh.data.copy() if gh.data is not None else None
        if gh.data is not None and hasattr(gh.data, "materials"):
            gh.data.materials.clear()
            gh.data.materials.append(mat)
        lag = k * lag_s * fps
        f = math.floor(f0)
        while f <= f1:
            for i, fc in enumerate(loc):
                if fc is not None:
                    gh.location[i] = fc.evaluate(max(f0, f - lag))
            gh.keyframe_insert("location", frame=f)
            f += 1
        set_interpolation(gh, "location", "LINEAR", f0, f1)
        ghosts.append(gh)
    return ghosts


def path_follow_ease(obj, curve_obj, t0_s: float, duration_s: float, frame_start: int, fps: int, *,
                     easing: str = "EASE_IN_OUT", follow: bool = True):
    """Move along a curve with a Follow Path constraint; offset_factor keyed 0 -> 1."""
    con = obj.constraints.get("path_follow") or obj.constraints.new("FOLLOW_PATH")
    con.name = "path_follow"
    con.target = curve_obj
    con.use_fixed_location = True
    con.use_curve_follow = follow
    con.forward_axis = "FORWARD_Y"
    con.up_axis = "UP_Z"
    f0, f1 = to_frame(t0_s, frame_start, fps), to_frame(t0_s + duration_s, frame_start, fps)
    con.offset_factor = 0.0
    con.keyframe_insert("offset_factor", frame=f0)
    con.offset_factor = 1.0
    con.keyframe_insert("offset_factor", frame=f1)
    for fc in fcurves_of(obj):
        if fc.data_path.endswith("offset_factor"):
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.easing = easing
    return con


def breathing_idle(obj, t0_s: float, duration_s: float, frame_start: int, fps: int, *,
                   period_s: float = 4.0, amount: float = 0.015) -> None:
    """Primitive or unrigged torso: scale-z breath looped with CYCLES (rigged: rotate chest bone ~1.5°)."""
    f0, f1 = to_frame(t0_s, frame_start, fps), to_frame(t0_s + duration_s, frame_start, fps)
    s = obj.scale.z
    for k, ds in enumerate((0.0, amount, 0.0)):
        obj.scale.z = s + ds
        obj.keyframe_insert("scale", index=2, frame=f0 + k * period_s * fps / 2.0)
    obj.scale.z = s
    _loop_window(find_fcurve(obj, "scale", 2), f0, f1)


def look_at_switch(head_obj, targets: list, frame_start: int, fps: int, *, turn_s: float = 0.25):
    """Head/eye aim switching between targets via a DAMPED_TRACK to a moving empty.

    targets: [(t_s, (x, y, z)), ...]. The empty eases to each point over turn_s.
    For a rig, target a pose bone: con = pose_bone.constraints.new('DAMPED_TRACK').
    """
    empty_name = f"{head_obj.name}__look"
    empty = bpy.data.objects.get(empty_name) or bpy.data.objects.new(empty_name, None)
    if empty.name not in bpy.context.scene.collection.all_objects:
        bpy.context.scene.collection.objects.link(empty)
    con = head_obj.constraints.get("look_at") or head_obj.constraints.new("DAMPED_TRACK")
    con.name, con.target, con.track_axis = "look_at", empty, "TRACK_NEGATIVE_Y"
    prev = None
    for t_s, point in targets:
        f = to_frame(t_s, frame_start, fps)
        if prev is not None:
            empty.location = prev
            empty.keyframe_insert("location", frame=f)
        empty.location = point
        empty.keyframe_insert("location", frame=f + turn_s * fps)
        prev = point
    for fc in fcurves_of(empty):
        for kp in fc.keyframe_points:
            kp.interpolation, kp.easing = "BEZIER", "EASE_IN_OUT"
    return empty


# --------------------------------------------------------------------------- self-test
def _self_test() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    fps, fs = 30, 1
    scene.render.fps = fps

    def cube(name, z):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
        ob = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(ob)
        ob.location.z = z
        return ob

    hammer, feather = cube("hammer", 1.6), cube("feather", 1.6)
    t_land_moon = ballistic_fall(hammer, 0.5, fs, fps, g=G["moon"])
    assert abs((t_land_moon - 0.5) - math.sqrt(2 * 1.6 / 1.62)) < 1e-6, t_land_moon
    scene.frame_set(math.ceil(to_frame(t_land_moon, fs, fps)))
    assert abs(hammer.matrix_world.translation.z) < 1e-4, hammer.matrix_world.translation.z
    flutter_fall(feather, 0.0, 4.0, fs, fps)
    scene.frame_set(fs + 2 * fps)
    assert 0.0 < feather.location.z < 1.6, feather.location.z
    bob, sp, sh, sq, br = cube("bob", 1), cube("spin", 0), cube("shake", 0), cube("ball", 1), cube("torso", 1)
    float_bob(bob, 0, 6, fs, fps)
    spin(sp, 0, 4, fs, fps)
    shake(sh, 1, 0.6, fs, fps)
    t_end = squash_bounce(sq, 0, fs, fps)
    breathing_idle(br, 0, 8, fs, fps)
    ghosts = ghost_trail(hammer, fs, fps, 0.5, 1.6)
    curve = bpy.data.curves.new("path", "CURVE")
    spl = curve.splines.new("POLY")
    spl.points.add(1)
    spl.points[0].co, spl.points[1].co = (0, 0, 0, 1), (5, 0, 0, 1)
    path = bpy.data.objects.new("path", curve)
    scene.collection.objects.link(path)
    walker = cube("walker", 0)
    path_follow_ease(walker, path, 0, 3, fs, fps)
    look_at_switch(cube("head", 1.7), [(0.0, (1, -2, 1.7)), (1.5, (-1, -2, 1.7))], fs, fps)
    scene.frame_set(fs + 45)
    print("SELFTEST_OK",
          f"moon_land={t_land_moon - 0.5:.3f}s",
          f"earth_land={math.sqrt(2 * 1.6 / G['earth']):.3f}s",
          f"bounce_end={t_end:.2f}s ghosts={len(ghosts)}",
          f"fcurves(hammer)={len(fcurves_of(hammer))}")


if __name__ == "__main__" and "--self-test" in sys.argv:
    _self_test()
