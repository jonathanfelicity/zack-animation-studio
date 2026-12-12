"""House Measure Line: a Signal Yellow dimension line that draws itself, with end ticks and an
optional value label (text needs a registered font; the caller passes it)."""
from __future__ import annotations

import math

import bpy
from mathutils import Vector

from .core import HOUSE, emission_material, fcurves_of, fx_name, link, remove_objects, to_frame, window_visibility


def measure_line(scene: bpy.types.Scene, scene_id: str, a: tuple[float, float, float], b: tuple[float, float, float],
                 start_s: float, end_s: float, frame_start: int, fps: int, draw_s: float = 0.6,
                 thickness: float = 0.006, tick_length: float = 0.06, color: str = HOUSE["signal_yellow"],
                 label: str | None = None, font: bpy.types.VectorFont | None = None, label_size: float = 0.09,
                 label_offset: tuple[float, float, float] = (-0.06, 0.0, 0.0)) -> bpy.types.Object:
    """Growth is curve.bevel_factor_end keyed 0 -> 1 over draw_s from start_s (ease-out).
    The first tick shows at start_s, the second when the line arrives; the label (if a font is
    given) sits beside the midpoint, facing -Y, and appears with the second tick.
    """
    name = fx_name(scene_id, "measure_line")
    remove_objects(name)
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = thickness
    curve.bevel_resolution = 2
    curve.bevel_factor_mapping_end = "SPLINE"
    spline = curve.splines.new("POLY")
    spline.points.add(1)
    spline.points[0].co = (*a, 1.0)
    spline.points[1].co = (*b, 1.0)
    obj = link(bpy.data.objects.new(name, curve), scene)
    mat = emission_material(name + "_mat", color, strength=3.0)
    obj.data.materials.append(mat)
    f_start = to_frame(start_s, frame_start, fps)
    f_drawn = to_frame(start_s + draw_s, frame_start, fps)
    curve.bevel_factor_end = 0.0
    curve.keyframe_insert("bevel_factor_end", frame=f_start)
    curve.bevel_factor_end = 1.0
    curve.keyframe_insert("bevel_factor_end", frame=f_drawn)
    for fc in fcurves_of(curve):
        for kp in fc.keyframe_points:
            kp.interpolation = "SINE"
            kp.easing = "EASE_OUT"
    obj["studio_value_path"] = "data.bevel_factor_end"

    direction = (Vector(b) - Vector(a)).normalized()
    side = direction.cross(Vector((0, 1, 0)))
    if side.length < 1e-6:
        side = direction.cross(Vector((1, 0, 0)))
    side.normalize()
    for i, point in enumerate((a, b)):
        tick_curve = bpy.data.curves.new(f"{name}_tick{i + 1}", "CURVE")
        tick_curve.dimensions = "3D"
        tick_curve.bevel_depth = thickness
        sp = tick_curve.splines.new("POLY")
        sp.points.add(1)
        p = Vector(point)
        sp.points[0].co = (*(p - side * tick_length / 2), 1.0)
        sp.points[1].co = (*(p + side * tick_length / 2), 1.0)
        tick = link(bpy.data.objects.new(f"{name}_tick{i + 1}", tick_curve), scene)
        tick.data.materials.append(mat)
        tick.parent = obj
        window_visibility(tick, start_s if i == 0 else start_s + draw_s, end_s, frame_start, fps)
    if label and font is not None:
        txt = bpy.data.curves.new(f"{name}_label", "FONT")
        txt.body = label
        txt.font = font
        txt.size = label_size
        txt.align_x = "RIGHT" if label_offset[0] < 0 else "LEFT"
        txt.align_y = "CENTER"
        lab = link(bpy.data.objects.new(f"{name}_label", txt), scene)
        lab.location = (Vector(a) + Vector(b)) / 2 + Vector(label_offset)
        lab.rotation_euler = (math.pi / 2, 0, 0)
        lab.data.materials.append(mat)
        lab.parent = obj
        window_visibility(lab, start_s + draw_s, end_s, frame_start, fps)
    window_visibility(obj, start_s, end_s, frame_start, fps)
    return obj
