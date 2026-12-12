"""vfx pass: plans/vfx.json effects -> house VFX recipes (scripts/blender/vfx/).

Each adapter reads the effect (scene-local start_s/end_s, target, params) and calls a recipe.
Unknown recipes fail the build with the implemented list. After the effects, the animation
tracks that target FX objects (deferred by the animation pass) are applied.
"""
from __future__ import annotations

import bpy
from mathutils import Vector

from ..environments.elements import registered_asset_path
from ..lib.common import HOUSE, BuildError
from ..vfx import air_streaks, ballistic_burst, cutaway_plane, ghost_trail, measure_line, rim_atmosphere
from . import animation as anim_pass
from .context import ROOT, BuildContext, PassResult


def _target(ctx, effect, required=True):
    name = effect.get("target")
    obj = ctx.resolve(name) if name else None
    if required and obj is None:
        raise BuildError(f"{effect['id']}: target '{name}' does not exist in {ctx.scene_id}")
    return obj


def fx_ghost_trail(ctx, e, p, res):
    obj = _target(ctx, e)
    interval = round(float(p["lag_s"]) * ctx.fps) if "lag_s" in p else int(p.get("interval_frames", 6))
    ghosts = ghost_trail(ctx.scene, ctx.scene_id, obj, e["start_s"], e["end_s"], 1, ctx.fps,
                         copies=int(p.get("copies", 3)), interval_frames=max(1, interval),
                         color=p.get("color", HOUSE["bone"]), alphas=p.get("alphas"))
    ctx.register(e["id"], ghosts[0], ("ghost_trail",))
    return f"{len(ghosts)} ghosts of {obj.name} every {interval} frames"


def fx_air_streaks(ctx, e, p, res):
    obj = _target(ctx, e)
    life = p.get("lifetime_frames")
    height = float(p.get("height_m", 0.4))
    speed = float(p.get("speed_mps", height / (life / ctx.fps) if life else 1.2))
    # Defaults tuned on close-ups: thin, pale, half-transparent lines hugging the object read as
    # moving air; thick saturated ones spread wide read as rain.
    streaks = air_streaks(ctx.scene, ctx.scene_id, obj, e["start_s"], e["end_s"], 1, ctx.fps,
                          count=int(p.get("count", 40)), radius=float(p.get("radius_m", 0.09)), height=height,
                          speed=speed, direction=p.get("direction", "+Z"), color=p.get("color", HOUSE["bone"]),
                          thickness=float(p.get("thickness_m", 0.0015)), alpha=float(p.get("alpha", 0.45)),
                          seed=ctx.seed("air", e["id"]) % 1000)
    ctx.register(e["id"], streaks, ("airflow_streaks", "air_streaks"))
    return f"{p.get('count', 40)} streaks {p.get('direction', '+Z')} around {obj.name} at {speed:.2f} m/s"


def fx_regolith_puff(ctx, e, p, res):
    """One burst per source, each at that object's own landing point (params.count is split between them)."""
    sources = p.get("sources") or ([e["target"]] if e.get("target") else [])
    ground_z = float(p.get("ground_z", 0.0))
    if "location" in p:
        origins = [Vector(p["location"])]
    elif sources:
        origins = []
        ctx.scene.frame_set(ctx.frame(e["end_s"]))  # objects are at rest by the end of the effect
        for s in sources:
            obj = ctx.resolve(s)
            if obj is None:
                raise BuildError(f"{e['id']}: dust source '{s}' does not exist")
            o = obj.matrix_world.translation.copy()
            o.z = ground_z
            origins.append(o)
    else:
        raise BuildError(f"{e['id']}: regolith_puff needs a target, params.sources or params.location")
    g = float(p.get("gravity", 9.81 * float(p.get("gravity_scale", 0.165))))
    total = int(p.get("count", 200))
    made = []
    for k, origin in enumerate(origins):
        name = "regolith_puff" if k == 0 else f"regolith_puff_{k + 1}"
        obj = ballistic_burst(ctx.scene, ctx.scene_id, name, origin, e["start_s"], e["end_s"], 1, ctx.fps,
                              count=max(1, total // len(origins)), speed=float(p.get("speed_mps", 0.8)), gravity=g,
                              time_scale=float(p.get("time_scale", 1.0)), color=p.get("color", "#A8A49C"),
                              size=tuple(p.get("grain_size_m", (0.002, 0.007))),
                              seed=ctx.seed("puff", str(k)) % 1000)
        ctx.register(e["id"] if k == 0 else f"{e['id']}_{k + 1}", obj, ("dust", "regolith_puff") if k == 0 else ())
        made.append(tuple(round(v, 2) for v in origin))
    drag = "no drag" if p.get("no_air_drag", True) else "drag ignored"
    return f"{total} grains in {len(made)} burst(s) at {made}, g={g:.2f}, {drag}"


def _font(ctx, res):
    style = ctx.docs.get("style") or {}
    asset = (style.get("captions") or {}).get("font_asset_id")
    if not asset:
        res.warn("measure_line label skipped: design/style.json has no captions.font_asset_id", ctx)
        return None
    try:
        path = registered_asset_path(asset)
    except BuildError as exc:
        res.warn(f"measure_line label skipped: {exc}", ctx)
        return None
    return bpy.data.fonts.load(str(path), check_existing=True)


def fx_measure_line(ctx, e, p, res):
    if "from" not in p or "to" not in p:
        raise BuildError(f"{e['id']}: measure_line needs params.from and params.to (world points)")
    label = p.get("label")
    font = _font(ctx, res) if label else None
    obj = measure_line(ctx.scene, ctx.scene_id, tuple(p["from"]), tuple(p["to"]), e["start_s"], e["end_s"], 1, ctx.fps,
                       draw_s=float(p.get("draw_s", 0.6)), thickness=float(p.get("thickness_m", 0.008)),
                       tick_length=float(p.get("tick_length_m", 0.08)), color=p.get("color", HOUSE["signal_yellow"]),
                       label=label, font=font, label_size=float(p.get("label_size_m", 0.12)),
                       label_offset=tuple(p.get("label_offset", (-0.06, 0.0, 0.0))))
    ctx.register(e["id"], obj, ("measure_line",))
    length = (Vector(p["to"]) - Vector(p["from"])).length
    return f"{length:.2f} m line {p['from']} -> {p['to']}{', label ' + repr(label) if font else ''}"


def fx_rim_atmosphere(ctx, e, p, res):
    obj = _target(ctx, e)
    shell = rim_atmosphere(ctx.scene, ctx.scene_id, obj, color=p.get("color", "#7FB8FF"),
                           thickness=float(p.get("thickness", 0.02)), strength=float(p.get("strength", 3.0)),
                           falloff=float(p.get("falloff", 3.0)))
    from ..vfx.core import window_visibility
    window_visibility(shell, e["start_s"], e["end_s"], 1, ctx.fps)
    ctx.register(e["id"], shell, (f"{e.get('target', 'planet')}_atmosphere_glow", "atmosphere_glow"))
    return f"rim shell on {obj.name} ({p.get('color', '#7FB8FF')}, thickness {p.get('thickness', 0.02)})"


def fx_cutaway_plane(ctx, e, p, res):
    obj = _target(ctx, e)
    plane = cutaway_plane(ctx.scene, ctx.scene_id, obj, e["start_s"], e["end_s"], 1, ctx.fps,
                          axis=p.get("axis", "Z"), sweep_s=float(p.get("sweep_s", 1.0)), solver=p.get("solver", "EXACT"))
    ctx.register(e["id"], plane, ("cutaway_plane",))
    return f"cutaway of {obj.name} along {p.get('axis', 'Z')}"


REGISTRY = {
    "ghost_trail": fx_ghost_trail,
    "air_streaks": fx_air_streaks,
    "regolith_puff": fx_regolith_puff,
    "measure_line": fx_measure_line,
    "rim_atmosphere": fx_rim_atmosphere,
    "cutaway_plane": fx_cutaway_plane,
}


def run(ctx: BuildContext, res: PassResult) -> None:
    sc = ctx.scene_entry("vfx") or {"effects": []}
    for e in sc.get("effects", []):
        recipe = e.get("recipe") or e["type"]
        if recipe not in REGISTRY:
            raise BuildError(f"{e['id']}: vfx recipe '{recipe}' is not implemented "
                             f"(implemented: {', '.join(sorted(REGISTRY))})")
        msg = REGISTRY[recipe](ctx, e, dict(e.get("params") or {}), res)
        ctx.applied_effects.append(e["id"])
        res.info(f"{e['id']}: {recipe}: {msg} [{e['start_s']}-{e['end_s']} s]")
    if not sc.get("effects"):
        res.info("no effects planned for this scene")
    if ctx.deferred_tracks:
        anim_pass.run_deferred(ctx, res)
    ctx.scene.frame_set(1)
