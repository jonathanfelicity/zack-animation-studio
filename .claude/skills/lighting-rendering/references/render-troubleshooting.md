# Render Troubleshooting — detect, diagnose, fix

Each problem lists how to **detect** it automatically (render runner, `check_frames.py`, QC) and by eye, the usual causes, and the fix. The ffmpeg analysis filters named here exist in the local build (verified: `blackdetect`, `blackframe`, `signalstats`, `freezedetect`, `scdet`, `ebur128`, `thumbnail`, `tile`, `select`). They do not need libass or freetype.

## Quick triage table

| Symptom | First check | Most likely cause |
|---|---|---|
| All-black frames | does the Workbench render show geometry? | no lights/world energy, wrong camera, camera inside geometry, collection excluded |
| All-white or blown frames | exposure, sun energy, world strength | sun `energy` far too high, world strength > 5, exposure set |
| Magenta / pink surfaces | validation V14 | missing image texture |
| Speckles (Cycles) | which material sparkles? | caustics, tiny bright lights, sharp glossy |
| Shimmer between frames | which element flickers? | low samples on volumes/shadows, noise not animated or denoiser flicker |
| Render stopped mid-scene | zero-byte PNG present? | crash or OOM; placeholder left behind |
| Very slow frame | Cycles `Mem:` and frame `Time:` lines | volumetrics, high bounce counts, huge textures |
| Colours flat or washed | view transform and look | not AgX, or EXR encoded without a transform |
| Wrong size video | `resolution_percentage` | left at 50% from preview |

---

## 1. Black frames

**Detect:** `ffmpeg -i render/clips/s03.mov -vf blackdetect=d=0.04:pix_th=0.05 -an -f null - 2>&1 | grep black_start`. Per frame: `signalstats` YAVG < 16 (8-bit). Unexpected black frames in a scene that is not a deliberate fade are a **blocker** in QC.

**Causes → fixes**
- No camera bound at that frame: missing marker or `scene.camera` unset. Rebuild the camera pass and check V04/V05.
- Lights at 0, world strength 0 *and* no emissive materials. Check `lighting.json`, re-run the lighting pass.
- Camera inside geometry or behind a wall. Check shot positions against the environment scale.
- `clip_start` too large or `clip_end` too small. Fix in the camera pass (V22).
- Collection excluded from the view layer or `hide_render` on everything. Check V07 to V09.
- EEVEE shader compile failure (rare). The log shows a GLSL/Metal error. Simplify the material and report the node setup.

## 2. White or overexposed frames

**Detect:** `signalstats` YAVG > 235 or YHIGH saturating on most frames; by eye, clipped highlights on faces.
**Causes → fixes:** sun `energy` in the hundreds (W/m² vs W confusion: SUN is irradiance, 3–8 is daylight); area lights in kW at close range; world HDRI strength > 2; exposure left at +2 from a night scene. Return to the recipe values in `lighting-recipes.md`.

## 3. Fireflies (Cycles)

**Detect:** isolated bright pixels that change every frame; `scdet` scores spike on static shots.
**Fixes, in order:**
1. `cycles.sample_clamp_indirect = 10` (verified property). Use `sample_clamp_direct` only if direct light causes it.
2. `cycles.blur_glossy = 1.0` (filter glossy; verified).
3. Disable caustics: `caustics_reflective = False`, `caustics_refractive = False`.
4. Enlarge tiny bright lights (bigger `size` / `shadow_soft_size`, same energy).
5. Raise samples or lower `adaptive_threshold`, and keep OIDN denoising on.

## 4. Pink / magenta textures

**Detect:** build validation V14 (missing image paths) **before** rendering; in frames, a magenta pixel ratio check (R > 200, G < 60, B > 200 over > 0.5% of pixels).
**Causes → fixes:** absolute path from another machine, a texture file moved or renamed, or a library asset not copied into `assets/textures/`. Fix the path in the asset, register the file in `assets/registry.json`, and rebuild with `relative_remap=True`.

## 5. Flicker and temporal noise

**Detect:** frame-to-frame YAVG delta: `signalstats` per frame, flag deltas > 3 on shots where nothing big changes. By eye, play at 100% on a phone-size preview.
**Causes → fixes**
- EEVEE volumetrics: lower `volumetric_tile_size` ("8" → "4"), raise `volumetric_samples`, add `volumetric_light_clamp`.
- EEVEE soft shadows: raise `shadow_ray_count` / `shadow_step_count` (both exist on 5.2) and `taa_render_samples`.
- Cycles noise pattern frozen or swimming: set `cycles.use_animated_seed = True` (verified) so noise varies per frame and the denoiser behaves consistently.
- Denoiser flicker on low samples: raise samples on the problem shot only.
- Animated procedural textures whose scale crosses pixel size (moiré). Increase roughness or blur the texture and avoid ultra-fine patterns at 1080 px.

## 6. Metal / GPU errors

**Detect:** render log lines containing `Metal`, `GPU`, `out of memory`, `kernel`, or the frame `Time:` jumping ×10.
**Facts:** Cycles device on this Mac is `METAL` (`OPTIX`, `CUDA`, `HIP` are not available). First Cycles render after an update compiles kernels and can take minutes.
**Fixes:** retry the scene once. If it is repeatable, reduce memory (§7) or fall back to CPU for that scene (`-- --cycles-device CPU`; much slower; note it in `render.json → errors`). Never switch a whole production to CPU without telling the production manager.

## 7. Out of memory / system freeze

**Detect:** process killed (non-zero exit, no `Saved:` for the current frame), zero-byte placeholder left, macOS memory pressure red, `/usr/bin/time -l` max RSS near 16 GB+.
**Fixes:** follow the order in `render-presets.md` (textures 2K → instancing → subdivision −1 → simplify → smaller `tile_size`). Close other apps. Never run two final renders in parallel on 24 GB.

## 8. Crashed mid-sequence (recovery procedure)

1. Read the last `Saved:` line in the render log. That frame and earlier are probably good.
2. Delete placeholders and damaged frames:
   `find projects/<slug>/render/frames/sNN -name '*.png' -size 0 -print -delete`
   Also delete any PNG that fails to decode (`check_frames.py`, Phase 5; until then `ffprobe -v error <png>` per suspect frame).
3. Re-run **the same command**. Existing frames are skipped (verified behaviour with `use_overwrite = False`).
4. Update `render.json`: `attempts += 1`, append the error, recompute `frames_rendered`, `missing_frames`, `invalid_frames`.
5. Same scene fails on the same frame twice: stop, mark `failed`, and report the frame number and the last log lines to the production manager. That frame's content (a sim, a volume) is the suspect.

## 9. Colour-management mismatches

**Detect:** frames look flat and greyish (Standard vs AgX mix-up) or highlights clip and hue-shift (no AgX). Validation V19 compares `view_transform`/`look` with `lighting.json`.
**Fixes:** the render_settings pass sets `view_transform = "AgX"`, `look = "AgX - Punchy"` (valid names on 5.2). Do not mix scenes rendered with different transforms in one video. Encode PNG (display-referred sRGB) with BT.709 tags in the assembly stage.

## 10. Wrong resolution, aspect or frame count

**Detect:** `ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames -of csv=p=0 render/clips/sNN.mov`; compare with the brief and `frames_expected`.
**Causes → fixes:** `resolution_percentage` left at 50 after preview (render from a rebuilt file with the final preset); frame range not matching the timeline (V01; rebuild). A missing frame at the sequence end is usually a wrong `-e`. Use the timeline count.

## 11. Motion looks stuttery

**Detect:** by eye on fast pans and orbits; `freezedetect` catches accidental holds (duplicate frames): `ffmpeg -i clip.mov -vf freezedetect=n=0.001:d=0.2 -f null -`.
**Fixes:** enable `render.use_motion_blur` (shutter 0.5) for fast camera moves; slow pans to ≤ 30°/s; check that the fps of `.blend` equals the timeline (V02).

## Evidence for QC

For every resolved incident, add a line to the render log (`templates/render-log.md`) with scene, frame(s), symptom, cause, fix and attempt count. QC reads `render.json → errors` and the render log when judging render checks.
