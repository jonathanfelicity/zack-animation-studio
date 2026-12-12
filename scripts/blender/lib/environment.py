"""environment pass: world, recipe set and atmosphere from design/environments.json.

The scene's environment is the entry whose `scenes` list holds the scene id (matching the
storyboard's environment.ref when there is one). A `variants` entry named after the scene id
overrides recipe params for that scene. All top-level environment objects are parented to
an empty `sNN__env__<ref>`.
"""
from __future__ import annotations

import bpy

from ..environments import REGISTRY, elements
from .common import BuildError, new_empty
from .context import ROOT, BuildContext, PassResult, load_json


def scene_environment(ctx: BuildContext) -> dict:
    envs = ctx.docs["environments"].get("environments", [])
    sb = ctx.storyboard_scene() or {}
    ref = (sb.get("environment") or {}).get("ref")
    hits = [e for e in envs if ctx.scene_id in e.get("scenes", [])]
    if ref:
        named = [e for e in hits if e["ref"] == ref]
        if not named:
            raise BuildError(f"storyboard environment '{ref}' for {ctx.scene_id} is not in design/environments.json "
                             f"with this scene listed")
        return named[0]
    if not hits:
        raise BuildError(f"no environment in design/environments.json lists {ctx.scene_id}")
    return hits[0]


def definition_of(entry: dict) -> dict:
    if "definition" in entry:
        return dict(entry["definition"])
    path = ROOT / "assets" / "environments" / entry["library_id"] / "environment.json"
    if not path.exists():
        raise BuildError(f"library environment missing: assets/environments/{entry['library_id']}/environment.json")
    return load_json(path)


def run(ctx: BuildContext, res: PassResult) -> None:
    entry = scene_environment(ctx)
    defn = definition_of(entry)
    build = defn.get("build", {})
    method = build.get("method")
    if method not in ("procedural_bpy", "geometry_nodes", "mixed"):
        raise BuildError(f"environment build method '{method}' is not supported by the scene builder "
                         f"(procedural_bpy | geometry_nodes | mixed with a recipe)")
    recipe = build.get("recipe")
    if recipe not in REGISTRY:
        raise BuildError(f"unknown environment recipe '{recipe}' (implemented: {', '.join(sorted(REGISTRY))})")
    params = dict(build.get("params", {}))
    for variant in entry.get("variants", []):
        if variant.get("name") == ctx.scene_id:
            params.update(variant.get("changes", {}))
            res.info(f"variant '{variant['name']}' applied: {sorted(variant.get('changes', {}))}")
    seed = int(build.get("seed", ctx.seed("environment")))
    before = set(bpy.data.objects)
    elements.build_world(ctx, defn["world"])
    REGISTRY[recipe](ctx, defn, params, seed, res)
    elements.apply_atmosphere(ctx, defn.get("atmosphere"), res)
    root = new_empty(ctx.name("env", entry["ref"]), ctx.colls["ENV"], size=0.5, display="PLAIN_AXES")
    for obj in set(bpy.data.objects) - before:
        if obj.parent is None and obj is not root and ctx.colls["ENV"] in obj.users_collection:
            obj.parent = root
    ctx.register(entry["ref"], root)
    ctx.env_info = {"ref": entry["ref"], "recipe": recipe, "world": defn["world"].get("type"),
                    "atmosphere": (defn.get("atmosphere") or {}).get("type", "none"), "seed": seed,
                    "vacuum": (defn.get("atmosphere") or {}).get("type", "none") == "none"
                    and defn.get("category") in ("space", "planet_surface")}
    res.info(f"environment '{entry['ref']}' via recipe {recipe}, world {defn['world'].get('type')}, seed {seed}")
