"""Reusable environment elements: worlds, starfields, planets, heightfields, scatter, atmosphere.

Recipes in this folder combine these. Every element is deterministic (seeded) and named
<scene>__env__<part>. Identifiers verified on Blender 5.2.2: ShaderNodeTexSky sky types
SINGLE_SCATTERING / MULTIPLE_SCATTERING / PREETHAM / HOSEK_WILKIE (no NISHITA); the 5.x
compositor is a node group at scene.compositing_node_group with a Group Output "Image".
"""
from __future__ import annotations

import math
import random
from typing import Callable, Sequence

import bmesh
import bpy
from mathutils import Matrix, Vector

from ..lib.common import (BuildError, HOUSE, child_collection, emission_material, hex_rgba, new_object,
                          principled)
from ..lib.context import ROOT, BuildContext, load_json

SKY_TYPES = ("SINGLE_SCATTERING", "MULTIPLE_SCATTERING", "PREETHAM", "HOSEK_WILKIE")
GRADIENTS = {
    "day_soft": ("#D6E6EE", "#5C9BC2"),
    "dusk_ember": ("#FFB27A", "#2C3A5A"),
    "alien_teal": ("#9FD9D0", "#0F6E78"),
    "void_bone": ("#F2EDE4", "#D9D2C7"),
}


# --------------------------------------------------------------------------- world
def _world(ctx: BuildContext) -> bpy.types.World:
    world = bpy.data.worlds.get(f"{ctx.scene_id}__world") or bpy.data.worlds.new(f"{ctx.scene_id}__world")
    ctx.scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    return world


def _camera_split(nt, camera_shader_out, light_shader_out, out_node) -> None:
    """Camera rays see one background, lighting uses another (Light Path 'Is Camera Ray')."""
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(light_shader_out, mix.inputs[1])
    nt.links.new(camera_shader_out, mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out_node.inputs["Surface"])


def build_world(ctx: BuildContext, spec: dict) -> bpy.types.World:
    wtype = spec.get("type", "solid")
    strength = float(spec.get("strength", 1.0))
    params = spec.get("params", {})
    colors = spec.get("colors", [])
    world = _world(ctx)
    nt = world.node_tree
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.name = "studio_background"
    bg.inputs["Strength"].default_value = strength
    if wtype == "sky_texture":
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky_type = params.get("sky_type", "MULTIPLE_SCATTERING")
        if sky_type not in SKY_TYPES:
            raise BuildError(f"sky_type {sky_type!r} not in Blender 5.2 ({', '.join(SKY_TYPES)})")
        sky.sky_type = sky_type
        sky.sun_disc = False  # the scene's SUN light provides the direct light and shadows
        sky.sun_elevation = math.radians(float(params.get("sun_elevation_deg", 40)))
        sky.sun_rotation = math.radians(float(params.get("sun_rotation_deg", 0)))
        if sky_type in ("SINGLE_SCATTERING", "MULTIPLE_SCATTERING"):
            sky.air_density = float(params.get("air_density", 1.0))
            sky.aerosol_density = float(params.get("aerosol_density", 1.0))
            sky.altitude = float(params.get("altitude_m", 0.0))
        sky.name = "studio_sky"
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    elif wtype == "gradient":
        name = params.get("preset", "day_soft")
        horizon, zenith = (colors + list(GRADIENTS.get(name, GRADIENTS["day_soft"])))[:2] if len(colors) >= 2 \
            else GRADIENTS.get(name, GRADIENTS["day_soft"])
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = -0.1
        mr.inputs["From Max"].default_value = 0.7
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = hex_rgba(horizon)
        ramp.color_ramp.elements[1].color = hex_rgba(zenith)
        nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    elif wtype == "solid":
        bg.inputs["Color"].default_value = hex_rgba(colors[0] if colors else HOUSE["bone"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    elif wtype == "starfield":
        base = colors[0] if colors else HOUSE["graphite"]
        method = params.get("method", "shader_stars")
        cam_bg = nt.nodes.new("ShaderNodeBackground")
        cam_bg.name = "studio_camera_background"
        if method == "shader_stars":
            _shader_stars(nt, cam_bg, base, float(params.get("brightness", 2.0)), float(params.get("star_scale", 900)))
        elif method == "geometry_stars":
            cam_bg.inputs["Color"].default_value = hex_rgba(base)
            geometry_stars(ctx, int(params.get("star_count", 3000)), float(params.get("radius_m", 1500)),
                           ctx.seed("stars"), float(params.get("star_size_m", 0.9)))
        else:
            raise BuildError(f"starfield method {method!r} unknown (shader_stars | geometry_stars)")
        cam_bg.inputs["Strength"].default_value = 1.0
        bg.inputs["Color"].default_value = hex_rgba("#2A3440")  # dim cool bounce for lighting
        _camera_split(nt, cam_bg.outputs["Background"], bg.outputs["Background"], out)
    elif wtype == "hdri":
        asset_id = spec.get("hdri_asset")
        path = registered_asset_path(asset_id)
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(path), check_existing=True)
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    else:
        raise BuildError(f"world type {wtype!r} unknown")
    world["studio_world_type"] = wtype
    world["studio_base_strength"] = strength
    return world


def _shader_stars(nt, bg, base: str, brightness: float, scale: float) -> None:
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.voronoi_dimensions = "3D"
    vor.inputs["Scale"].default_value = scale
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 0.015
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 3.0
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = brightness
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = hex_rgba(base)
    mix.inputs["B"].default_value = hex_rgba(HOUSE["bone"])
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
    nt.links.new(vor.outputs["Distance"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], pw.inputs[0])
    nt.links.new(pw.outputs["Value"], mul.inputs[0])
    nt.links.new(mul.outputs["Value"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bg.inputs["Color"])


def registered_asset_path(asset_id: str | None):
    if not asset_id:
        raise BuildError("asset id missing")
    reg = load_json(ROOT / "assets" / "registry.json")
    for a in reg.get("assets", []):
        if a.get("id") == asset_id:
            rel = a.get("file") or a.get("path")
            if rel and (ROOT / rel).exists():
                return ROOT / rel
            raise BuildError(f"asset {asset_id} is registered but its file is missing")
    raise BuildError(f"asset {asset_id} is not registered in assets/registry.json")


# --------------------------------------------------------------------------- scatter / instancing
def scatter_instances(ctx: BuildContext, name: str, prototypes: Sequence[bpy.types.Object],
                      points: Sequence[tuple[Sequence[float], Sequence[float], float, int]],
                      coll: bpy.types.Collection) -> bpy.types.Object:
    """One object instancing prototypes on points: (location, euler_xyz, scale, variant).

    Prototypes go in a render-hidden child collection; instances stay instances (no realise).
    """
    proto_coll = child_collection(coll, f"{name}__protos", hide_render=True)
    proto_coll.hide_viewport = True
    for p in prototypes:
        for c in list(p.users_collection):
            c.objects.unlink(p)
        proto_coll.objects.link(p)
        p.location = (0, 0, 0)
    me = bpy.data.meshes.new(f"{name}_points")
    me.vertices.add(len(points))
    me.vertices.foreach_set("co", [c for p in points for c in p[0]])
    rot = me.attributes.new("studio_rot", "FLOAT_VECTOR", "POINT")
    rot.data.foreach_set("vector", [c for p in points for c in p[1]])
    scl = me.attributes.new("studio_scale", "FLOAT", "POINT")
    scl.data.foreach_set("value", [float(p[2]) for p in points])
    var = me.attributes.new("studio_variant", "INT", "POINT")
    var.data.foreach_set("value", [int(p[3]) for p in points])
    me.update()
    obj = new_object(name, me, coll)
    ng = bpy.data.node_groups.new(f"{name}_gn", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n, lk = ng.nodes, ng.links
    gin, gout = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    m2p = n.new("GeometryNodeMeshToPoints")
    ci = n.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = proto_coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = n.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True

    def named(attr: str, dtype: str):
        node = n.new("GeometryNodeInputNamedAttribute")
        node.data_type = dtype
        node.inputs["Name"].default_value = attr
        return node.outputs["Attribute"]

    e2r = n.new("FunctionNodeEulerToRotation")
    lk.new(gin.outputs[0], m2p.inputs["Mesh"])
    lk.new(m2p.outputs["Points"], iop.inputs["Points"])
    lk.new(ci.outputs[0], iop.inputs["Instance"])
    lk.new(named("studio_variant", "INT"), iop.inputs["Instance Index"])
    lk.new(named("studio_rot", "FLOAT_VECTOR"), e2r.inputs["Euler"])
    lk.new(e2r.outputs[0], iop.inputs["Rotation"])
    lk.new(named("studio_scale", "FLOAT"), iop.inputs["Scale"])
    lk.new(iop.outputs["Instances"], gout.inputs[0])
    mod = obj.modifiers.new("Scatter", "NODES")
    mod.node_group = ng
    return obj


def geometry_stars(ctx: BuildContext, count: int, radius: float, seed: int, size: float = 0.9) -> bpy.types.Object:
    """Emissive star instances on a sky dome (stable under camera motion, unlike shader stars)."""
    coll = ctx.colls["ENV"]
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    me = bpy.data.meshes.new(f"{ctx.scene_id}__env__star_proto_mesh")
    bm.to_mesh(me)
    bm.free()
    proto = new_object(f"{ctx.scene_id}__env__star_proto", me, coll)
    me.materials.append(emission_material("mat__star", "#F4F1EA", strength=6.0))
    pts = []
    for _ in range(count):
        z = rng.uniform(-0.08, 1.0)
        a = rng.uniform(0, 2 * math.pi)
        r = math.sqrt(max(0.0, 1 - z * z))
        p = (radius * r * math.cos(a), radius * r * math.sin(a), radius * z)
        s = size * (rng.uniform(0.35, 1.0) ** 2) * (1.6 if rng.random() < 0.04 else 1.0)
        pts.append((p, (0.0, 0.0, 0.0), s, 0))
    obj = scatter_instances(ctx, f"{ctx.scene_id}__env__stars", [proto], pts, coll)
    ctx.register("stars", obj)
    return obj


# --------------------------------------------------------------------------- heightfield ground
def heightfield(name: str, size_x: float, size_y: float, res_x: int, res_y: int,
                height: Callable[[float, float], float], coll: bpy.types.Collection,
                center: Sequence[float] = (0.0, 0.0)) -> bpy.types.Object:
    verts, faces = [], []
    for j in range(res_y + 1):
        y = center[1] - size_y / 2 + size_y * j / res_y
        for i in range(res_x + 1):
            x = center[0] - size_x / 2 + size_x * i / res_x
            verts.append((x, y, height(x, y)))
    w = res_x + 1
    for j in range(res_y):
        for i in range(res_x):
            a = j * w + i
            faces.append((a, a + 1, a + w + 1, a + w))
    me = bpy.data.meshes.new(f"{name}_mesh")
    me.from_pydata(verts, [], faces)
    me.shade_smooth()
    me.update()
    return new_object(name, me, coll)


def value_noise_2d(seed: int, cell: float) -> Callable[[float, float], float]:
    """Smooth deterministic 2D value noise in [-1, 1] (Python side, for heightfields)."""
    def h(ix: int, iy: int) -> float:
        n = (ix * 374761393 + iy * 668265263 + seed * 2246822519) & 0xFFFFFFFF
        n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 32767.5 - 1.0

    def noise(x: float, y: float) -> float:
        fx, fy = x / cell, y / cell
        ix, iy = math.floor(fx), math.floor(fy)
        tx, ty = fx - ix, fy - iy
        sx, sy = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
        a = h(ix, iy) + (h(ix + 1, iy) - h(ix, iy)) * sx
        b = h(ix, iy + 1) + (h(ix + 1, iy + 1) - h(ix, iy + 1)) * sx
        return a + (b - a) * sy
    return noise


def fbm(seed: int, cell: float, octaves: int = 4) -> Callable[[float, float], float]:
    layers = [value_noise_2d(seed + k * 101, cell / (2 ** k)) for k in range(octaves)]

    def f(x: float, y: float) -> float:
        return sum(layer(x, y) * (0.5 ** k) for k, layer in enumerate(layers)) / 1.875
    return f


# --------------------------------------------------------------------------- ground materials
def noise_ground_material(name: str, color_a: str, color_b: str, roughness: float, scale: float,
                          bump: float, detail_scale: float = 0.0) -> bpy.types.Material:
    """Two-tone procedural ground (noise mix) with a fine bump: matte diorama surfaces."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 6.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = hex_rgba(color_a)
    ramp.color_ramp.elements[1].position = 0.65
    ramp.color_ramp.elements[1].color = hex_rgba(color_b)
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    fine = nt.nodes.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = detail_scale or scale * 12
    fine.inputs["Detail"].default_value = 4.0
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump
    nt.links.new(tc.outputs["Object"], fine.inputs["Vector"])
    nt.links.new(fine.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = hex_rgba(color_a)
    return mat


# --------------------------------------------------------------------------- planets
def _sphere(name: str, radius: float, coll, segments: int = 96, rings: int = 48) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius, calc_uvs=True)
    me = bpy.data.meshes.new(f"{name}_mesh")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return new_object(name, me, coll)


def _unit_coords(nt, tc):
    """Object coordinates normalised to the unit sphere: surface detail independent of the radius."""
    norm = nt.nodes.new("ShaderNodeVectorMath")
    norm.operation = "NORMALIZE"
    nt.links.new(tc.outputs["Object"], norm.inputs[0])
    return norm.outputs["Vector"]


def _planet_surface_material(name: str, kind: str, params: dict, seed: int) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.8
    tc = nt.nodes.new("ShaderNodeTexCoord")
    if kind == "earth":
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.noise_type = "HETERO_TERRAIN"
        noise.inputs["Scale"].default_value = 1.6
        noise.inputs["Detail"].default_value = 8.0
        noise.noise_dimensions = "4D"
        noise.inputs["W"].default_value = (seed % 997) / 10.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        cr = ramp.color_ramp
        cr.interpolation = "CONSTANT"
        cr.elements[0].color = hex_rgba(params.get("ocean_color", "#1C4F8F"))
        cr.elements[1].position = float(params.get("land_threshold", 0.55))
        cr.elements[1].color = hex_rgba(params.get("land_color", "#5B7D3A"))
        e = cr.elements.new(0.72)
        e.color = hex_rgba(params.get("desert_color", "#B59A6A"))
        nt.links.new(_unit_coords(nt, tc), noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    elif kind in ("rocky", "ice", "lava"):
        base = {"rocky": ("#7D7A75", "#55524E"), "ice": ("#DDE8EE", "#9DB7C6"), "lava": ("#3A2A26", "#E8735A")}[kind]
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 3.0
        noise.inputs["Detail"].default_value = 8.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = hex_rgba(base[0])
        ramp.color_ramp.elements[1].color = hex_rgba(base[1])
        nt.links.new(_unit_coords(nt, tc), noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        if kind == "lava":
            nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 0.6
    elif kind == "gas_giant":
        _gas_giant_nodes(nt, bsdf, tc, params, seed)
    else:
        raise BuildError(f"planet kind {kind!r} unknown (earth | rocky | ice | lava | gas_giant)")
    mat.diffuse_color = bsdf.inputs["Base Color"].default_value
    return mat


def _gas_giant_nodes(nt, bsdf, tc, params: dict, seed: int) -> None:
    """Banded atmosphere: Wave (bands along Z) distorted by noise -> palette ramp, plus an oval storm."""
    palette = params.get("palette", ["#D9B38C", "#B5835A", "#F0E3C8", "#8E5B3E"])
    band_count = float(params.get("band_count", 14))
    turbulence = float(params.get("turbulence", 0.6))
    norm = nt.nodes.new("ShaderNodeVectorMath")
    norm.operation = "NORMALIZE"
    nt.links.new(tc.outputs["Object"], norm.inputs[0])
    warp = nt.nodes.new("ShaderNodeTexNoise")
    warp.inputs["Scale"].default_value = 2.5
    warp.inputs["Detail"].default_value = 6.0
    warp.noise_dimensions = "4D"
    warp.inputs["W"].default_value = (seed % 911) / 7.0
    nt.links.new(norm.outputs["Vector"], warp.inputs["Vector"])
    scale_z = nt.nodes.new("ShaderNodeVectorMath")
    scale_z.operation = "MULTIPLY_ADD"
    scale_z.inputs[1].default_value = (0.0, 0.0, turbulence * 0.12)
    nt.links.new(warp.outputs["Color"], scale_z.inputs[0])
    nt.links.new(norm.outputs["Vector"], scale_z.inputs[2])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(scale_z.outputs["Vector"], sep.inputs["Vector"])
    bands = nt.nodes.new("ShaderNodeMath")
    bands.operation = "MULTIPLY"
    bands.inputs[1].default_value = band_count * 0.5
    nt.links.new(sep.outputs["Z"], bands.inputs[0])
    fract = nt.nodes.new("ShaderNodeMath")
    fract.operation = "FRACT"
    nt.links.new(bands.outputs["Value"], fract.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "B_SPLINE"
    stops = [palette[i % len(palette)] for i in range(max(4, len(palette)))]
    cr.elements[0].position, cr.elements[0].color = 0.0, hex_rgba(stops[0])
    cr.elements[1].position, cr.elements[1].color = 1.0, hex_rgba(stops[0])
    for k, col in enumerate(stops[1:], start=1):
        cr.elements.new(k / len(stops)).color = hex_rgba(col)
    nt.links.new(fract.outputs["Value"], ramp.inputs["Fac"])
    color_out = ramp.outputs["Color"]
    storm = params.get("storm")
    if storm:
        lat = math.radians(float(storm.get("lat", -22)))
        lon = math.radians(float(storm.get("lon", 30)))
        size = float(storm.get("size", 0.12))
        centre = (math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat))
        stretch = nt.nodes.new("ShaderNodeVectorMath")
        stretch.operation = "MULTIPLY"
        stretch.inputs[1].default_value = (1.0, 1.0, 2.2)
        nt.links.new(norm.outputs["Vector"], stretch.inputs[0])
        dist = nt.nodes.new("ShaderNodeVectorMath")
        dist.operation = "DISTANCE"
        dist.inputs[1].default_value = (centre[0], centre[1], centre[2] * 2.2)
        nt.links.new(stretch.outputs["Vector"], dist.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = size * 0.6
        mr.inputs["From Max"].default_value = size
        mr.inputs["To Min"].default_value = 1.0
        mr.inputs["To Max"].default_value = 0.0
        nt.links.new(dist.outputs["Value"], mr.inputs["Value"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["B"].default_value = hex_rgba(storm.get("color", "#B5523B"))
        nt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
        nt.links.new(color_out, mix.inputs["A"])
        color_out = mix.outputs["Result"]
    nt.links.new(color_out, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Specular IOR Level"].default_value = 0.2


def planet_sphere(ctx: BuildContext, name: str, kind: str, radius: float, location: Sequence[float],
                  params: dict | None = None, seed: int = 0, coll=None) -> bpy.types.Object:
    """Scale-faked planet: procedural surface, optional cloud shell and atmosphere rim shell."""
    params = params or {}
    coll = coll or ctx.colls["ENV"]
    planet = _sphere(name, radius, coll)
    planet.location = location
    planet.data.materials.append(_planet_surface_material(f"mat__{name.split('__')[-1]}_surface", kind, params, seed))
    if kind == "earth" and params.get("clouds", True):
        clouds = _sphere(f"{name}_clouds", radius * 1.012, coll, 64, 32)
        clouds.parent = planet
        cm = bpy.data.materials.new(f"mat__{name.split('__')[-1]}_clouds")
        nt = cm.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = hex_rgba("#F4F6F8")
        bsdf.inputs["Roughness"].default_value = 0.9
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 3.5
        noise.inputs["Detail"].default_value = 6.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.5
        ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        ramp.color_ramp.elements[1].position = 0.68
        ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(_unit_coords(nt, tc), noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Alpha"])
        cm.surface_render_method = "BLENDED"
        clouds.data.materials.append(cm)
    if params.get("atmosphere"):
        atmosphere_shell(f"{name}_atmosphere", planet, params.get("atmosphere_color", "#6FB7FF"),
                         float(params.get("atmosphere_thickness", 0.03)), coll)
    return planet


def atmosphere_shell(name: str, planet: bpy.types.Object, color: str, thickness: float, coll,
                     strength: float = 3.0, falloff: float = 3.0) -> bpy.types.Object:
    """Fresnel-rim emission shell (Layer Weight Facing ^ falloff over transparency); strength x anim_value."""
    radius = max((v.co.length for v in planet.data.vertices), default=1.0) * max(planet.scale)
    shell = _sphere(name, radius * (1 + thickness), coll, 96, 48)
    shell.parent = planet
    shell["anim_value"] = 1.0
    mat = bpy.data.materials.new(f"mat__{name.split('__')[-1]}")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    rim = nt.nodes.new("ShaderNodeMath")
    rim.operation = "POWER"
    rim.inputs[1].default_value = falloff
    nt.links.new(lw.outputs["Facing"], rim.inputs[0])
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "OBJECT"
    attr.attribute_name = "anim_value"
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength
    nt.links.new(attr.outputs["Fac"], mul.inputs[0])
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = hex_rgba(color)
    nt.links.new(mul.outputs["Value"], emit.inputs["Strength"])
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(rim.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    shell.data.materials.append(mat)
    return shell


# --------------------------------------------------------------------------- atmosphere
def apply_atmosphere(ctx: BuildContext, spec: dict | None, res) -> None:
    spec = spec or {"type": "none"}
    atype = spec.get("type", "none")
    if atype == "none":
        res.info("atmosphere: none (vacuum or studio)")
        return
    if atype == "mist_pass":
        setup_mist(ctx, spec.get("color", "#D6E6EE"), float(spec.get("start_m", 6.0)),
                   float(spec.get("depth_m", 120.0)), spec.get("falloff", "QUADRATIC"),
                   float(spec.get("intensity", 0.6)))
        res.info(f"atmosphere: mist pass start {spec.get('start_m', 6.0)} m depth {spec.get('depth_m', 120.0)} m")
    elif atype == "world_volume":
        world = ctx.scene.world
        nt = world.node_tree
        vol = nt.nodes.new("ShaderNodeVolumePrincipled")
        vol.inputs["Density"].default_value = float(spec.get("density", 0.005))
        vol.inputs["Color"].default_value = hex_rgba(spec.get("color", "#D6E6EE"))
        vol.inputs["Anisotropy"].default_value = 0.3
        out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld")
        nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
        res.info(f"atmosphere: world volume density {vol.inputs['Density'].default_value}")
    elif atype == "local_volume":
        size = spec.get("size_m", [60, 60, 20])
        cloud_volume(ctx, ctx.name("env", "haze_volume"), (0, 0, size[2] / 2), size,
                     float(spec.get("density", 0.05)), spec.get("color", "#D6E6EE"), noise_scale=0.0)
        res.info("atmosphere: local volume")
    elif atype == "fog_cards":
        fog_cards(ctx, spec.get("color", "#D6E6EE"), int(spec.get("count", 4)), float(spec.get("density", 0.35)))
        res.info("atmosphere: fog cards")
    else:
        raise BuildError(f"atmosphere type {atype!r} unknown")


def setup_mist(ctx: BuildContext, color: str, start: float, depth: float, falloff: str, intensity: float) -> None:
    scene = ctx.scene
    scene.view_layers[0].use_pass_mist = True
    ms = scene.world.mist_settings
    ms.start, ms.depth, ms.falloff = start, depth, falloff
    ng = bpy.data.node_groups.new(f"{ctx.scene_id}__compositor", "CompositorNodeTree")
    scene.compositing_node_group = ng
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    mul = ng.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = intensity
    mix = ng.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["B"].default_value = hex_rgba(color)
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Mist"], mul.inputs[0])
    ng.links.new(mul.outputs["Value"], mix.inputs["Factor"])
    ng.links.new(rl.outputs["Image"], mix.inputs["A"])
    ng.links.new(mix.outputs["Result"], out.inputs["Image"])


def cloud_volume(ctx: BuildContext, name: str, center, size, density: float, color: str,
                 noise_scale: float = 0.08, coll=None, seed: int = 0) -> bpy.types.Object:
    """Box volume with Principled Volume; density optionally broken up by noise (cloud decks)."""
    coll = coll or ctx.colls["ENV"]
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((*size, 1.0)))
    me = bpy.data.meshes.new(f"{name}_mesh")
    bm.to_mesh(me)
    bm.free()
    obj = new_object(name, me, coll)
    obj.location = center
    mat = bpy.data.materials.new(f"mat__{name.split('__')[-1]}")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = hex_rgba(color)
    vol.inputs["Anisotropy"].default_value = 0.2
    if noise_scale > 0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.noise_dimensions = "4D"
        noise.inputs["Scale"].default_value = noise_scale * max(size)
        noise.inputs["Detail"].default_value = 5.0
        noise.inputs["W"].default_value = (seed % 503) / 9.0
        noise.name = "studio_cloud_noise"
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.42
        ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        ramp.color_ramp.elements[1].position = 0.7
        ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = density
        nt.links.new(tc.outputs["Generated"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], mul.inputs[0])
        nt.links.new(mul.outputs["Value"], vol.inputs["Density"])
    else:
        vol.inputs["Density"].default_value = density
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    me.materials.append(mat)
    return obj


def fog_cards(ctx: BuildContext, color: str, count: int, alpha: float, depth_start: float = 8.0,
              spacing: float = 10.0, width: float = 80.0, height: float = 12.0) -> list[bpy.types.Object]:
    """Camera-facing (−Y) alpha-gradient planes at increasing depth: cheap layered haze."""
    coll = ctx.colls["ENV"]
    mat = bpy.data.materials.get("mat__fog_card") or bpy.data.materials.new("mat__fog_card")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    grad = nt.nodes.new("ShaderNodeMath")
    grad.operation = "SINE"
    mulpi = nt.nodes.new("ShaderNodeMath")
    mulpi.operation = "MULTIPLY"
    mulpi.inputs[1].default_value = math.pi
    a = nt.nodes.new("ShaderNodeMath")
    a.operation = "MULTIPLY"
    a.inputs[1].default_value = alpha
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = hex_rgba(color)
    emit.inputs["Strength"].default_value = 1.0
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Y"], mulpi.inputs[0])
    nt.links.new(mulpi.outputs["Value"], grad.inputs[0])
    nt.links.new(grad.outputs["Value"], a.inputs[0])
    nt.links.new(a.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    cards = []
    for k in range(count):
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5, calc_uvs=True)
        me = bpy.data.meshes.new(f"{ctx.scene_id}__env__fog_card{k + 1}_mesh")
        bm.to_mesh(me)
        bm.free()
        card = new_object(f"{ctx.scene_id}__env__fog_card{k + 1}", me, coll)
        card.scale = (width, height, 1)
        card.rotation_euler = (math.pi / 2, 0, 0)
        card.location = (0, depth_start + k * spacing, height / 2)
        me.materials.append(mat)
        cards.append(card)
    return cards
