"""Recipe `backyard_lawn`: suburban lawn for everyday-scale experiments.

Params (environment-designer/references/procedural-recipes.md §2): lawn_size_m, grass_density
(clumps per m² in the hero disc), grass_height_m, fence, shrub_count, hero_radius_m, seed.
Grass clumps are Geometry Nodes instances inside the hero radius only, with a built-in wind
sway exposed as modifier inputs "Wind Strength" / "Wind Frequency" (an animation `shake`
track on `lawn_grass` sets those instead of shaking the whole object).
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from ..lib.common import add_box, child_collection, new_object, principled
from . import elements as el


def _blade_clump(name: str, height: float, rng: random.Random, coll) -> bpy.types.Object:
    bm = bmesh.new()
    for _ in range(9):
        a = rng.uniform(0, 2 * math.pi)
        lean = rng.uniform(0.15, 0.45)
        h = height * rng.uniform(0.7, 1.3)
        w = 0.006
        base = Vector((math.cos(a) * 0.012, math.sin(a) * 0.012, 0))
        side = Vector((-math.sin(a), math.cos(a), 0)) * w
        tip = base + Vector((math.cos(a) * lean * h, math.sin(a) * lean * h, h))
        v1, v2, v3 = bm.verts.new(base - side), bm.verts.new(base + side), bm.verts.new(tip)
        bm.faces.new((v1, v2, v3))
    me = bpy.data.meshes.new(f"{name}_mesh")
    bm.to_mesh(me)
    bm.free()
    obj = new_object(name, me, coll)
    return obj


def _grass_gn(name: str, protos_coll, density: float, seed: int) -> bpy.types.NodeTree:
    ng = bpy.data.node_groups.new(f"{name}_gn", "GeometryNodeTree")
    it = ng.interface
    it.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    s_strength = it.new_socket(name="Wind Strength", in_out="INPUT", socket_type="NodeSocketFloat")
    s_strength.default_value = 0.0
    s_freq = it.new_socket(name="Wind Frequency", in_out="INPUT", socket_type="NodeSocketFloat")
    s_freq.default_value = 0.5
    it.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n, lk = ng.nodes, ng.links
    gin, gout = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    dist = n.new("GeometryNodeDistributePointsOnFaces")
    dist.distribute_method = "POISSON"
    dist.inputs["Distance Min"].default_value = 0.03
    dist.inputs["Density Max"].default_value = density
    dist.inputs["Seed"].default_value = seed % 10000
    ci = n.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = protos_coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = n.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True
    pick = n.new("FunctionNodeRandomValue")
    pick.data_type = "INT"
    pick.inputs["Min"].default_value = 0
    pick.inputs["Max"].default_value = 2
    pick.inputs["Seed"].default_value = seed % 997
    rz = n.new("FunctionNodeRandomValue")
    rz.data_type = "FLOAT"
    rz.inputs["Min"].default_value = 0.0
    rz.inputs["Max"].default_value = 6.283
    rz.inputs["Seed"].default_value = (seed + 7) % 997
    sc = n.new("FunctionNodeRandomValue")
    sc.data_type = "FLOAT"
    sc.inputs["Min"].default_value = 0.7
    sc.inputs["Max"].default_value = 1.3
    sc.inputs["Seed"].default_value = (seed + 13) % 997
    # wind: angle = strength * sin(2*pi*f*t + 1.3x + 0.7y)
    t = n.new("GeometryNodeInputSceneTime")
    pos = n.new("GeometryNodeInputPosition")
    sep = n.new("ShaderNodeSeparateXYZ")

    def m(op, a, b=None):
        node = n.new("ShaderNodeMath")
        node.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                node.inputs[i].default_value = v
            else:
                lk.new(v, node.inputs[i])
        return node.outputs["Value"]

    lk.new(pos.outputs["Position"], sep.inputs["Vector"])
    omega_t = m("MULTIPLY", m("MULTIPLY", t.outputs["Seconds"], 6.2832), gin.outputs["Wind Frequency"])
    phase = m("ADD", m("MULTIPLY", sep.outputs["X"], 1.3), m("MULTIPLY", sep.outputs["Y"], 0.7))
    wind = m("MULTIPLY", m("SINE", m("ADD", omega_t, phase)), gin.outputs["Wind Strength"])
    euler = n.new("ShaderNodeCombineXYZ")
    lk.new(wind, euler.inputs["X"])
    lk.new(m("MULTIPLY", wind, 0.6), euler.inputs["Y"])
    lk.new(rz.outputs["Value"], euler.inputs["Z"])
    e2r = n.new("FunctionNodeEulerToRotation")
    lk.new(euler.outputs["Vector"], e2r.inputs["Euler"])
    lk.new(gin.outputs["Geometry"], dist.inputs["Mesh"])
    lk.new(dist.outputs["Points"], iop.inputs["Points"])
    lk.new(ci.outputs[0], iop.inputs["Instance"])
    lk.new(pick.outputs["Value"], iop.inputs["Instance Index"])
    lk.new(e2r.outputs[0], iop.inputs["Rotation"])
    lk.new(sc.outputs["Value"], iop.inputs["Scale"])
    lk.new(iop.outputs["Instances"], gout.inputs[0])
    return ng


def build(ctx, definition: dict, params: dict, seed: int, res) -> None:
    coll = ctx.colls["ENV"]
    sid = ctx.scene_id
    rng = random.Random(seed)
    size = float(params.get("lawn_size_m", 24))
    hero_r = float(params.get("hero_radius_m", 3))
    palette = definition.get("palette", ["#5E8C3A", "#C9B79C", "#D6E6EE", "#5C9BC2"])
    lawn_hex = palette[0]
    fence_hex = palette[1] if len(palette) > 1 else "#C9B79C"

    noise = el.fbm(seed, 6.0, 3)

    def height(x: float, y: float) -> float:
        d = math.hypot(x, y)
        flat = min(1.0, max(0.0, (d - hero_r) / hero_r))
        return noise(x, y) * 0.08 * flat * flat

    ground = el.heightfield(ctx.name("env", "ground"), size, size, 96, 96, height, coll)
    ground.data.materials.append(el.noise_ground_material("mat__lawn", "#4A7530", lawn_hex, 0.85, 0.6, 0.25))
    ctx.register("ground", ground, ("lawn",))
    surround = el.heightfield(ctx.name("env", "ground_surround"), 400, 400, 8, 8, lambda x, y: -0.03, coll)
    surround.data.materials.append(el.noise_ground_material("mat__lawn_far", "#47702D", "#5A8536", 0.9, 0.05, 0.1))

    # grass clumps (hero disc only)
    protos_coll = child_collection(coll, f"{sid}__env__grass_protos", hide_render=True)
    protos_coll.hide_viewport = True
    grass_mat = principled("mat__grass_blade", "#6A9A3E", roughness=0.7, sheen=0.3)
    gh = float(params.get("grass_height_m", 0.06))
    for k in range(3):
        clump = _blade_clump(f"{sid}__env__grass_proto{k + 1}", gh, rng, protos_coll)
        clump.data.materials.append(grass_mat)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, cap_tris=True, segments=64, radius=hero_r)
    me = bpy.data.meshes.new(f"{sid}__env__lawn_grass_mesh")
    bm.to_mesh(me)
    bm.free()
    grass = new_object(ctx.name("env", "lawn_grass"), me, coll)
    grass.location.z = 0.002
    mod = grass.modifiers.new("Grass", "NODES")
    mod.node_group = _grass_gn(grass.name, protos_coll, float(params.get("grass_density", 400)), seed)
    ctx.register("lawn_grass", grass)

    if params.get("fence", True):
        fence_y = float(params.get("fence_distance_m", 7.0))
        fmat = principled("mat__fence_paint", fence_hex, roughness=0.65)
        bm = bmesh.new()
        add_box(bm, (0, 0, 0.42), (0.085, 0.022, 0.84), bevel=0.004)
        tip = bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=0.06, radius2=0.0, depth=0.08,
                                    matrix=Matrix.Translation((0, 0, 0.88)) @ Matrix.Rotation(math.pi / 4, 4, "Z"))
        del tip
        me = bpy.data.meshes.new(f"{sid}__env__picket_fence_mesh")
        bm.to_mesh(me)
        bm.free()
        fence = new_object(ctx.name("env", "picket_fence"), me, coll)
        fence.location = (-size / 2, fence_y, 0)
        arr = fence.modifiers.new("Pickets", "ARRAY")
        arr.count = int(size / 0.17)
        arr.relative_offset_displace = (0.17 / 0.085, 0, 0)
        me.materials.append(fmat)
        bm = bmesh.new()
        for z in (0.25, 0.65):
            add_box(bm, (size / 2, -0.03, z), (size, 0.03, 0.07), bevel=0.004)
        me2 = bpy.data.meshes.new(f"{sid}__env__picket_fence_rails_mesh")
        bm.to_mesh(me2)
        bm.free()
        rails = new_object(ctx.name("env", "picket_fence_rails"), me2, coll)
        rails.location = (-size / 2, fence_y, 0)
        me2.materials.append(fmat)
        ctx.register("picket_fence", fence, ("fence",))

    shrub_count = int(params.get("shrub_count", 8))
    if shrub_count:
        smats = [principled("mat__shrub_a", "#3F6B2E", roughness=0.8, sheen=0.2),
                 principled("mat__shrub_b", "#557F35", roughness=0.8, sheen=0.2)]
        tex = bpy.data.textures.get("tex__shrub_clouds") or bpy.data.textures.new("tex__shrub_clouds", "CLOUDS")
        tex.noise_scale = 0.35
        fence_y = float(params.get("fence_distance_m", 7.0))
        for k in range(shrub_count):
            bm = bmesh.new()
            r = rng.uniform(0.45, 0.85)
            bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)
            me = bpy.data.meshes.new(f"{sid}__env__shrub{k + 1}_mesh")
            bm.to_mesh(me)
            bm.free()
            me.shade_smooth()
            shrub = new_object(ctx.name("env", f"shrub{k + 1}"), me, coll)
            if k < shrub_count * 0.6:
                x = -size / 2 + 1.5 + (size - 3) * (k + rng.uniform(0.2, 0.8)) / max(1, int(shrub_count * 0.6))
                y = fence_y - 0.8 - rng.uniform(0, 0.6)
            else:
                x = rng.choice((-1, 1)) * rng.uniform(5.5, 9.0)
                y = rng.uniform(-1.0, 4.5)
            shrub.location = (x, y, r * 0.55)
            shrub.scale = (1.0, 1.0, rng.uniform(0.75, 0.95))
            disp = shrub.modifiers.new("Leafy", "DISPLACE")
            disp.texture = tex
            disp.strength = r * 0.35
            me.materials.append(smats[k % 2])
        ctx.register("shrub", bpy.data.objects[ctx.name("env", "shrub1")])
    res.info(f"backyard_lawn: {size} m lawn, grass in {hero_r} m hero radius, fence={params.get('fence', True)}, "
             f"{shrub_count} shrubs (seed {seed})")
