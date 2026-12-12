"""Dump a .blend as JSON: scene settings, collections, objects, cameras, lights, markers, animation.

    /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
        --python-exit-code 1 --python scripts/blender/inspect_scene.py -- \
        --blend projects/<slug>/scenes/s01.blend [--frames 1,84,168] [--match prop] [--out file.json]

Without --out the JSON goes to stdout between the lines INSPECT_JSON_BEGIN and INSPECT_JSON_END
(Blender prints its own banner around it). --frames samples every object's world transform and
world bounding box at those frames (default: first, middle and last frame of the scene).
--match keeps only objects whose name contains the given text (repeatable).
Read-only: the .blend is never saved. Exit codes: 0 ok, 2 bad arguments or missing file.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
for _p in (HERE.parent, HERE.parent / "pipeline"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from blender.lib.common import fcurves_of  # noqa: E402
from studio_core.jsonio import write_json_atomic  # noqa: E402


def r(v, n: int = 4):
    if isinstance(v, (list, tuple, Vector)) or hasattr(v, "__len__"):
        return [round(float(x), n) for x in v]
    return round(float(v), n)


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="inspect_scene.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--blend", help="the .blend to open (default: the file Blender was started with)")
    ap.add_argument("--frames", help="comma-separated frames to sample (default: start,middle,end)")
    ap.add_argument("--match", action="append", default=[], help="only objects whose name contains this")
    ap.add_argument("--out", help="write the JSON here instead of stdout")
    return ap.parse_args(argv)


def world_bbox(obj) -> dict | None:
    if obj.type not in ("MESH", "CURVE", "FONT", "SURFACE", "META", "VOLUME"):
        return None
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return {"min": r(lo), "max": r(hi)}


def animation_of(id_data) -> list[dict]:
    out = []
    for fc in fcurves_of(id_data):
        frames = [kp.co[0] for kp in fc.keyframe_points]
        out.append({
            "data_path": fc.data_path, "index": fc.array_index, "keys": len(frames),
            "first": r(min(frames), 3) if frames else None, "last": r(max(frames), 3) if frames else None,
            "interpolation": sorted({kp.interpolation for kp in fc.keyframe_points}),
            "modifiers": [m.type for m in fc.modifiers],
        })
    return out


def studio_props(id_data) -> dict:
    out = {}
    for k in id_data.keys():
        if not k.startswith("studio"):
            continue
        v = id_data[k]
        if hasattr(v, "to_dict"):
            v = v.to_dict()
        elif hasattr(v, "to_list"):
            v = v.to_list()
        try:
            json.dumps(v)
        except TypeError:
            v = str(v)
        out[k] = v
    return out


def collections_of(obj) -> list[str]:
    return [c.name for c in obj.users_collection]


def object_static(obj) -> dict:
    d = {
        "name": obj.name, "type": obj.type, "collections": collections_of(obj),
        "parent": obj.parent.name if obj.parent else None,
        "parent_type": obj.parent_type if obj.parent else None,
        "parent_bone": obj.parent_bone or None,
        "hide_render": obj.hide_render, "hide_viewport": obj.hide_viewport,
        "location": r(obj.location), "rotation_euler_deg": r([math.degrees(a) for a in obj.rotation_euler], 2),
        "scale": r(obj.scale), "dimensions": r(obj.dimensions),
        "materials": [s.material.name for s in obj.material_slots if s.material],
        "modifiers": [{"name": m.name, "type": m.type} for m in obj.modifiers],
        "constraints": [{"name": c.name, "type": c.type,
                         "target": getattr(getattr(c, "target", None), "name", None)} for c in obj.constraints],
        "animation": animation_of(obj),
    }
    if obj.type == "MESH":
        d["vertices"] = len(obj.data.vertices)
        d["polygons"] = len(obj.data.polygons)
        if obj.data.shape_keys:
            d["shape_keys"] = [kb.name for kb in obj.data.shape_keys.key_blocks]
            d["shape_key_animation"] = animation_of(obj.data.shape_keys)
    if obj.type == "ARMATURE":
        d["bones"] = [b.name for b in obj.data.bones]
        d["bone_constraints"] = {pb.name: [c.type for c in pb.constraints] for pb in obj.pose.bones if pb.constraints}
    if obj.type == "FONT":
        d["text"] = obj.data.body
        d["font"] = obj.data.font.filepath if obj.data.font else None
    props = studio_props(obj)
    if props:
        d["studio"] = props
    return d


def camera_info(scene, obj) -> dict:
    cam = obj.data
    return {
        "name": obj.name, "lens_mm": r(cam.lens, 3), "sensor_width_mm": r(cam.sensor_width, 3),
        "sensor_fit": cam.sensor_fit, "shift": r([cam.shift_x, cam.shift_y]),
        "clip": r([cam.clip_start, cam.clip_end]),
        "dof": {"use": cam.dof.use_dof, "f_stop": r(cam.dof.aperture_fstop, 3),
                "focus_object": cam.dof.focus_object.name if cam.dof.focus_object else None,
                "focus_distance": r(cam.dof.focus_distance, 3)},
        "data_animation": animation_of(cam),
        "active": scene.camera is obj,
    }


def light_info(obj) -> dict:
    lt = obj.data
    d = {"name": obj.name, "light_type": lt.type, "energy": r(lt.energy, 3), "color": r(lt.color),
         "data_animation": animation_of(lt)}
    if lt.type == "AREA":
        d["size"] = r(lt.size, 3)
    return d


def inspect(frames_arg: str | None, match: list[str]) -> dict:
    scene = bpy.context.scene
    fs, fe = scene.frame_start, scene.frame_end
    if frames_arg:
        frames = [int(x) for x in frames_arg.split(",") if x.strip()]
    else:
        frames = sorted({fs, (fs + fe) // 2, fe})
    objs = [o for o in scene.objects if not match or any(m in o.name for m in match)]
    rs = scene.render
    world = scene.world
    report = {
        "file": bpy.data.filepath,
        "blender_version": bpy.app.version_string,
        "scene": {
            "name": scene.name, "frame_start": fs, "frame_end": fe,
            "fps": rs.fps, "fps_base": r(rs.fps_base, 4),
            "resolution": [rs.resolution_x, rs.resolution_y], "resolution_percentage": rs.resolution_percentage,
            "engine": rs.engine, "camera": scene.camera.name if scene.camera else None,
            "output": rs.filepath, "file_format": rs.image_settings.file_format,
            "use_overwrite": rs.use_overwrite, "use_placeholder": rs.use_placeholder,
            "view_transform": scene.view_settings.view_transform, "look": scene.view_settings.look,
            "world": world.name if world else None,
            "studio": studio_props(scene),
        },
        "markers": [{"name": m.name, "frame": m.frame, "camera": m.camera.name if m.camera else None}
                    for m in sorted(scene.timeline_markers, key=lambda m: m.frame)],
        "collections": {c.name: {"objects": len(c.objects), "children": [ch.name for ch in c.children],
                                 "hide_render": c.hide_render}
                        for c in bpy.data.collections},
        "counts": {"objects": len(scene.objects),
                   "by_type": {t: sum(1 for o in scene.objects if o.type == t)
                               for t in sorted({o.type for o in scene.objects})}},
        "objects": [object_static(o) for o in objs],
        "cameras": [camera_info(scene, o) for o in scene.objects if o.type == "CAMERA"],
        "lights": [light_info(o) for o in scene.objects if o.type == "LIGHT"],
        "samples": {},
    }
    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        sample = {}
        for o in objs:
            entry = {"world_location": r(o.matrix_world.translation),
                     "world_rotation_deg": r([math.degrees(a) for a in o.matrix_world.to_euler()], 2),
                     "visible_render": not o.hide_render}
            bb = world_bbox(o)
            if bb:
                entry["bbox"] = bb
            sample[o.name] = entry
        report["samples"][str(f)] = sample
    scene.frame_set(fs)
    return report


def main(argv: list[str]) -> int:
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0) if exc.code in (0, None) else 2
    if args.blend:
        path = Path(args.blend)
        if not path.is_file():
            print(f"inspect_scene: no such file {path}", file=sys.stderr)
            return 2
        bpy.ops.wm.open_mainfile(filepath=str(path.resolve()), load_ui=False)
    elif not bpy.data.filepath:
        print("inspect_scene: give --blend <file> or start Blender with a .blend", file=sys.stderr)
        return 2
    data = inspect(args.frames, args.match)
    if args.out:
        out = Path(args.out)
        write_json_atomic(out, data)
        print(f"INSPECT wrote {out} ({len(data['objects'])} objects, frames {list(data['samples'])})")
    else:
        print("INSPECT_JSON_BEGIN")
        print(json.dumps(data, indent=1))
        print("INSPECT_JSON_END")
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    code = main(argv)
    if code:
        sys.exit(code)
