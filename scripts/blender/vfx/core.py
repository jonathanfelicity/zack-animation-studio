"""Shared helpers for the house VFX recipes (times are scene-local seconds + frame_start + fps)."""
from __future__ import annotations

import bpy

from ..lib.common import HOUSE, emission_material, fcurves_of, hex_rgba  # noqa: F401  (re-exported)


def to_frame(t_s: float, frame_start: int, fps: int) -> float:
    return frame_start + t_s * fps


def fx_collection(scene: bpy.types.Scene) -> bpy.types.Collection:
    coll = bpy.data.collections.get("FX")
    if coll is None:
        coll = bpy.data.collections.new("FX")
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    return coll


def fx_name(scene_id: str, name: str) -> str:
    return f"{scene_id}__fx__{name}"


def remove_objects(prefix: str) -> None:
    for obj in [o for o in bpy.data.objects if o.name.startswith(prefix)]:
        bpy.data.objects.remove(obj, do_unlink=True)


def link(obj: bpy.types.Object, scene: bpy.types.Scene) -> bpy.types.Object:
    fx_collection(scene).objects.link(obj)
    return obj


def set_constant_interpolation(id_data, data_paths: tuple[str, ...] | None = None) -> None:
    for fc in fcurves_of(id_data):
        if data_paths is None or fc.data_path in data_paths:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def object_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    """Assign on the object (not the shared mesh) so linked duplicates can differ from the hero."""
    if not obj.material_slots:
        obj.data.materials.append(None)
    for slot in obj.material_slots:
        slot.link = "OBJECT"
        slot.material = mat


def window_visibility(obj: bpy.types.Object, start_s: float, end_s: float, frame_start: int, fps: int) -> None:
    """Visible only from start_s to end_s (render and viewport), CONSTANT keys."""
    f0 = int(round(to_frame(start_s, frame_start, fps)))
    f1 = int(round(to_frame(end_s, frame_start, fps)))
    for frame, hidden in ((f0 - 1, True), (f0, False), (f1 + 1, True)):
        obj.hide_render = hidden
        obj.hide_viewport = hidden
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)
    set_constant_interpolation(obj, ("hide_render", "hide_viewport"))
