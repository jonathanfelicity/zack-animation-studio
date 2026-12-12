"""Recipes for space and abstract sets: `studio_void`, `gas_giant_bands`, `cloud_deck`.

- studio_void: seamless curved backdrop (procedural-recipes.md §1).
- gas_giant_bands: a banded gas giant seen from space (§5); the planet is scale-faked.
- cloud_deck: descending through a gas giant's cloud decks (atmosphere-and-sky.md §4.3):
  stacked volumetric decks (method "volume") or alpha cards (method "cards", cheap previews).
  There is no ground: gas giants have no surface.
"""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from ..lib.common import new_object, principled
from . import elements as el


def build_studio_void(ctx, definition: dict, params: dict, seed: int, res) -> None:
    coll = ctx.colls["ENV"]
    size = float(params.get("size_m", 40))
    r = float(params.get("cyclorama_radius", 3.0))
    profile = [(-size / 2, 0.0), (size * 0.3 - r, 0.0)]
    for i in range(1, 9):
        a = (math.pi / 2) * i / 8
        profile.append((size * 0.3 - r + r * math.sin(a), r - r * math.cos(a)))
    profile.append((size * 0.3, size * 0.5))
    bm = bmesh.new()
    rows = []
    for y, z in profile:
        rows.append([bm.verts.new((x, y, z)) for x in (-size / 2, size / 2)])
    for a, b in zip(rows, rows[1:]):
        bm.faces.new((a[0], a[1], b[1], b[0]))
    me = bpy.data.meshes.new(f"{ctx.scene_id}__env__cyclorama_mesh")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    cyc = new_object(ctx.name("env", "ground"), me, coll)
    cyc.data.materials.append(principled("mat__void_floor", params.get("color_floor", "#F2EDE4"), roughness=0.8))
    ctx.register("ground", cyc, ("cyclorama",))
    res.info(f"studio_void: {size} m cyclorama, radius {r} m")


def build_gas_giant_bands(ctx, definition: dict, params: dict, seed: int, res) -> None:
    radius = float(params.get("radius_m", 400))
    loc = params.get("location", [0.0, 1500.0, 0.0])
    planet = el.planet_sphere(ctx, ctx.name("env", "planet"), "gas_giant", radius, loc,
                              {k: params[k] for k in ("palette", "band_count", "turbulence", "storm") if k in params},
                              seed=seed)
    planet.rotation_euler = (math.radians(float(params.get("tilt_deg", 3.1))), 0.0, 0.0)
    ctx.register("planet", planet, (definition.get("id", "gas_giant"), "gas_giant"))
    if params.get("atmosphere", True):
        el.atmosphere_shell(f"{planet.name}_atmosphere", planet, params.get("atmosphere_color", "#F0E3C8"),
                            0.015, ctx.colls["ENV"], strength=1.5)
    res.info(f"gas_giant_bands: radius {radius} m at {loc}, {params.get('band_count', 14)} bands (seed {seed})")


def build_cloud_deck(ctx, definition: dict, params: dict, seed: int, res) -> None:
    coll = ctx.colls["ENV"]
    palette = params.get("palette", ["#F0E3C8", "#D9B38C", "#B5835A", "#8E5B3E"])
    layers = int(params.get("layers", 4))
    spacing = float(params.get("layer_spacing_m", 60))
    width = float(params.get("width_m", 1200))
    thickness = float(params.get("layer_thickness_m", 25))
    method = params.get("method", "volume")
    top = float(params.get("top_altitude_m", 0.0))
    made = []
    for k in range(layers):
        z = top - k * spacing
        colour = palette[min(k, len(palette) - 1)]
        if method == "volume":
            deck = el.cloud_volume(ctx, ctx.name("env", f"cloud_deck{k + 1}"), (0, 0, z), (width, width, thickness),
                                   float(params.get("density", 0.08)) * (1 + 0.6 * k), colour,
                                   noise_scale=0.004, seed=seed + k)
        elif method == "cards":
            bm = bmesh.new()
            bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=width / 2,
                                  matrix=Matrix.Translation((0, 0, z)), calc_uvs=True)
            me = bpy.data.meshes.new(f"{ctx.scene_id}__env__cloud_deck{k + 1}_mesh")
            bm.to_mesh(me)
            bm.free()
            deck = new_object(ctx.name("env", f"cloud_deck{k + 1}"), me, coll)
            me.materials.append(principled(f"mat__cloud_deck{k + 1}", colour, roughness=1.0, alpha=0.55))
        else:
            raise el.BuildError(f"cloud_deck method {method!r} unknown (volume | cards)")
        ctx.register(f"cloud_deck{k + 1}", deck)
        made.append(deck)
    ctx.register("cloud_deck", made[0])
    res.info(f"cloud_deck: {layers} {method} decks every {spacing} m below {top} m (seed {seed})")
