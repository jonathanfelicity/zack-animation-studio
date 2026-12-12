"""props pass: storyboard objects -> procedural props, plus placements and copies.

Each storyboard object `name` with source procedural maps to a recipe in props/library.py
(exact name or alias); anything else fails the build. Placements (plans/animation.json scene
`placements`) set location/rotation, hide objects (`visible: false`, any role) or create
copies (`copy_of`: a new prop of the same recipe, e.g. a replay double). `on_ground: true`
drops the object so its lowest point touches z = location[2].
"""
from __future__ import annotations

import math

import bpy
from mathutils import Euler, Vector

from ..props import library
from .common import BuildError
from .context import BuildContext, PassResult


def lowest_point(obj: bpy.types.Object, rotation_euler) -> float:
    """Min z of the mesh with `rotation_euler` and the object's scale applied (origin at 0)."""
    if obj.type != "MESH" or not obj.data.vertices:
        return 0.0
    rot = Euler(rotation_euler).to_matrix()
    sc = Vector(obj.scale)
    return min((rot @ Vector((v.co.x * sc.x, v.co.y * sc.y, v.co.z * sc.z))).z for v in obj.data.vertices)


def run(ctx: BuildContext, res: PassResult) -> None:
    sb = ctx.storyboard_scene() or {}
    coll = ctx.colls["PROP"]
    recipes: dict[str, str] = {}
    for item in sb.get("objects", []):
        name = item["name"]
        source = item.get("source", "procedural")
        if source != "procedural":
            raise BuildError(f"storyboard object '{name}' has source '{source}'; only procedural props are built")
        recipe = library.resolve_recipe(name)
        if recipe is None:
            raise BuildError(f"unknown prop '{name}' (library: {', '.join(sorted(library.REGISTRY))}; "
                             f"aliases: {', '.join(sorted(library.ALIASES))})")
        obj = library.REGISTRY[recipe](ctx.name("prop", name), coll, ctx.seed("prop", name))
        ctx.props[name] = obj
        ctx.register(name, obj)
        recipes[name] = recipe
        res.info(f"prop {name} <- recipe {recipe} ({len(obj.data.polygons)} faces)")
    sc = ctx.scene_entry("animation") or {}
    for p in sc.get("placements", []):
        target = p["target"]
        if target in ctx.characters:
            continue  # placed by the characters pass
        if p.get("copy_of"):
            src = p["copy_of"]
            if src not in recipes:
                raise BuildError(f"placement copy '{target}' copies '{src}', which is not a storyboard object here")
            obj = library.REGISTRY[recipes[src]](ctx.name("prop", target), coll, ctx.seed("prop", src))
            ctx.props[target] = obj
            ctx.register(target, obj)
            res.info(f"prop {target} = copy of {src}")
        obj = ctx.resolve(target)
        if obj is None:
            raise BuildError(f"placement target '{target}' does not exist in {ctx.scene_id}")
        if "rotation_deg" in p:
            obj.rotation_euler = [math.radians(a) for a in p["rotation_deg"]]
        if "location" in p:
            loc = Vector(p["location"])
            if p.get("on_ground"):
                loc.z -= lowest_point(obj, obj.rotation_euler)
            obj.location = loc
        if p.get("visible") is False:
            obj.hide_render = obj.hide_viewport = True
            for child in obj.children_recursive:
                child.hide_render = child.hide_viewport = True
        res.info(f"placement {target}: loc {tuple(round(v, 3) for v in obj.location)} "
                 f"rot {p.get('rotation_deg', 'kept')} visible {p.get('visible', True)}")
