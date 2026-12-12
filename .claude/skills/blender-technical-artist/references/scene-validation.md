# Scene Validation — the `validate` build pass

The last pass of every build. It inspects the built scene against the plans and writes the result into that scene's entry in `scenes/build_report.json` (schema `build_report`). It never changes the scene. It only reports.

## Severity → report mapping

| Finding | Goes to | Effect on `scenes[].status` |
|---|---|---|
| error | `errors[]` and `passes[validate].messages` | `failed`: the scene must not be rendered |
| warning | `warnings[]` | `warnings`: may render, QC will see it |
| storyboard item absent | `missing[]` (plus error or warning per the table) | per table |
| all clear | nothing | `ok` |

A scene with any error is `failed` even if every other pass was `ok`. The production manager must not start the render stage while any scene is `failed`.

## Frame conventions

Each scene file uses **local frames 1..N**, where N = `timeline.frame_end - timeline.frame_start + 1`. `build_report.scenes[].frame_start/frame_end` record the local range (`1`, `N`). Render frames are written as `render/frames/sNN/0001.png … NNNN.png`, and the assembler concatenates scenes in timeline order.

## Checks

| ID | Check | How (bpy) | Severity | Report field |
|---|---|---|---|---|
| V01 | Frame range matches timeline | `scene.frame_start == 1 and scene.frame_end == N` | error | errors |
| V02 | fps matches timeline | `render.fps == timeline.fps and render.fps_base == 1.0` | error | errors |
| V03 | Resolution matches brief | `resolution_x/y == brief.resolution`; `resolution_percentage` equals the preset value | error | errors |
| V04 | One camera per planned shot | For each `shots.json` shot id `sNN_shMM`: object `sNN__cam__shMM` exists, `type == 'CAMERA'` | error | errors, missing |
| V05 | Shot switching | A timeline marker at `frame_at(shot.start_s)` with `.camera` bound to that shot's camera; `scene.camera` set to the first shot (marker binding verified on 5.2) | error | errors |
| V06 | Camera lens matches plan | `cam.data.lens` at the shot start frame within ±0.5 mm of `start.lens_mm` (or `shot.lens_mm`) | warning | warnings |
| V07 | Storyboard objects present | Each storyboard `objects[].name` → `sNN__prop__<name>` exists and is not `hide_render` | error for objects named in a beat `action`; warning otherwise | missing |
| V08 | Characters present | Each storyboard character `ref` → `sNN__char__<ref>` (armature or root empty) | error | missing |
| V09 | Environment present | Object or collection `sNN__env__<ref>` (or the ENV collection non-empty) and `scene.world` set | error | missing |
| V10 | Something moves | At least one non-camera object has an action, NLA strip, constraint animation, particle system or rigid body in range. Matches the animation.json rule. | error | errors |
| V11 | Every animation track applied | For each `animation.json` track: target exists; for `keyframes`/`mixamo_clip` there is animation data covering `[start_s, end_s]` | error (hero) / warning | errors / warnings |
| V12 | Lights present | LIGHT collection has ≥ 1 light **or** `world strength > 0`; and every `lighting.json` light role exists as `sNN__light__<role>` | error / warning | errors / warnings |
| V13 | No unapplied scale on rigs | Armatures and their skinned meshes: `max(abs(s - 1) for s in ob.scale) < 1e-4` | warning | warnings |
| V14 | No missing textures | For `img in bpy.data.images` with `source == 'FILE'` and no `packed_file`: `os.path.exists(bpy.path.abspath(img.filepath))`. Missing renders magenta. | error | errors |
| V15 | Relative paths | Every image and library path starts with `//` after save | warning | warnings |
| V16 | Triangle budget | Sum of evaluated `loop_triangles` over visible meshes. Warn > 3 M, error > 8 M. Starting budgets for 24 GB; retune in Phase 4 from measured render memory. | warning / error | counts.triangles + warnings/errors |
| V17 | Naming | Objects in house collections match `^s\d{2}__(env|char|prop|fx|cam|light)__[a-z0-9_-]+$` | warning | warnings |
| V18 | Stray objects | Objects outside ENV/CHAR/PROP/FX/CAM/LIGHT | warning | warnings |
| V19 | Render settings match preset | engine, samples, `use_overwrite == False`, `use_placeholder == True`, `image_settings.file_format == 'PNG'`, `media_type == 'IMAGE'`, `view_transform`/`look` == lighting.json `color_management` | error | errors |
| V20 | Subject framed | At each shot's mid frame, `bpy_extras.object_utils.world_to_camera_view(scene, cam, subject_world_pos)` gives x, y in [0, 1] and z > 0. Subject = `look_at` or `dof.focus_target`. | warning | warnings |
| V21 | Vertical safe zone | For 9:16, the subject's projected y (from the top) < 0.80 and x < 0.88. See cinematography-director/references/vertical-composition.md. | warning | warnings |
| V22 | Clip planes sane | `clip_end / clip_start < 1e5` per camera | warning | warnings |
| V23 | Orphans purged | No zero-user meshes, materials or images after `orphans_purge` | info (auto-fixed) | passes messages |
| V24 | Units | `unit_settings.system == 'METRIC' and scale_length == 1.0` | error | errors |

## Counts

Fill `counts` from the scene after evaluation:

```python
objs = list(scene.objects)
counts = {
  "objects": len(objs),
  "meshes": sum(o.type == "MESH" for o in objs),
  "cameras": sum(o.type == "CAMERA" for o in objs),
  "lights": sum(o.type == "LIGHT" for o in objs),
  "armatures": sum(o.type == "ARMATURE" for o in objs),
  "triangles": total_tris,   # V16
}
```

## Preview

After validation (not as part of it), render one quick still at the middle of the first shot with `BLENDER_WORKBENCH` at 50% to `scenes/previews/sNN.png` and record it in `preview`. Workbench needs no lights or materials to be meaningful, so it doubles as a blocking check.

## What validation cannot see

These go to quality-control-director after rendering:

- whether the animation *reads* (timing, weight, expression),
- lighting quality, colour and mood,
- continuity across scenes (wardrobe, props, time of day),
- sync between motion and narration.

The build report lists these as `warnings` only when a cheap proxy exists (e.g. V20 framing).
