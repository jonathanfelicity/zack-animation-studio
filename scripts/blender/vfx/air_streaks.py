"""Air streaks: thin emissive dashes flowing past a target (air resistance made visible)."""
from __future__ import annotations

import math

import bpy

from .core import HOUSE, emission_material, fx_name, link, remove_objects, window_visibility


def air_streaks(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, start_s: float, end_s: float,
                frame_start: int, fps: int, count: int = 40, radius: float = 0.15, height: float = 0.6,
                speed: float = 1.2, streak_length: float = 0.08, direction: str = "+Z", color: str = HOUSE["bone"],
                seed: int = 7, thickness: float = 0.0025, alpha: float = 0.6) -> bpy.types.Object:
    """Geometry Nodes streaks (no simulation bake). Each point's position is a pure function
    of its index and scene time, z = (fract(random + time * speed / height) - 0.5) * height,
    so any frame renders the same in any process. The emitter follows the target's location
    (COPY_LOCATION, so the target's tilt does not swing the streaks).
    """
    name = fx_name(scene_id, "air_streaks")
    remove_objects(name)
    mesh = bpy.data.meshes.new(name)
    obj = link(bpy.data.objects.new(name, mesh), scene)
    con = obj.constraints.new("COPY_LOCATION")
    con.target = target
    if direction == "-Z":
        obj.rotation_euler = (math.pi, 0, 0)

    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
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
        node.inputs["Seed"].default_value = seed + s
        return node.outputs["Value"]

    def math_node(op: str, a, b=None):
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

    time = n.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    phase = math_node("ADD", rand(0.0, 1.0, 3), math_node("MULTIPLY", time, speed / height))
    z = math_node("MULTIPLY", math_node("SUBTRACT", math_node("FRACT", phase), 0.5), height)
    xyz = n.new("ShaderNodeCombineXYZ")
    lk.new(rand(-radius, radius, 1), xyz.inputs["X"])
    lk.new(rand(-radius, radius, 2), xyz.inputs["Y"])
    lk.new(z, xyz.inputs["Z"])
    points = n.new("GeometryNodePoints")
    points.inputs["Count"].default_value = count
    lk.new(xyz.outputs["Vector"], points.inputs["Position"])
    streak = n.new("GeometryNodeMeshCylinder")
    streak.inputs["Vertices"].default_value = 6
    streak.inputs["Radius"].default_value = thickness
    streak.inputs["Depth"].default_value = streak_length
    inst = n.new("GeometryNodeInstanceOnPoints")
    lk.new(points.outputs["Points"], inst.inputs["Points"])
    lk.new(streak.outputs["Mesh"], inst.inputs["Instance"])
    realize = n.new("GeometryNodeRealizeInstances")
    lk.new(inst.outputs["Instances"], realize.inputs["Geometry"])
    setmat = n.new("GeometryNodeSetMaterial")
    setmat.inputs["Material"].default_value = emission_material(name + "_mat", color, strength=2.0, alpha=alpha)
    lk.new(realize.outputs["Geometry"], setmat.inputs["Geometry"])
    lk.new(setmat.outputs["Geometry"], gout.inputs[0])
    mod = obj.modifiers.new("AirStreaks", "NODES")
    mod.node_group = ng
    window_visibility(obj, start_s, end_s, frame_start, fps)
    return obj
