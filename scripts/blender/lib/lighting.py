"""lighting pass: preset rig + plan overrides, world strength, animated lighting."""
from __future__ import annotations

import math

import bpy
from mathutils import Euler, Vector

from ..lighting.presets import PRESETS, euler_for, light_direction, merged_rig, parse_animated, parse_direction
from .common import BuildError, hex_rgba, new_object
from .context import BuildContext, PassResult


def subject_point(ctx: BuildContext) -> Vector:
    ctx.scene.frame_set(1)
    for rig in ctx.characters.values():
        if not rig.armature.hide_render and rig.aim is not None:
            return rig.aim.matrix_world.translation.copy() - Vector((0, 0, 0.5))
    for obj in ctx.props.values():
        if not obj.hide_render:
            return obj.matrix_world.translation.copy()
    return Vector((0, 0, 1.0))


def first_camera_position(ctx: BuildContext) -> Vector:
    sc = ctx.scene_entry("shots")
    if not sc or not sc.get("shots"):
        return Vector((0, -5, 1.6))
    return Vector(sc["shots"][0]["start"]["position"])


def run(ctx: BuildContext, res: PassResult) -> None:
    plan = ctx.scene_entry("lighting")
    if plan is None:
        raise BuildError(f"plans/lighting.json has no scene {ctx.scene_id}")
    preset = plan["preset"]
    if preset not in PRESETS:
        raise BuildError(f"lighting preset '{preset}' not implemented (have: {', '.join(sorted(PRESETS))})")
    subject = subject_point(ctx)
    camera = first_camera_position(ctx)
    rig = merged_rig(preset, plan.get("lights", []))
    key_side = None
    made: dict[str, bpy.types.Object] = {}
    for spec in rig:
        role = spec["role"]
        name = ctx.name("light", role if role not in made else f"{role}_{sum(r.startswith(role) for r in made) + 1}")
        data = bpy.data.lights.new(name, spec["type"])
        obj = new_object(name, data, ctx.colls["LIGHT"])
        data.energy = float(spec.get("energy", 100))
        data.color = hex_rgba(spec.get("color", "#FFFFFF"))[:3]  # sRGB hex -> scene-linear
        d = parse_direction(spec.get("direction"), role)
        if role in ("key", "sun") and key_side is None:
            key_side = d["side"]
        if d["toward"]:
            other = ctx.resolve(d["toward"])
            if other is None:
                res.warn(f"{name}: direction names '{d['toward']}', which is not in the scene; using defaults", ctx)
                direction = light_direction(d, subject, camera, key_side)
            else:
                direction = (other.matrix_world.translation - subject).normalized()
        else:
            direction = light_direction(d, subject, camera, key_side)
        if "location" in spec:
            obj.location = spec["location"]
        else:
            obj.location = subject + direction * d["dist"]
        if "rotation_deg" in spec:
            obj.rotation_euler = Euler([math.radians(a) for a in spec["rotation_deg"]])
        else:
            obj.rotation_euler = euler_for((Vector(obj.location) - subject).normalized()
                                           if "location" in spec else direction)
        if spec["type"] == "SUN":
            data.angle = math.radians(float(spec.get("angle_deg", 1.0 if preset != "space_hard_sun" else 0.53)))
        elif spec["type"] == "AREA":
            data.shape = "DISK"
            data.size = float(spec.get("size", 1.0))
        else:
            data.shadow_soft_size = float(spec.get("shadow_soft_size", 0.1))
        made[role if role not in made else name.split("__")[-1]] = obj
        res.info(f"{name}: {spec['type']} {data.energy:g} {'W/m2' if spec['type'] == 'SUN' else 'W'} {spec.get('color')} "
                 f"from {tuple(round(v, 2) for v in direction)}"
                 f"{' (plan)' if spec.get('_overridden') else ' (preset)'}")
    world = ctx.scene.world
    if world is not None and "world_strength" in plan:
        bg = world.node_tree.nodes.get("studio_background")
        if bg is not None:
            bg.inputs["Strength"].default_value = float(plan["world_strength"])
            res.info(f"world lighting strength {plan['world_strength']}")
    if plan.get("volumetrics"):
        ctx.scene.eevee.use_volumetric_shadows = True
    anim = parse_animated(plan.get("animated_lighting"))
    if plan.get("animated_lighting"):
        if anim is None:
            res.warn(f"animated_lighting not applied (text not understood): {plan['animated_lighting']!r}", ctx)
        else:
            role = anim["role"] or next(iter(made))
            light = made.get(role)
            if light is None:
                res.warn(f"animated_lighting names role '{role}', which has no light", ctx)
            else:
                for t, e in ((anim["t0"], anim["e0"]), (anim["t1"], anim["e1"])):
                    light.data.energy = e
                    light.data.keyframe_insert("energy", frame=ctx.frame_f(t))
                res.info(f"animated: {light.name} {anim['e0']} -> {anim['e1']} W over {anim['t0']}-{anim['t1']} s")
    ctx.lights = made
