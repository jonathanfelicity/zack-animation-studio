"""animation pass: apply every track of plans/animation.json for this scene.

Order (each stage reads the result of the previous one):
 1. character keys: root/IK/fingers/bone keyframes, shape keys, breathing, poses
 2. holds (`constraint` tracks): props keyed at the hand grip until release
 3. object procedurals and keyframes (falls start where the hold left the prop)
 4. look-at switches (they may follow falling props)
 5. ghost trails and particle physics (they sample the final motion)
Tracks whose target is created by the vfx pass (e.g. measure_line, earth_atmosphere_glow) are
deferred and applied by run_deferred() after it. Unsupported types fail loudly:
mixamo_clip needs a Mixamo rig and a registered clip (procedural rigs are custom);
physics supports `particles` only (closed-form ballistic bursts).
"""
from __future__ import annotations

import math

from ..animation import character as charanim
from ..animation import recipes
from ..cameras import planned_position
from ..lib.common import BuildError
from ..vfx import ballistic_burst, ghost_trail
from .context import BuildContext, PassResult

CHAR_STAGE, HOLD_STAGE, OBJECT_STAGE, LOOK_STAGE, TRAIL_STAGE = range(5)


def _stage(ctx, track) -> int:
    ttype = track["type"]
    recipe = (track.get("procedural") or {}).get("recipe")
    if ttype == "constraint":
        return HOLD_STAGE
    if ttype == "procedural" and recipe == "look_at_switch":
        return LOOK_STAGE
    if (ttype == "procedural" and recipe == "ghost_trail") or ttype == "physics":
        return TRAIL_STAGE
    rig, _ = charanim.split_target(ctx, track["target"])
    if ttype == "shape_key" or rig is not None:
        return CHAR_STAGE
    return OBJECT_STAGE


def point_of(ctx):
    def fn(target, t, frame):
        if isinstance(target, (list, tuple)):
            from mathutils import Vector
            return Vector(target)
        if target == "camera":
            pos = planned_position(ctx, t)
            if pos is None:
                raise BuildError("look_at 'camera' but the scene has no shots")
            return pos
        rig = ctx.characters.get(target)
        if rig is not None:
            return rig.aim.matrix_world.translation.copy()
        obj = ctx.resolve(target)
        if obj is None:
            raise BuildError(f"look_at target '{target}' does not exist in {ctx.scene_id}")
        return obj.matrix_world.translation.copy()
    return fn


def apply_track(ctx: BuildContext, track: dict, res: PassResult, holds: list) -> bool:
    """Returns False when the target does not exist yet (deferred to after the vfx pass)."""
    ttype = track["type"]
    target = track["target"]
    if ttype == "mixamo_clip":
        raise BuildError(f"{track['id']}: mixamo_clip '{track.get('clip')}' needs a Mixamo-rigged character and a "
                         f"registered clip; procedural rigs are custom (use breathing_idle / pose / keyframes)")
    rig, sub = charanim.split_target(ctx, target)
    if ttype == "shape_key":
        if rig is None:
            raise BuildError(f"{track['id']}: shape_key target '{target}' is not a character in this scene")
        charanim.apply_shape_key(ctx, rig, track, res)
        return True
    if ttype == "physics":
        _physics(ctx, track, res)
        return True
    if ttype == "procedural":
        recipe = track["procedural"]["recipe"]
        if recipe == "ghost_trail":
            return _ghost_trail(ctx, track, res)
        if rig is not None and sub is None:
            if recipe == "look_at_switch":
                charanim.look_at_switch(ctx, rig, track, res, point_of(ctx))
                return True
            if recipe in charanim.CHARACTER_RECIPES:
                charanim.CHARACTER_RECIPES[recipe](ctx, rig, track, res)
                return True
            if recipe in recipes.OBJECT_RECIPES:
                recipes.OBJECT_RECIPES[recipe](ctx, rig.armature, track, res)
                return True
            raise BuildError(f"{track['id']}: unknown character recipe '{recipe}'")
        obj = ctx.resolve(target)
        if obj is None:
            return False
        if recipe not in recipes.OBJECT_RECIPES:
            raise BuildError(f"{track['id']}: unknown procedural recipe '{recipe}' "
                             f"(implemented: {', '.join(sorted(recipes.OBJECT_RECIPES))}, look_at_switch, pose, "
                             f"tumble, ghost_trail)")
        recipes.OBJECT_RECIPES[recipe](ctx, obj, track, res)
        return True
    if ttype == "constraint":
        obj = ctx.resolve(target)
        if obj is None:
            raise BuildError(f"{track['id']}: constraint target '{target}' does not exist")
        holds.append((track, obj))
        return True
    if ttype in ("keyframes", "path_follow"):
        if rig is not None:
            charanim.apply_keyframes(ctx, rig, sub, track, res)
            return True
        obj = ctx.resolve(target)
        if obj is None:
            return False
        _object_keyframes(ctx, obj, track, res)
        return True
    raise BuildError(f"{track['id']}: track type '{ttype}' not supported")


def _object_keyframes(ctx, obj, track, res) -> None:
    ks = track["keyframes"]
    done = []
    if any("location" in k for k in ks):
        recipes.keyframe_track(ctx, obj, "location", track)
        done.append("location")
    if any("rotation_deg" in k for k in ks):
        recipes.keyframe_track(ctx, obj, "rotation_euler", track, lambda v: [math.radians(a) for a in v])
        done.append("rotation")
    if any("scale" in k for k in ks):
        recipes.keyframe_track(ctx, obj, "scale", track)
        done.append("scale")
    if any("value" in k for k in ks):
        path = obj.get("studio_value_path")
        if not path:
            raise BuildError(f"{track['id']}: '{obj.name}' has no animatable value (studio_value_path)")
        if path.startswith("data."):
            recipes.keyframe_track(ctx, obj.data, path[5:], track)
        else:
            recipes.keyframe_track(ctx, obj, path, track)
        done.append(f"value->{path}")
    res.info(f"{track['id']}: {obj.name} keys {', '.join(done)} ({len(ks)})")


def _ghost_trail(ctx, track, res) -> bool:
    p = recipes.params_of(track)
    sources = p.get("sources") or [track["target"]]
    interval = max(1, round(float(p.get("lag_s", 0.2)) * ctx.fps)) if "lag_s" in p else int(p.get("interval_frames", 6))
    made = []
    for src in sources:
        obj = ctx.resolve(src)
        if obj is None:
            raise BuildError(f"{track['id']}: ghost_trail source '{src}' does not exist")
        made += ghost_trail(ctx.scene, ctx.scene_id, obj, float(track["start_s"]), float(track["end_s"]), 1, ctx.fps,
                            copies=int(p.get("copies", 3)), interval_frames=interval, alphas=p.get("alphas"))
    if made:
        ctx.register(track["target"], made[0], ("ghost_trails",))
    res.info(f"{track['id']}: ghost trail x{p.get('copies', 3)} every {interval} frames on {', '.join(sources)}")
    return True


def _physics(ctx, track, res) -> None:
    phys = track["physics"]
    if phys["kind"] != "particles":
        raise BuildError(f"{track['id']}: physics kind '{phys['kind']}' not implemented (particles only)")
    p = dict(phys.get("params") or {})
    t_emit = float(p.get("emit_at_s", track["start_s"]))
    emitter = p.get("emitter")
    if emitter:
        obj = ctx.resolve(emitter) or ctx.resolve(str(emitter).split()[0])
        if obj is None:
            raise BuildError(f"{track['id']}: particle emitter '{emitter}' does not exist")
        ctx.scene.frame_set(ctx.frame(t_emit))
        origin = obj.matrix_world.translation.copy()
        origin.z = float(p.get("ground_z", 0.0))
    elif "location" in p:
        from mathutils import Vector
        origin = Vector(p["location"])
    else:
        raise BuildError(f"{track['id']}: particles need params.emitter or params.location")
    g = float(p.get("gravity", 9.81))
    life = p.get("lifetime_s")
    count = int(p.get("count", 60))
    colors = p.get("colors") or (["#6B4A2F", "#5E8C3A"] if g > 5 else ["#8C8A86"])
    name = track["target"]
    per = max(1, count // len(colors))
    for i, col in enumerate(colors):
        ballistic_burst(ctx.scene, ctx.scene_id, f"{name}{'' if len(colors) == 1 else i + 1}", origin, t_emit,
                        float(track["end_s"]), 1, ctx.fps, count=per, speed=float(p.get("velocity_mps", p.get("speed_mps", 1.0))),
                        gravity=g, time_scale=float(p.get("time_scale", 1.0)), lifetime_s=float(life) if life else None,
                        color=col, seed=ctx.seed("burst", name, i) % 1000)
    ctx.register(name, ctx.resolve(f"{name}{'' if len(colors) == 1 else 1}"))
    res.info(f"{track['id']}: {count} ballistic particles '{name}' at {tuple(round(v, 2) for v in origin)} "
             f"t={t_emit} s, g={g}{', fade ' + str(life) + ' s' if life else ''}")


def run(ctx: BuildContext, res: PassResult) -> None:
    sc = ctx.scene_entry("animation")
    if sc is None:
        raise BuildError(f"plans/animation.json has no scene {ctx.scene_id}")
    tracks = sorted(sc["tracks"], key=lambda t: (_stage(ctx, t), t["start_s"], t["id"]))
    ctx.applied_tracks = []
    holds: list = []
    hold_done = False
    for track in tracks:
        if _stage(ctx, track) > HOLD_STAGE and not hold_done:
            if holds:
                charanim.bake_holds(ctx, holds, res)
            hold_done = True
        if apply_track(ctx, track, res, holds):
            if track["type"] != "constraint":
                ctx.applied_tracks.append(track["id"])
        else:
            ctx.deferred_tracks.append(track)
            res.info(f"{track['id']}: target '{track['target']}' comes from the vfx pass; applied after it")
    if holds and not hold_done:
        charanim.bake_holds(ctx, holds, res)
    ctx.applied_tracks += [t["id"] for t, _ in holds]
    ctx.scene.frame_set(1)


def run_deferred(ctx: BuildContext, res: PassResult) -> None:
    for track in ctx.deferred_tracks:
        if not apply_track(ctx, track, res, []):
            raise BuildError(f"{track['id']}: target '{track['target']}' does not exist after the vfx pass")
        ctx.applied_tracks.append(track["id"])
    ctx.deferred_tracks = []
    ctx.scene.frame_set(1)
