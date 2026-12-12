# bpy Conventions — how every studio Blender script is written

Verified against Blender 5.2.2 LTS on this machine (2026-12-12) unless marked otherwise.

## 1. Principle: rebuild from plans

A `.blend` is a **build artefact**. The source of truth is the JSON in `projects/<slug>/` (storyboard, design/, plans/). Every build:

1. starts from an empty file: `bpy.ops.wm.read_factory_settings(use_empty=True)` (0 objects, 1 scene; verified),
2. runs the passes in a fixed order,
3. saves `scenes/sNN.blend` and appends the scene's entry to `scenes/build_report.json`.

Pass order (names match the `build_report.passes[].name` enum):

| # | Pass | Reads | Creates |
|---|---|---|---|
| 1 | `render_settings` | project.json brief, lighting.json `render_preset`, config/render_presets.json, timeline | fps, resolution, frame range, engine, output format, colour management |
| 2 | `environment` | design/environments.json | ENV collection: terrain, sky/world, atmosphere, set props |
| 3 | `characters` | design/cast.json + assets/characters/<id>/ | CHAR collection: appended rigs + meshes |
| 4 | `props` | storyboard objects | PROP collection |
| 5 | `animation` | plans/animation.json + timeline | actions, NLA strips, physics setups/bakes, FX objects |
| 6 | `camera` | plans/shots.json | CAM collection: one camera per shot + targets, markers |
| 7 | `lighting` | plans/lighting.json | LIGHT collection + world strength |
| 8 | `validate` | everything above | checks in `scene-validation.md`, counts, `missing[]` |

`render_settings` runs first so later passes can read fps and frame range. Never hand-edit a `.blend` and render it. If a fix was made interactively (MCP or GUI), port it into the JSON plan or a script, rebuild, and render the rebuilt file.

## 2. Headless invocation

```bash
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
$BLENDER --background --factory-startup --python-exit-code 1 \
  --python scripts/blender/build_scene.py -- --project <slug> --scene s03
```

- **`--background` / `-b`**: no UI. View3D operators and anything needing a window/area fail; use the data API.
- **`--factory-startup`**: ignores user prefs and add-ons, which makes builds reproducible. Consequence: Cycles device preferences are reset, so the render pass must set `preferences.addons["cycles"].preferences.compute_device_type = "METAL"` and enable devices (verified), or pass `-- --cycles-device METAL` on the command line.
- **`--python-exit-code 1`**: without it, Blender exits 0 even after an uncaught Python exception.
- **Argument order matters.** Blender processes CLI arguments left to right. Put `-b`, the `.blend`, `--python`, then render flags (`-s`, `-e`, `-a`), then `--` and script arguments. Everything after `--` is ignored by Blender and read by the script:

```python
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
```

- **Exit-code contract (all studio scripts):** `0` = ok or warnings, `1` = failed (result/report still written), `2` = bad arguments. `sys.exit(code)` from a `--python` script sets Blender's exit code (verified with the build-pass template).

## 3. Collections and naming

Top-level collections in every scene file (created idempotently; see `templates/build_pass.template.py`):

| Collection | Role token | Holds | Colour tag (optional) |
|---|---|---|---|
| `ENV` | `env` | terrain, set dressing, world helpers | `COLOR_04` (green) |
| `CHAR` | `char` | character rigs and meshes | `COLOR_01` (red) |
| `PROP` | `prop` | storyboard objects (hammer, feather…) | `COLOR_03` (yellow) |
| `FX` | `fx` | particles, Ghost Trail copies, Cutaway Plane, Measure Line, labels | `COLOR_06` (violet) |
| `CAM` | `cam` | one camera per shot plus aim targets and paths | `COLOR_05` (blue) |
| `LIGHT` | `light` | all lights and light helpers | `COLOR_02` (orange) |

Object names: **`<scene>__<role>__<name>`**, double underscores, lowercase:

```
s03__char__astronaut      s03__prop__hammer         s03__fx__dust_puff
s03__cam__sh02            s03__cam__sh02_target     s03__cam__sh02_path
s03__light__key           s03__env__moon_surface    s03__env__earth
```

- `<name>` comes from the plan (storyboard object name, cast ref, shot id, light role). Never invent synonyms: the validate pass matches names literally.
- Helper suffixes allowed: `_target`, `_path`, `_root`, `_ctrl`, `_ghost1..3`.
- Datablocks: meshes `<object>_mesh`, materials `mat__<purpose>` (e.g. `mat__ember_orange`, `mat__lunar_regolith`), actions `<object>__<track_id>`.
- Shared house materials are created by one function per material, so the same name always yields the same look.

## 4. Units and scale

- Metric, `scale_length = 1.0`, metres (factory default; verified). **1 Blender unit = 1 m.**
- Characters at real height from their library spec (Theo ≈ 1.78 m). Props at real size (hammer ≈ 0.33 m, feather ≈ 0.25 m).
- Apply scale on meshes and rigs before animating (`scale == (1,1,1)`). Imported FBX from Mixamo often arrives scaled; see character-designer references.
- **Precision:** keep hero action within ~1 km of the origin. Float precision degrades visibly (jitter in deformation and camera) at tens of km. Astronomical scales use proxies: a planet is a 1 km sphere placed far enough to read correctly through the lens, never true-scale geometry. The Scale Ladder device animates between separately scaled sets, not one giant world.
- Camera `clip_start`/`clip_end`: default 0.1 / 1000 m (verified). Set them per shot from the scene extent. Do not use 0.001 / 1e6, which causes depth precision artefacts.

## 5. Data API vs operators

| Prefer | For | Example |
|---|---|---|
| `bpy.data.*.new()` + link | objects, cameras, lights, empties, curves, materials, collections | `bpy.data.objects.new(name, data)` then `coll.objects.link(ob)` |
| `bmesh` | procedural mesh geometry | build in bmesh, `bm.to_mesh(me)`, `bm.free()` |
| Geometry Nodes modifiers | scatter, terrain detail, instancing | node groups created by script |
| Operators (`bpy.ops`) | only where the data API has no equivalent: FBX/glTF import, primitive add, save, purge | `bpy.ops.import_scene.fbx(filepath=...)` |

Operator rules in background mode:
- `bpy.ops.mesh.primitive_*_add` works headless (verified). The new object becomes active **and selected**: read it from `bpy.context.active_object` immediately and rename it.
- Operators act on the active object and selection. Set both explicitly before each call (`view_layer.objects.active = ob`, `ob.select_set(True)`) and deselect everything else.
- Many operators require Object Mode. If a script enters Edit Mode, leave it in a `finally:` block.
- For operators that need an area or region, use `with bpy.context.temp_override(...)` (available; verified), or better, find the data-API route.

Reading computed values:
- After changing transforms or constraints, call `bpy.context.view_layer.update()` before reading `matrix_world`.
- For modifier and constraint results use the evaluated depsgraph: `dg = bpy.context.evaluated_depsgraph_get(); ob.evaluated_get(dg)` (verified).
- Triangle counts: `me = ob.evaluated_get(dg).to_mesh(); me.calc_loop_triangles(); len(me.loop_triangles)`, then `ob_eval.to_mesh_clear()`.

## 6. Animation API in Blender 5.x (slotted actions)

`Action.fcurves` **no longer exists** in 5.2 (verified: `hasattr(action, "fcurves") == False`). Actions have `layers` and `slots`, and the F-Curves live in a channelbag:

```python
from bpy_extras import anim_utils
ob.keyframe_insert("location", frame=1)        # creates action + slot automatically
ad = ob.animation_data
cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
for fc in cb.fcurves:                          # ('location', 0..2)
    for kp in fc.keyframe_points:
        kp.interpolation = "BEZIER"; kp.easing = "EASE_IN_OUT"
```

Also available (verified): `anim_utils.action_ensure_channelbag_for_slot`, `anim_utils.animdata_get_channelbag_for_assigned_slot`. Old tutorials using `action.fcurves.new()` / `action.fcurves.find()` fail on 5.x; translate them through the channelbag.

Time conversion (plans are scene-local seconds; the `.blend` uses local frames starting at 1):

```python
def frame_at(t_s: float, fps: int) -> int:
    return 1 + round(t_s * fps)
```

## 7. Deterministic builds

- Seed every random source from `zlib.crc32(f"{project}:{scene}:{pass}")` (template helper `deterministic_seed`). Use a local `random.Random(seed)`, never module-level `random` or time-based values.
- Particle systems: set `psys.seed`. Geometry Nodes: feed the seed into every Random Value / Distribute Points node. Noise textures: derive the W/offset from the seed.
- Environment recipes take `seed` from `environments.json → build.seed` when present. That overrides the derived seed, so a set can be re-rolled on purpose.
- Iterate plan lists in file order and dict keys sorted. Never depend on `bpy.data` iteration order for anything visible.

## 8. Error handling and logging

Every script and pass follows the template:

- Logger named `pass.<name>` (or `build`, `render`), with lines prefixed `[pass.<name>] LEVEL msg` to stderr. Blender's own output is noisy, so grep for the prefix.
- `try/except Exception` around the work. On failure: log, append `ERROR <Type>: <msg>` plus the last traceback lines to `messages`, write the result anyway, exit 1.
- Results are written atomically (`tmp` then `replace`), so a crash never leaves half a JSON file.
- Never swallow an error into a warning when the storyboard depends on the thing that failed: a missing hero object is an error, a missing background prop is a warning.
- Never print secrets. Blender scripts never read `ELEVENLABS_API_KEY`.

## 9. Saving

```python
bpy.ops.wm.save_as_mainfile(filepath=str(path.resolve()), relative_remap=True, compress=True)
```

- `relative_remap=True` rewrites external paths (textures, libraries) relative to the new file (`//...`). The project folder can then move without breaking.
- Call `bpy.ops.file.make_paths_relative()` before saving if images were loaded with absolute paths (operator exists; verified).
- Library assets (characters, environments) are **appended**, not linked, in Phase 4. Rebuilds re-append, so library updates still propagate, and a linked armature would need library overrides before it can be animated. Revisit only if file sizes become a problem.
- Do not pack textures into scene files. Keep them in `assets/textures/` and registered in `assets/registry.json`.

## 10. Memory hygiene (24 GB unified memory shared with the GPU)

- **One scene per Blender process.** Build `s01`, exit, then build `s02`. Fresh processes leak nothing and parallelise later.
- Purge orphans before saving: `bpy.data.orphans_purge(do_recursive=True)` (exists; verified).
- Instance repeated geometry (collection instances or Geometry Nodes instances); never duplicate real meshes for scatter.
- Subdivision: viewport level 0–1, render level ≤ 2. `render.use_simplify` with `simplify_subdivision_render` is the global brake for drafts.
- Textures ≤ 4K (2K for anything not in a hero close-up). Cycles can also clamp with `cycles.texture_limit_render` (`'OFF'…'8192'`; verified). EEVEE has no render-time texture clamp, so enforce sizes at asset intake.
- Do not open a `.blend` in the GUI while a headless render of the same scene runs.

## 11. Defaults that bite

| Default after `read_factory_settings(use_empty=True)` | Studio value | Set in pass |
|---|---|---|
| fps 24 | from timeline (30) | render_settings |
| 1920 × 1080 | from brief (1080 × 1920 vertical) | render_settings |
| engine `BLENDER_EEVEE` | from preset | render_settings |
| view transform `AgX`, look `None` | AgX + `AgX - Punchy` (house) | render_settings |
| no world | world from environment recipe | environment |
| no camera | camera per shot + markers | camera |
| frame range 1–250 | 1–N from timeline | render_settings |
| `use_overwrite = True` | `False` (resumable) | render_settings |
| `use_placeholder = False` | `True` | render_settings |
