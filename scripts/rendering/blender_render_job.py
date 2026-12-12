"""Runs INSIDE Blender. Launched by render_scene.py and benchmark.py, never by hand:

    Blender --background --factory-startup <scene.blend> --python-exit-code 1 \
        --python scripts/rendering/blender_render_job.py -- --job <job.json>

The job file (written by the driver) holds the preset, output folder, frame range and checks.
Protocol on stdout (one line each, parsed by the driver):
    STUDIO_INFO {json}          scene facts: blender version, frame range, resolution, fps, camera, device
    STUDIO_FRAME_START <frame>
    STUDIO_FRAME_DONE <frame> <seconds>
    STUDIO_ERROR <message>
    STUDIO_END
Exit codes: 0 ok, 1 render failure, 3 the .blend does not match the plan (frame range, camera, fps).
Nothing is saved back into the .blend: preset and output settings live only in this process.
"""
from __future__ import annotations

import json
import sys
import time

import bpy


def _args() -> dict:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) != 2 or argv[0] != "--job":
        print("STUDIO_ERROR usage: -- --job <job.json>", flush=True)
        sys.exit(1)
    with open(argv[1], encoding="utf-8") as fh:
        return json.load(fh)


def _enable_metal(scene) -> str:
    """Cycles device is a user preference that --factory-startup resets: set it every run."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "METAL"
    except TypeError:
        return "CPU"
    prefs.get_devices()
    gpu = False
    for dev in prefs.devices:
        dev.use = dev.type == "METAL"
        gpu = gpu or dev.use
    scene.cycles.device = "GPU" if gpu else "CPU"
    return "METAL" if gpu else "CPU"


def _apply_preset(scene, preset: dict, common: dict) -> str:
    scene.render.engine = preset["engine"]
    scene.render.resolution_percentage = int(preset["resolution_percentage"])
    device = "METAL"  # EEVEE and Workbench draw through Blender's Metal GPU backend on macOS
    if preset.get("eevee"):
        ee = scene.eevee
        for key, value in preset["eevee"].items():
            setattr(ee, key, value)
    if preset.get("cycles"):
        cy = preset["cycles"]
        device = _enable_metal(scene) if cy.get("device", "GPU") == "GPU" else "CPU"
        for key, value in cy.items():
            if key in ("device", "compute_device_type"):
                continue
            setattr(scene.cycles, key, value)
    out = common["output"]
    img = scene.render.image_settings
    img.file_format = out["file_format"]
    img.color_mode = out["color_mode"]
    img.color_depth = out["color_depth"]
    img.compression = int(out["compression"])
    scene.render.use_overwrite = bool(common["use_overwrite"])
    scene.render.use_placeholder = bool(common["use_placeholder"])
    scene.render.use_persistent_data = bool(common.get("use_persistent_data", False))
    scene.render.use_file_extension = True
    return device


def main() -> None:
    job = _args()
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    info = {
        "blender_version": bpy.app.version_string,
        "blend_file": bpy.data.filepath,
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "fps": round(fps, 3),
        "camera": scene.camera.name if scene.camera else None,
        "engine_in_file": scene.render.engine,
    }
    problems = []
    if job.get("expected_frames") is not None:
        n = int(job["expected_frames"])
        if (scene.frame_start, scene.frame_end) != (1, n):
            problems.append(f"frame range {scene.frame_start}-{scene.frame_end} does not match the plan (1-{n}); rebuild the scene")
    if job.get("expected_fps") is not None and abs(fps - float(job["expected_fps"])) > 1e-3:
        problems.append(f"scene fps {fps:g} does not match the timeline ({job['expected_fps']})")
    if scene.camera is None:
        problems.append("the scene has no active camera")
    device = _apply_preset(scene, job["preset"], job["common"])
    info["device"] = device
    info["engine"] = scene.render.engine
    info["resolution_percentage"] = scene.render.resolution_percentage
    print("STUDIO_INFO " + json.dumps(info), flush=True)
    for p in problems:
        print(f"STUDIO_ERROR {p}", flush=True)
    if problems:
        sys.exit(3)
    if job.get("info_only"):
        print("STUDIO_END", flush=True)
        return

    first, last = job.get("frames") or [scene.frame_start, scene.frame_end]
    scene.frame_start, scene.frame_end = int(first), int(last)
    scene.render.filepath = job["frames_dir"].rstrip("/") + "/####"

    started: dict[int, float] = {}

    def on_pre(scn, *_):
        started[scn.frame_current] = time.perf_counter()
        print(f"STUDIO_FRAME_START {scn.frame_current}", flush=True)

    def on_write(scn, *_):
        t0 = started.pop(scn.frame_current, None)
        dt = time.perf_counter() - t0 if t0 is not None else 0.0
        print(f"STUDIO_FRAME_DONE {scn.frame_current} {dt:.4f}", flush=True)

    bpy.app.handlers.render_pre.append(on_pre)
    bpy.app.handlers.render_write.append(on_write)
    try:
        result = bpy.ops.render.render(animation=True)
    except Exception as exc:  # noqa: BLE001 - report every render failure to the driver
        print(f"STUDIO_ERROR render failed: {exc}", flush=True)
        sys.exit(1)
    if "FINISHED" not in result:
        print(f"STUDIO_ERROR render returned {sorted(result)}", flush=True)
        sys.exit(1)
    print("STUDIO_END", flush=True)


main()
