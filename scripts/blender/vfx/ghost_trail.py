"""House Ghost Trail: fading after-images of a moving object at fixed time lags."""
from __future__ import annotations

import bpy

from .core import HOUSE, emission_material, fcurves_of, fx_name, link, object_material, remove_objects, to_frame


def ghost_trail(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, start_s: float, end_s: float,
                frame_start: int, fps: int, copies: int = 3, interval_frames: int = 6, color: str = HOUSE["bone"],
                base_alpha: float = 0.45, alphas: list[float] | None = None) -> list[bpy.types.Object]:
    """`copies` after-images of target, k*interval_frames behind it.

    Copies share the target's mesh (linked duplicates) with an object-level transparent emissive
    material, and are keyed per frame from the target's evaluated world matrix k*interval
    frames earlier. Baked keys (no drivers/handlers) render identically in every process.
    `alphas` (one per copy) overrides the default linear fade from base_alpha.
    """
    prefix = fx_name(scene_id, f"{target.name.split('__')[-1]}_ghost")
    remove_objects(prefix)
    f0 = int(round(to_frame(start_s, frame_start, fps)))
    f1 = int(round(to_frame(end_s, frame_start, fps)))
    samples: dict[int, object] = {}
    for f in range(f0 - copies * interval_frames, f1 + 1):
        scene.frame_set(f)
        samples[f] = target.matrix_world.copy()
    ghosts = []
    for k in range(1, copies + 1):
        ghost = bpy.data.objects.new(f"{prefix}{k}", target.data)
        link(ghost, scene)
        alpha = alphas[k - 1] if alphas and len(alphas) >= k else base_alpha * (1 - (k - 1) / copies)
        object_material(ghost, emission_material(f"{prefix}{k}_mat", color, strength=1.5, alpha=alpha))
        lag = k * interval_frames
        for f in range(f0, f1 + 1):
            ghost.matrix_world = samples[f - lag]
            ghost.keyframe_insert("location", frame=f)
            ghost.keyframe_insert("rotation_euler", frame=f)
            ghost.keyframe_insert("scale", frame=f)
        ghost.hide_render = True
        ghost.keyframe_insert("hide_render", frame=f0 - 1)
        ghost.hide_render = False
        ghost.keyframe_insert("hide_render", frame=f0)
        ghost.hide_render = True
        ghost.keyframe_insert("hide_render", frame=f1 + 1)
        for fc in fcurves_of(ghost):
            if fc.data_path == "hide_render":
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"
        ghost["studio_ghost_of"] = target.name
        ghosts.append(ghost)
    scene.frame_set(f0)
    return ghosts
