"""Recipe `lunar_surface`: airless regolith plain with craters, scattered rocks, optional Earth.

Params (procedural-recipes.md §3): size_m, crater_count, crater_radius_range, rock_count,
regolith_color, hero_radius_m, seed; plus earth_location / earth_radius_m when the
environment lists an `earth` prop. The Earth's size is scale-faked (dramatic licence: a
true-scale Earth from the Moon spans ~2°); its default here spans ~5.7°.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Vector, noise as mnoise

from ..lib.common import new_object, principled
from . import elements as el


def _rock_proto(name: str, rng: random.Random, coll) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    off = Vector((rng.uniform(0, 100), rng.uniform(0, 100), rng.uniform(0, 100)))
    for v in bm.verts:
        n = mnoise.noise(v.co * 1.4 + off)
        v.co *= 1.0 + 0.28 * n
        v.co.z *= 0.62
    me = bpy.data.meshes.new(f"{name}_mesh")
    bm.to_mesh(me)
    bm.free()
    obj = new_object(name, me, coll)
    return obj


def build(ctx, definition: dict, params: dict, seed: int, res) -> None:
    coll = ctx.colls["ENV"]
    sid = ctx.scene_id
    rng = random.Random(seed)
    size = float(params.get("size_m", 200))
    hero_r = float(params.get("hero_radius_m", 6))
    rmin, rmax = params.get("crater_radius_range", [0.5, 12])
    craters = []
    for _ in range(int(params.get("crater_count", 25))):
        r = rmin + (rmax - rmin) * (rng.random() ** 2.2)
        for _try in range(30):
            cx, cy = rng.uniform(-size / 2.2, size / 2.2), rng.uniform(-size / 2.2, size / 2.2)
            if math.hypot(cx, cy) > hero_r + r * 1.3:
                break
        craters.append((cx, cy, r, r * 0.22))
    base = el.fbm(seed, 25.0, 4)
    fine = el.fbm(seed + 3, 3.0, 2)

    def height(x: float, y: float) -> float:
        d0 = math.hypot(x, y)
        calm = min(1.0, max(0.25, (d0 - hero_r * 0.5) / hero_r))
        # Hero disc is level with z = 0 (plans put ground_z 0 there): relief fades in from 0.35 to
        # 1.0 x hero_radius_m, leaving only ~5 mm of texture under the action.
        u = min(1.0, max(0.0, (d0 - hero_r * 0.35) / (hero_r * 0.65)))
        w = u * u * (3 - 2 * u)
        h = (base(x, y) * 0.6 * calm + fine(x, y) * 0.04) * w + fine(x, y) * 0.005 * (1 - w)
        for cx, cy, r, depth in craters:
            d = math.hypot(x - cx, y - cy)
            if d < r:
                h -= depth * (1 - (d / r) ** 2)
            if d < r * 1.6:
                h += depth * 0.35 * math.exp(-((d - r) / (0.18 * r)) ** 2)
        return h

    regolith = params.get("regolith_color", "#8C8A86")
    mat = el.noise_ground_material("mat__lunar_regolith", "#6E6C68", regolith, 0.95, 0.35, 0.35, detail_scale=9.0)
    ground = el.heightfield(ctx.name("env", "ground"), size, size, 256, 256, height, coll)
    ground.data.materials.append(mat)
    ctx.register("ground", ground, ("regolith", "moon_surface"))
    far = el.heightfield(ctx.name("env", "ground_far"), 5000, 5000, 16, 16,
                         lambda x, y: -0.4 if math.hypot(x, y) > size * 0.5 else -2.0, coll)
    far.data.materials.append(mat)

    rock_mat = principled("mat__lunar_rock", "#5F5D59", roughness=0.92, specular=0.2)
    protos = []
    for k in range(4):
        p = _rock_proto(f"{sid}__env__lunar_rock_proto{k + 1}", rng, coll)
        p.data.materials.append(rock_mat)
        protos.append(p)
    pts = []
    for _ in range(int(params.get("rock_count", 400))):
        for _try in range(20):
            d = hero_r * 0.35 + rng.expovariate(1 / 22.0)
            a = rng.uniform(0, 2 * math.pi)
            x, y = d * math.cos(a), d * math.sin(a)
            if abs(x) < size / 2 - 2 and abs(y) < size / 2 - 2 and d > 1.6:
                break
        s = 0.04 + 0.5 * (rng.random() ** 3.5) * min(1.0, d / hero_r)
        z = height(x, y) + s * 0.15
        pts.append(((x, y, z), (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 6.283)), s,
                    rng.randrange(4)))
    rocks = el.scatter_instances(ctx, ctx.name("env", "lunar_rock"), protos, pts, coll)
    ctx.register("lunar_rock", rocks, ("rocks",))

    prop_ids = {p.get("id") for p in definition.get("props", [])}
    if "earth" in prop_ids:
        loc = params.get("earth_location", [0.0, 900.0, 95.0])
        radius = float(params.get("earth_radius_m", 45.0))
        earth = el.planet_sphere(ctx, ctx.name("env", "earth"), "earth", radius, loc,
                                 {"clouds": True, "atmosphere": False}, seed=seed)
        earth.rotation_euler = (math.radians(23.4), 0.0, math.radians(params.get("earth_rotation_deg", 40)))
        ctx.register("earth", earth)
    res.info(f"lunar_surface: {size} m regolith, {len(craters)} craters, {len(pts)} rocks, "
             f"earth={'earth' in prop_ids} (seed {seed})")
