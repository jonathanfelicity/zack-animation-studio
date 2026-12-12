"""House VFX recipes: self-test wrapper (visual-effects-artist).

Status: since Phase 5 the recipes live in scripts/blender/vfx/ (one module each) and the
scene build (scripts/blender/build_scene.py, vfx pass) calls them from plans/vfx.json. This file
only re-exports them and keeps the original self-test, so the skill can still prove the recipes
work on this machine without building a whole project.

Implemented in scripts/blender/vfx/: ghost_trail, air_streaks, measure_line, cutaway_plane,
rim_atmosphere, ballistic_burst (used for regolith_puff and the lawn soil burst).
Documented only (references/vfx-recipes.md): exploded_view, heat_haze, shockwave, glow,
scale_ladder, time_ticker, cross_section.

Conventions
- Times are scene-local seconds (start_s, end_s) plus the scene's first frame and fps,
  exactly like plans/vfx.json effects. to_frame() converts.
- Objects are named <scene>__fx__<name> and live in the FX collection.
- Blender 5.x: Action.fcurves is gone (use channelbags, see fcurves_of); EEVEE bloom
  is gone (glow = emission + compositor Glare node in scene.compositing_node_group);
  Musgrave is gone (Noise texture with noise_type); transparency is
  material.surface_render_method = "BLENDED" | "DITHERED".
- Every recipe is idempotent: it deletes the FX objects it owns before rebuilding.

Run the self-test (builds a test scene, checks every recipe, renders one small EEVEE frame):
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python .claude/skills/visual-effects-artist/scripts/vfx_recipes_sample.py -- --selftest [--out DIR]
"""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from blender.vfx import (  # noqa: E402,F401  (re-exported for callers of this sample)
    air_streaks, ballistic_burst, cutaway_plane, ghost_trail, measure_line, rim_atmosphere)
from blender.vfx.core import HOUSE, emission_material, fcurves_of, to_frame  # noqa: E402


def _selftest(out_dir: Path) -> int:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start, scene.frame_end = 1, 120
    fps, f_start = 30, 1
    results: dict[str, str] = {}
    failures: list[str] = []

    def check(name: str, cond: bool, detail: str) -> None:
        results[name] = ("ok " if cond else "FAIL ") + detail
        if not cond:
            failures.append(name)

    # hero: a falling 'feather' (cube) keyed from z=2 to z=0 over 2 s
    bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0, 0, 2))
    feather = bpy.context.active_object
    feather.name = "s02__prop__feather"
    feather.keyframe_insert("location", frame=1)
    feather.location.z = 0.0
    feather.keyframe_insert("location", frame=61)
    for fc in fcurves_of(feather):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

    ghosts = ghost_trail(scene, "s02", feather, 0.5, 2.0, f_start, fps, copies=3, interval_frames=6)
    scene.frame_set(40)
    z_target = feather.matrix_world.translation.z
    z_g1 = ghosts[0].matrix_world.translation.z
    scene.frame_set(34)
    z_target_lag = feather.matrix_world.translation.z
    check("ghost_trail", len(ghosts) == 3 and abs(z_g1 - z_target_lag) < 1e-4 and z_g1 > z_target and not ghosts[0].hide_render,
          f"3 ghosts; ghost1 z at f40 = target z at f34 ({z_g1:.3f} vs {z_target_lag:.3f})")
    scene.frame_set(200)
    check("ghost_trail_window", ghosts[0].hide_render, "ghosts hidden after the effect window")

    streaks = air_streaks(scene, "s02", feather, 0.5, 3.0, f_start, fps, count=40)
    dg = bpy.context.evaluated_depsgraph_get()
    scene.frame_set(20)
    dg.update()
    me1 = streaks.evaluated_get(dg).to_mesh()
    verts1 = len(me1.vertices)
    z1 = sum(v.co.z for v in me1.vertices) / max(1, verts1)
    streaks.evaluated_get(dg).to_mesh_clear()
    scene.frame_set(27)
    dg.update()
    me2 = streaks.evaluated_get(dg).to_mesh()
    z2 = sum(v.co.z for v in me2.vertices) / max(1, len(me2.vertices))
    streaks.evaluated_get(dg).to_mesh_clear()
    check("air_streaks", verts1 == 40 * 12 and abs(z1 - z2) > 1e-4, f"{verts1} verts (40 streaks x 12); mean z moves {z1:.3f} -> {z2:.3f}")

    line = measure_line(scene, "s04", (0.3, 0, 0), (0.3, 0, 2), 0.25, 2.65, f_start, fps, draw_s=0.6)
    scene.frame_set(int(to_frame(0.25, f_start, fps)))
    b0 = line.data.bevel_factor_end
    scene.frame_set(int(to_frame(0.25 + 0.6, f_start, fps)) + 1)
    b1 = line.data.bevel_factor_end
    check("measure_line", b0 < 0.01 and b1 > 0.99 and len(line.children) == 2, f"bevel_factor_end {b0:.2f} -> {b1:.2f}; 2 end ticks")

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(2, 0, 1))
    body = bpy.context.active_object
    body.name = "s03__prop__planet"
    verts_before = len(body.data.vertices)
    plane = cutaway_plane(scene, "s03", body, 0.2, 2.5, f_start, fps, axis="Z", sweep_s=1.0)
    scene.frame_set(int(to_frame(1.4, f_start, fps)))
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    max_z = max((body.matrix_world @ v.co).z for v in me.vertices)
    n_after = len(me.vertices)
    ev.to_mesh_clear()
    check("cutaway_plane", max_z <= 1.0 + 1e-3 and n_after != verts_before and abs(plane.location.z - 1.0) < 1e-3,
          f"top of sphere clipped to z={max_z:.3f} (plane at {plane.location.z:.3f}); {verts_before} -> {n_after} verts")

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, location=(1.0, 0, 0.35))
    earth = bpy.context.active_object
    earth.name = "s04__prop__earth"
    earth.data.materials.append(emission_material("earth_test_mat", HOUSE["deep_teal"], strength=0.4))
    shell = rim_atmosphere(scene, "s04", earth)
    linked = shell.active_material and any(l.to_socket.name == "Surface" for l in shell.active_material.node_tree.links)
    check("rim_atmosphere", bool(linked) and shell.active_material.surface_render_method == "BLENDED" and abs(shell.dimensions.x / earth.dimensions.x - 1.02) < 0.01,
          f"shell {shell.dimensions.x:.3f} m around {earth.dimensions.x:.3f} m body; BLENDED rim material")

    names_ok = all(o.name.startswith(("s02__fx__", "s03__fx__", "s04__fx__")) for o in bpy.data.collections["FX"].all_objects)
    check("naming", names_ok, "every FX object is <scene>__fx__<name> in the FX collection")

    # API facts this file relies on (Blender 5.2)
    check("api_facts", not hasattr(bpy.types.Action, "fcurves") and hasattr(scene, "compositing_node_group"),
          "Action.fcurves absent; scene.compositing_node_group present")

    # one small EEVEE render proves the materials and node trees compile
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("s00__cam__test", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (1.1, -7.5, 1.1)
    cam.rotation_euler = (math.radians(88), 0, 0)
    scene.camera = cam
    light = bpy.data.objects.new("s00__light__key", bpy.data.lights.new("key", "SUN"))
    scene.collection.objects.link(light)
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 180, 320
    scene.render.resolution_percentage = 100
    scene.eevee.taa_render_samples = 4
    scene.frame_set(40)
    out_dir.mkdir(parents=True, exist_ok=True)
    still = out_dir / "vfx_selftest_f040.png"
    scene.render.filepath = str(still)
    bpy.ops.render.render(write_still=True)
    check("render", still.is_file() and still.stat().st_size > 0, f"EEVEE frame written: {still}")

    for name, line_text in results.items():
        print(f"  {name:<20} {line_text}")
    if failures:
        print("SELFTEST_FAIL", ", ".join(failures))
        return 1
    print("SELFTEST_OK", len(results), "checks")
    return 0


if __name__ == "__main__" and ("--selftest" in sys.argv or "--self-test" in sys.argv):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else Path(tempfile.mkdtemp(prefix="vfx-selftest-"))
    code = _selftest(out)
    sys.stdout.flush()
    sys.exit(code)
