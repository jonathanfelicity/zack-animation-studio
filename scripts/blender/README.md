# scripts/blender: Blender Python (runs inside Blender 5.2.2's bundled Python 3.13)

Phase 5 scene build. Everything below exists and has been run headless on this machine (2026-12-12) against a copy of `templates/examples/demo-hammer-feather`: all 4 scenes build `ok`, and `tests/test_blender_build.py` (6 tests, ~11 s) passes. `blocking.py` (Phase 4 grey-box storyboard renders) belongs to the render-runner/storyboard work and is documented there.

## Commands

```bash
B=/Applications/Blender.app/Contents/MacOS/Blender
# one scene -> projects/<slug>/scenes/s01.blend (+ scenes/build_report.json, scenes/previews/s01.png)
$B --background --factory-startup --python-exit-code 1 --python scripts/blender/build_scene.py -- --project <slug|path> --scene s01
# every scene in plans/timeline.json, one Blender process each (also works via: uv run scripts/blender/build_scene.py --project <slug> --all)
$B --background --factory-startup --python-exit-code 1 --python scripts/blender/build_scene.py -- --project <slug|path> --all [--no-preview]
# dump a built scene as JSON (objects, cameras, lights, markers, keys, world transforms at sampled frames)
$B --background --factory-startup --python-exit-code 1 --python scripts/blender/inspect_scene.py -- --blend projects/<slug>/scenes/s01.blend [--frames 1,84,168] [--match prop] [--out file.json]
```

Exit codes: 0 ok or warnings, 1 the scene failed (report written, `scenes/<sNN>.failed.blend` saved, no stale `<sNN>.blend` left), 2 bad arguments or missing input. Builds are idempotent (factory settings each time, crc32 seeds).

## Layout

| Path | Purpose |
|---|---|
| `build_scene.py` | Entry point: runs the passes, saves the .blend (paths made relative), merges `scenes/build_report.json` |
| `inspect_scene.py` | Read-only JSON dump of a .blend (used by the tests and for review) |
| `lib/` | Passes, one `run()` each: `render_settings`, `environment`, `characters`, `props`, `animation`, `vfx`, `camera`, `lighting`, `validate` (V01–V24 checks + Workbench preview still); `common.py` helpers, `context.py` BuildContext |
| `environments/` | Recipes: `backyard_lawn`, `lunar_surface`, `studio_void`, `gas_giant_bands`, `cloud_deck`; shared elements (sky world without NISHITA, starfield, planet sphere incl. Earth and banded gas giant, atmosphere rim shell, mist pass, cloud volume / fog cards, scatter) |
| `characters/` | `library_asset.py`: loads a library character's built `.blend` (Theo since 2026-12-12) and adapts its Rigify rig to the animation pass (hand IK empties, finger curl, look-at, breathing, grip point). Procedural rig code (`rig.py`, `theo.py`, `face.py`), still used for the generic astronaut and as Theo's fallback if his entry is switched back to `procedural_bpy` |
| `props/library.py` | hammer, feather, rock, meter_post, scale_figure (origin at the grip, long axis +X) |
| `animation/` | Object recipes (ballistic_fall with constant g, flutter_fall with linear drag, spin, shake, float_bob, squash_bounce, path_follow_ease, breathing_object) and character recipes (IK keys, holds, breathing idle, poses, tumble, look_at_switch). Channelbag API, scene-local seconds |
| `cameras/rigs.py` | static, dolly, push-in/pull-out, orbit, crane, track/follow, handheld noise; lens and DOF from shots.json; markers bind shots |
| `vfx/` | ghost_trail, air_streaks, measure_line, cutaway_plane, rim_atmosphere, ballistic_burst (regolith puff, soil burst) |
| `lighting/presets.py` | The 9 schema presets merged with plan rigs |

## Character assets (`build_character.py`, `charbuild/`)

A separate entry point builds a reusable character asset from a library entry's `build` block with MPFB 2 + Rigify (docs/decisions/0008). It was run headless on Theo on 2026-12-12 and is covered by `tests/test_character_pipeline.py` (spec tests plus one temp rebuild, about 25 s).

```bash
uv run scripts/blender/build_character.py --id theo [--no-renders] [--out DIR]   # launches Blender, then makes the review sheets with ffmpeg
```

| Module | Does |
|---|---|
| `charbuild/spec.py` | resolves the `build` block over defaults, checks ranges, wardrobes, recolour rules and clip sources (no bpy) |
| `charbuild/mpfb_gen.py` | MPFB 2.0.18 services: base human, rigs, face parts and clothes, ARKit face units, Rigify generation |
| `charbuild/stylise.py` | head, hand, shoulder and leg scale through a temporary rig, eye enlargement, height normalisation, measurements |
| `charbuild/expressions.py` | bakes the house keys from `config/face_expressions.json` and drives the brows, lashes, teeth and eyes from the body |
| `charbuild/hair.py` | sculpted hair mass grown from the scalp (thickness, top volume, sweep, ridges), parented to the head bone |
| `charbuild/materials.py`, `wardrobe.py` | skin with lip mask, recoloured iris, alpha cards, hair; per-part garment recolour from `build.wardrobes` rules |
| `charbuild/retarget.py` | world-space rotation retarget of clips onto the Rigify FK controls (bone maps in `config/retarget/`), foot-height report |
| `charbuild/assetize.py`, `renders.py` | collection, names, asset mark, textures copied next to the .blend, save; review renders |

Requires the MPFB extension and its asset packs (installed 2026-12-12). Exit codes are as above.

## Plan fields the build adds (additive, optional schema fields)

- `animation.json`: per-scene `placements` (location, rotation, `copy_of`, `visible`, `on_ground`) and track `constraint` `{type, parent: "<char>.hand_R", rotation_deg}` for held props.
- `environment(s).json`: mist `start_m`, `depth_m`, `falloff`, `intensity`.
- `build_report.json`: `vfx` in the pass enum.

## Not built / limits

`mixamo_clip` tracks are refused (clips are retargeted inside the character build, not per scene); pose recipes have no mapping on library asset rigs; physics kinds other than `particles` fail the build with a clear error; Theo's `spacesuit_white` wardrobe is not built. See `.claude/rules/blender-python.md`.
