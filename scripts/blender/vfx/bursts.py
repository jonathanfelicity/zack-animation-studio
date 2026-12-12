"""Ballistic grain bursts (regolith puff, lawn debris) as closed-form Geometry Nodes.

No particle simulation and no bake: every grain's position is a pure function of its index
and scene time, so frames render identically in any process and in any order.
    T  = (scene_seconds - frame_start / fps - t_emit) * time_scale
    Tc = clamp(T, 0, 2 vz / g)                       (grains land back at the origin height)
    p  = origin + (vx Tc, vy Tc, vz Tc - g Tc^2 / 2)
In vacuum (regolith_puff) that is exact: clean parabolas, every grain falls back, no
billowing. For air (lawn debris) drag is ignored and grains fade out after lifetime_s.
"""
from __future__ import annotations

import math

import bpy

from ..lib.common import principled
from .core import fx_name, link, remove_objects, window_visibility


def ballistic_burst(scene: bpy.types.Scene, scene_id: str, name: str, origin, t_emit_s: float, end_s: float,
                    frame_start: int, fps: int, count: int = 120, speed: float = 0.8, speed_jitter: float = 0.6,
                    elevation_deg=(30.0, 75.0), gravity: float = 1.62, time_scale: float = 1.0,
                    size=(0.004, 0.012), lifetime_s: float | None = None, fade_s: float = 0.25,
                    color: str = "#8C8A86", seed: int = 3) -> bpy.types.Object:
    obj_name = fx_name(scene_id, name)
    remove_objects(obj_name)
    obj = link(bpy.data.objects.new(obj_name, bpy.data.meshes.new(obj_name)), scene)
    obj.location = origin
    ng = bpy.data.node_groups.new(obj_name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n, lk = ng.nodes, ng.links
    n.new("NodeGroupInput")
    gout = n.new("NodeGroupOutput")

    def rand(lo: float, hi: float, s: int):
        node = n.new("FunctionNodeRandomValue")
        node.data_type = "FLOAT"
        node.inputs["Min"].default_value = lo
        node.inputs["Max"].default_value = hi
        node.inputs["Seed"].default_value = seed * 31 + s
        return node.outputs["Value"]

    def m(op: str, a, b=None):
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

    seconds = n.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    T = m("MULTIPLY", m("SUBTRACT", seconds, frame_start / fps + t_emit_s), time_scale)
    az = rand(0.0, 2 * math.pi, 1)
    el = rand(math.radians(elevation_deg[0]), math.radians(elevation_deg[1]), 2)
    sp = rand(speed * (1 - speed_jitter), speed, 3)
    vh = m("MULTIPLY", sp, m("COSINE", el))
    vz = m("MULTIPLY", sp, m("SINE", el))
    t_land = m("DIVIDE", m("MULTIPLY", vz, 2.0), gravity)
    tc = m("MINIMUM", m("MAXIMUM", T, 0.0), t_land)
    x = m("MULTIPLY", m("MULTIPLY", vh, m("COSINE", az)), tc)
    y = m("MULTIPLY", m("MULTIPLY", vh, m("SINE", az)), tc)
    z = m("SUBTRACT", m("MULTIPLY", vz, tc), m("MULTIPLY", m("MULTIPLY", tc, tc), 0.5 * gravity))
    xyz = n.new("ShaderNodeCombineXYZ")
    lk.new(x, xyz.inputs["X"])
    lk.new(y, xyz.inputs["Y"])
    lk.new(z, xyz.inputs["Z"])
    alive = m("GREATER_THAN", T, 0.0)
    scale = m("MULTIPLY", rand(size[0], size[1], 4), alive)
    if lifetime_s:
        fade = m("MINIMUM", m("MAXIMUM", m("DIVIDE", m("SUBTRACT", lifetime_s, T), fade_s), 0.0), 1.0)
        scale = m("MULTIPLY", scale, fade)
    points = n.new("GeometryNodePoints")
    points.inputs["Count"].default_value = count
    lk.new(xyz.outputs["Vector"], points.inputs["Position"])
    grain = n.new("GeometryNodeMeshIcoSphere")
    grain.inputs["Radius"].default_value = 1.0
    grain.inputs["Subdivisions"].default_value = 1
    inst = n.new("GeometryNodeInstanceOnPoints")
    lk.new(points.outputs["Points"], inst.inputs["Points"])
    lk.new(grain.outputs["Mesh"], inst.inputs["Instance"])
    lk.new(scale, inst.inputs["Scale"])
    realize = n.new("GeometryNodeRealizeInstances")
    lk.new(inst.outputs["Instances"], realize.inputs["Geometry"])
    setmat = n.new("GeometryNodeSetMaterial")
    # A little self-emission stands in for light scattered between grains, so the unlit side of
    # each tiny grain reads as dust rather than as black grit.
    setmat.inputs["Material"].default_value = principled(f"mat__fx_{name}", color, roughness=0.92,
                                                         emission=color, emission_strength=0.6)
    lk.new(realize.outputs["Geometry"], setmat.inputs["Geometry"])
    lk.new(setmat.outputs["Geometry"], gout.inputs[0])
    obj.visible_shadow = False  # mm-sized grains would print black dots on the ground under a hard sun
    mod = obj.modifiers.new("Burst", "NODES")
    mod.node_group = ng
    obj["studio_burst"] = {"t_emit_s": t_emit_s, "gravity": gravity, "time_scale": time_scale, "count": count}
    window_visibility(obj, max(0.0, t_emit_s - 1.0 / fps), end_s, frame_start, fps)
    return obj
