"""House Cutaway Plane: a glowing Deep Teal plane sweeps along an axis and removes the part
of the target beyond it (Boolean DIFFERENCE with a cutter box that follows the plane)."""
from __future__ import annotations

import math

import bpy
from mathutils import Vector

from .core import HOUSE, emission_material, fx_name, link, remove_objects, to_frame, window_visibility


def cutaway_plane(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, start_s: float, end_s: float,
                  frame_start: int, fps: int, axis: str = "Z", sweep_s: float = 1.0, solver: str = "EXACT",
                  cap_color: str = HOUSE["coral"], plane_color: str = HOUSE["deep_teal"]) -> bpy.types.Object:
    """Cut faces take the cutter's material (material_mode TRANSFER), so the inside reads in a
    contrasting cap colour. EXACT is robust on closed meshes; MANIFOLD is faster on manifold
    input (both exist in 5.2; FLOAT is the old FAST solver)."""
    plane_name = fx_name(scene_id, "cutaway_plane")
    cutter_name = fx_name(scene_id, "cutaway_cutter")
    remove_objects(plane_name)
    remove_objects(cutter_name)
    for m in [m for m in target.modifiers if m.name == "Cutaway"]:
        target.modifiers.remove(m)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bbox = [target.matrix_world @ Vector(c) for c in target.evaluated_get(depsgraph).bound_box]
    idx = "XYZ".index(axis)
    lo = min(v[idx] for v in bbox)
    hi = max(v[idx] for v in bbox)
    center = sum(bbox, Vector()) / 8
    size = max((max(v[i] for v in bbox) - min(v[i] for v in bbox)) for i in range(3)) * 1.6

    me = bpy.data.meshes.new(cutter_name)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    cutter = link(bpy.data.objects.new(cutter_name, me), scene)
    cutter.scale = (size, size, size)
    cutter.display_type = "WIRE"
    cutter.hide_render = True
    cutter.data.materials.append(emission_material(cutter_name + "_cap", cap_color, strength=0.6))

    pm = bpy.data.meshes.new(plane_name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size / 2)
    bm.to_mesh(pm)
    bm.free()
    plane = link(bpy.data.objects.new(plane_name, pm), scene)
    plane.data.materials.append(emission_material(plane_name + "_mat", plane_color, strength=2.5, alpha=0.35))
    if axis == "X":
        plane.rotation_euler = (0, math.pi / 2, 0)
    elif axis == "Y":
        plane.rotation_euler = (math.pi / 2, 0, 0)

    mod = target.modifiers.new("Cutaway", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    mod.solver = solver
    mod.material_mode = "TRANSFER"
    f0 = to_frame(start_s, frame_start, fps)
    f1 = to_frame(start_s + sweep_s, frame_start, fps)
    margin = (hi - lo) * 0.02
    for frame, cut_level in ((f0, hi + margin), (f1, center[idx])):
        plane_loc = center.copy()
        plane_loc[idx] = cut_level
        plane.location = plane_loc
        cutter_loc = center.copy()
        cutter_loc[idx] = cut_level + size / 2
        cutter.location = cutter_loc
        plane.keyframe_insert("location", frame=frame)
        cutter.keyframe_insert("location", frame=frame)
    window_visibility(plane, start_s, end_s, frame_start, fps)
    return plane
