"""validate pass: blender-technical-artist/references/scene-validation.md checks V01-V24.

Errors fail the scene (exit 1); warnings are reported. Missing storyboard items are listed in
the report's `missing`. After the checks the pass renders a Workbench preview still at 50 %
(scenes/previews/<sNN>.png) and restores the render settings.
"""
from __future__ import annotations

import os
import re

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from ..cameras.rigs import CLIP_END, CLIP_START, short_id, shots_of
from .common import COLLECTIONS, obj_name
from .context import BuildContext, PassResult

NAME_RE = re.compile(r"^s\d{2}__(env|char|prop|fx|cam|light)__[a-z0-9_-]+$")
TRI_WARN, TRI_ERROR = 3_000_000, 8_000_000
SAFE_Y, SAFE_X = 0.80, 0.88


def _has_animation(obj) -> bool:
    ad = obj.animation_data
    if ad and ad.action:
        return True
    if obj.type == "MESH" and obj.data.shape_keys and obj.data.shape_keys.animation_data:
        return bool(obj.data.shape_keys.animation_data.action)
    return False


def _triangles(scene) -> int:
    dg = bpy.context.evaluated_depsgraph_get()
    total = 0
    for inst in dg.object_instances:
        obj = inst.object
        if obj.type != "MESH" or obj.hide_render:
            continue
        me = obj.data
        total += sum(max(len(p.vertices) - 2, 0) for p in me.polygons) if len(me.polygons) < 2_000_000 else len(me.polygons) * 2
    return total


def run(ctx: BuildContext, res: PassResult) -> None:
    scene = ctx.scene
    sid = ctx.scene_id

    def err(code, msg):
        res.error(f"{code} {msg}", ctx)

    def warn(code, msg):
        res.warn(f"{code} {msg}", ctx)

    # V01-V03 frame range, fps, resolution
    if (scene.frame_start, scene.frame_end) != (1, ctx.frames):
        err("V01", f"frame range {scene.frame_start}-{scene.frame_end} != timeline 1-{ctx.frames}")
    if scene.render.fps != ctx.fps or scene.render.fps_base != 1.0:
        err("V02", f"fps {scene.render.fps}/{scene.render.fps_base} != timeline {ctx.fps}")
    r = scene.render
    if (r.resolution_x, r.resolution_y, r.resolution_percentage) != (ctx.width, ctx.height, 100):
        err("V03", f"resolution {r.resolution_x}x{r.resolution_y}@{r.resolution_percentage}% != "
                   f"{ctx.width}x{ctx.height}@100%")
    # V04-V06 cameras, markers, lens
    shots = shots_of(ctx)
    markers = {m.name: m for m in scene.timeline_markers}
    for shot in shots:
        cam = bpy.data.objects.get(obj_name(sid, "cam", short_id(shot["id"])))
        if cam is None or cam.type != "CAMERA":
            err("V04", f"missing camera for {shot['id']}")
            continue
        m = markers.get(shot["id"])
        if m is None or m.camera != cam or m.frame != ctx.frame(shot["start_s"]):
            err("V05", f"marker for {shot['id']} missing or not bound at frame {ctx.frame(shot['start_s'])}")
        lens = float(shot["start"].get("lens_mm", shot["lens_mm"]))
        if abs(cam.data.lens - lens) > 0.01 and not (cam.data.animation_data and cam.data.animation_data.action):
            err("V06", f"{cam.name} lens {cam.data.lens} != plan {lens}")
        if cam.data.clip_end / cam.data.clip_start >= 1e5:
            err("V22", f"{cam.name} clip ratio {cam.data.clip_end / cam.data.clip_start:.0f} >= 1e5")
    if scene.camera is None:
        err("V04", "no active scene camera")
    # V07-V09 storyboard items
    sb = ctx.storyboard_scene() or {}
    for item in sb.get("objects", []):
        if bpy.data.objects.get(obj_name(sid, "prop", item["name"])) is None:
            ctx.missing.append(f"object {item['name']}")
            err("V07", f"storyboard object '{item['name']}' not built")
    for c in sb.get("characters", []):
        arm = bpy.data.objects.get(obj_name(sid, "char", c["ref"]))
        if arm is None:
            ctx.missing.append(f"character {c['ref']}")
            err("V08", f"storyboard character '{c['ref']}' not built")
        elif tuple(round(v, 6) for v in arm.scale) != (1.0, 1.0, 1.0):
            err("V13", f"{arm.name} armature scale {tuple(arm.scale)} (never scale rigs)")
    env_ref = (sb.get("environment") or {}).get("ref") or ctx.env_info.get("ref")
    if env_ref and bpy.data.objects.get(obj_name(sid, "env", env_ref)) is None:
        ctx.missing.append(f"environment {env_ref}")
        err("V09", f"environment root {obj_name(sid, 'env', env_ref)} missing")
    if scene.world is None:
        err("V09", "no world")
    # V10-V11 motion and tracks
    movers = [o for o in scene.objects if o.type not in ("CAMERA", "LIGHT") and "__cam__" not in o.name
              and _has_animation(o)]
    if not movers:
        err("V10", "nothing but the camera moves")
    plan = ctx.scene_entry("animation") or {}
    missing_tracks = [t["id"] for t in plan.get("tracks", []) if t["id"] not in ctx.applied_tracks]
    if missing_tracks:
        err("V11", f"tracks not applied: {', '.join(missing_tracks)}")
    vfx_plan = ctx.scene_entry("vfx") or {}
    missing_fx = [e["id"] for e in vfx_plan.get("effects", []) if e["id"] not in ctx.applied_effects]
    if missing_fx:
        err("V11", f"effects not applied: {', '.join(missing_fx)}")
    # V12 lights per role
    lplan = ctx.scene_entry("lighting") or {}
    for light in lplan.get("lights", []):
        if bpy.data.objects.get(obj_name(sid, "light", light["role"])) is None:
            err("V12", f"light role '{light['role']}' missing")
    # V14-V15 files
    for img in bpy.data.images:
        if img.source == "FILE" and img.filepath and not os.path.exists(bpy.path.abspath(img.filepath)):
            err("V14", f"missing texture {img.filepath}")
    # (paths are made relative to the .blend by build_scene.py right after saving)
    for font in bpy.data.fonts:
        if font.filepath and font.filepath != "<builtin>" and not os.path.exists(bpy.path.abspath(font.filepath)):
            err("V15", f"missing font file {font.filepath}")
    # V16 triangles
    tris = _triangles(scene)
    ctx.triangles = tris
    if tris > TRI_ERROR:
        err("V16", f"{tris:,} triangles > {TRI_ERROR:,}")
    elif tris > TRI_WARN:
        warn("V16", f"{tris:,} triangles > {TRI_WARN:,}")
    # V17-V18 naming and strays
    allowed = set()
    for cname in COLLECTIONS:
        coll = bpy.data.collections.get(cname)
        if coll is not None:
            allowed.add(coll)
            allowed.update(coll.children_recursive)
    for obj in scene.objects:
        if not NAME_RE.match(obj.name):
            err("V17", f"object name '{obj.name}' breaks <scene>__<role>__<name>")
        elif not obj.name.startswith(f"{sid}__"):
            err("V17", f"object '{obj.name}' belongs to another scene id")
        if not any(c in allowed for c in obj.users_collection):
            err("V18", f"stray object '{obj.name}' outside the studio collections")
    # V19 render settings
    if not r.filepath.startswith(f"//../render/frames/{sid}/"):
        err("V19", f"render output {r.filepath} is not //../render/frames/{sid}/")
    if r.use_overwrite or not r.use_placeholder or r.image_settings.file_format != "PNG":
        err("V19", "output must be PNG with use_overwrite False and use_placeholder True")
    # V20-V21 framing at shot start / middle / end
    for shot in shots:
        cam = bpy.data.objects.get(obj_name(sid, "cam", short_id(shot["id"])))
        if cam is None:
            continue
        look = shot["movement"].get("follow_target") or shot["start"]["look_at"]
        end_look = shot["movement"].get("follow_target") or (shot.get("end") or shot["start"])["look_at"]
        f0, f1 = cam["studio_frames"]
        outside, unsafe = [], []
        for f, subj in ((f0, look), ((f0 + f1) // 2, end_look if (f0 + f1) // 2 > f0 else look), (f1, end_look)):
            if isinstance(subj, list):
                continue
            scene.frame_set(f)
            rig = ctx.characters.get(subj)
            obj = rig.aim if rig is not None else ctx.resolve(subj)
            if obj is None:
                continue
            p = obj.matrix_world.translation
            if obj.type == "MESH" and obj.data.vertices:
                p = sum((obj.matrix_world @ Vector(c) for c in obj.bound_box), Vector()) / 8
            v = world_to_camera_view(scene, cam, p)
            x, y_top = v.x, 1.0 - v.y
            if v.z <= 0 or not (0 <= x <= 1 and 0 <= y_top <= 1):
                outside.append(f)
            elif y_top >= SAFE_Y or not (1 - SAFE_X <= x <= SAFE_X):
                unsafe.append((f, round(x, 2), round(y_top, 2)))
        if outside and len(outside) == 3:
            err("V20", f"{shot['id']}: subject '{look}' out of frame at start, middle and end")
        elif outside:
            warn("V20", f"{shot['id']}: subject out of frame at frames {outside}")
        if unsafe:
            warn("V21", f"{shot['id']}: subject outside the vertical safe zone at {unsafe}")
    scene.frame_set(1)
    # V23 orphans, V24 units
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    if scene.unit_settings.system != "METRIC" or abs(scene.unit_settings.scale_length - 1.0) > 1e-9:
        err("V24", "units must be metric, scale 1.0")
    res.info(f"checks done: {len(scene.objects)} objects, {tris:,} triangles, {len(movers)} animated, "
             f"{len(ctx.applied_tracks)} tracks, {len(ctx.applied_effects)} effects")


def preview_still(ctx: BuildContext, res: PassResult) -> str | None:
    """Workbench still at 50 % of the middle frame -> scenes/previews/<sNN>.png (relative path)."""
    scene = ctx.scene
    r = scene.render
    saved = (r.engine, r.resolution_percentage, r.filepath, r.use_overwrite, scene.frame_current)
    out_dir = ctx.project_dir / "scenes" / "previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ctx.scene_id}.png"
    try:
        r.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        r.resolution_percentage = 50
        r.use_overwrite = True
        scene.frame_set(max(1, ctx.frames // 2))
        r.filepath = str(path)
        bpy.ops.render.render(write_still=True)
    except RuntimeError as exc:
        res.warn(f"preview still failed: {exc}", ctx)
        return None
    finally:
        r.engine, r.resolution_percentage, r.filepath, r.use_overwrite = saved[:4]
        scene.frame_set(saved[4])
    res.info(f"preview still (Workbench 50 %, frame {max(1, ctx.frames // 2)}): scenes/previews/{ctx.scene_id}.png")
    return f"scenes/previews/{ctx.scene_id}.png"
