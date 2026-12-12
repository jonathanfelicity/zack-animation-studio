"""render_settings pass: fps, frame range, resolution, engine preset, colour management, output.

The saved .blend follows docs/architecture/media-contracts.md: frames 1..N, fps from the
timeline, delivery resolution at 100 % (the render runner applies the preset percentage).
"""
from __future__ import annotations

import bpy

from .common import BuildError
from .context import ROOT, BuildContext, PassResult, load_json


def preset_config(name: str) -> tuple[dict, dict]:
    cfg = load_json(ROOT / "config" / "render_presets.json")
    preset = cfg["presets"].get(name)
    if preset is None:
        raise BuildError(f"render preset '{name}' is not in config/render_presets.json")
    return cfg, preset


def run(ctx: BuildContext, res: PassResult) -> None:
    scene = ctx.scene
    lighting = ctx.docs["lighting"]
    preset_name = lighting.get("render_preset", "eevee_preview")
    cfg, preset = preset_config(preset_name)
    common = cfg.get("common", {})

    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.render.fps = ctx.fps
    scene.render.fps_base = 1.0
    scene.frame_start = 1
    scene.frame_end = ctx.frames
    scene.render.resolution_x = ctx.width
    scene.render.resolution_y = ctx.height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False

    scene.render.engine = preset["engine"]
    if preset.get("eevee"):
        ee = scene.eevee
        e = preset["eevee"]
        ee.taa_render_samples = int(e.get("taa_render_samples", 16))
        ee.use_raytracing = bool(e.get("use_raytracing", False))
        ee.use_shadows = bool(e.get("use_shadows", True))
        if "volumetric_tile_size" in e:
            ee.volumetric_tile_size = str(e["volumetric_tile_size"])
    if preset.get("cycles"):
        c = preset["cycles"]
        scene.cycles.device = c.get("device", "GPU")
        scene.cycles.samples = int(c.get("samples", 128))
        scene.cycles.adaptive_threshold = float(c.get("adaptive_threshold", 0.02))
        scene.cycles.use_denoising = bool(c.get("use_denoising", True))
        scene.cycles.max_bounces = int(c.get("max_bounces", 8))
        if "texture_limit_render" in c:
            scene.cycles.texture_limit_render = str(c["texture_limit_render"])
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = c.get("compute_device_type", "METAL")
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = True
    scene.render.use_persistent_data = bool(common.get("use_persistent_data", True))

    cm = lighting.get("color_management", {})
    vs = scene.view_settings
    try:
        vs.view_transform = cm.get("view_transform", "AgX")
        if cm.get("look"):
            vs.look = cm["look"]
    except TypeError as exc:
        raise BuildError(f"colour management not available in this Blender: {exc}") from None
    vs.exposure = float(cm.get("exposure", 0.0))
    vs.gamma = float(cm.get("gamma", 1.0))

    out = common.get("output", {})
    img = scene.render.image_settings
    img.media_type = "IMAGE"
    img.file_format = out.get("file_format", "PNG")
    img.color_mode = out.get("color_mode", "RGB")
    img.color_depth = str(out.get("color_depth", "8"))
    img.compression = int(out.get("compression", 15))
    scene.render.use_overwrite = bool(common.get("use_overwrite", False))
    scene.render.use_placeholder = bool(common.get("use_placeholder", True))
    scene.render.filepath = f"//../render/frames/{ctx.scene_id}/"

    scene["studio_render_preset"] = preset_name
    scene["studio_scene_id"] = ctx.scene_id
    scene["studio_project"] = ctx.slug
    res.info(f"{ctx.width}x{ctx.height} @100%, {ctx.fps} fps, frames 1-{ctx.frames}, "
             f"{preset['engine']} ({preset_name}), {vs.view_transform}/{vs.look}")
