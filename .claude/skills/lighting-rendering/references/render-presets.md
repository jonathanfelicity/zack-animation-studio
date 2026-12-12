# Render Presets — settings, engine choice, resumable rendering on M5 / 24 GB

Source of truth: `config/render_presets.json`. This document explains each field, maps it to verified Blender 5.2.2 identifiers, and records the rendering procedure.

## Property mapping (verified headless on Blender 5.2.2, 2026-12-12)

| `render_presets.json` | Blender property | Verified | Note |
|---|---|---|---|
| `engine` | `scene.render.engine` | yes: `BLENDER_EEVEE`, `CYCLES`, `BLENDER_WORKBENCH` (`BLENDER_EEVEE_NEXT` is rejected) | |
| `resolution_percentage` | `scene.render.resolution_percentage` | yes | resolution x/y come from the project brief |
| `common.output.file_format` | `scene.render.image_settings.file_format = "PNG"` | yes | set `image_settings.media_type = "IMAGE"` first (new in 5.x; enum IMAGE / MULTI_LAYER_IMAGE / VIDEO) |
| `common.output.color_mode` / `color_depth` / `compression` | `image_settings.color_mode` ("RGB"), `.color_depth` ("8"), `.compression` (15) | yes | |
| `common.use_overwrite` | `scene.render.use_overwrite = False` | yes | skips frames that already exist |
| `common.use_placeholder` | `scene.render.use_placeholder = True` | yes | writes an empty file when a frame starts |
| `common.use_persistent_data` | `scene.render.use_persistent_data` | yes (key renamed from `persistent_data` to match) | keeps scene data between frames; Cycles speed-up |
| `eevee.taa_render_samples` | `scene.eevee.taa_render_samples` | yes (default 64) | |
| `eevee.use_raytracing` | `scene.eevee.use_raytracing` | yes (default False) | screen-space/probe ray tracing for reflections and GI |
| `eevee.use_shadows` | `scene.eevee.use_shadows` | yes (default True) | |
| `eevee.volumetric_tile_size` | `scene.eevee.volumetric_tile_size` | yes ("1","2","4","8","16"; default "8") | bigger = faster, blurrier volumes |
| `cycles.device` | `scene.cycles.device = "GPU"` | yes | |
| `cycles.compute_device_type` | **preference, not scene**: `preferences.addons["cycles"].preferences.compute_device_type = "METAL"`, then `get_devices()` and enable the GPU | yes (Apple M5 GPU 10 cores detected) | not saved in the `.blend`; `--factory-startup` resets it to factory defaults (measured here: METAL, device list empty until `get_devices()`). The runner sets it every run, or passes `-- --cycles-device METAL`. See `key_notes` in the config |
| `cycles.texture_limit_render` | `scene.cycles.texture_limit_render = "4096"` | yes (enum OFF/128…8192) | **Cycles-only** (moved from `common.max_texture_size`). EEVEE has no render-time texture limit, so enforce ≤ 4K at asset intake |
| `cycles.samples` / `adaptive_threshold` | `scene.cycles.samples`, `.adaptive_threshold` (+ `use_adaptive_sampling`) | yes (defaults 4096 / 0.01) | |
| `cycles.use_denoising` / `denoiser` | `scene.cycles.use_denoising`, `.denoiser = "OPENIMAGEDENOISE"` | yes; `OPTIX` is rejected on Mac | `denoising_use_gpu` also exists |
| `cycles.max_bounces` | `scene.cycles.max_bounces` | yes (default 12) | |
| `cycles.tile_size` | `scene.cycles.tile_size` | yes (default 2048) | 1024 is a safe memory middle ground |

Not present on 5.2 (so never put them in the config): `eevee.use_bloom`, `eevee.use_gtao`, `eevee.use_motion_blur`, `eevee.motion_blur_shutter`. Motion blur is `render.use_motion_blur` / `render.motion_blur_shutter`. Bloom is a compositor Glare node with menu input `Type = "Bloom"`.

## The presets

| Preset | Engine | Res % | Purpose | Use when |
|---|---|---|---|---|
| `workbench_layout` | WORKBENCH | 50 | animatic: timing, framing, motion | first render of every scene; QC of blocking |
| `eevee_preview` | EEVEE, 16 spp, no RT | 50 | review renders | animation and lighting approval passes |
| `eevee_final` | EEVEE, 64 spp, RT on | 100 | **house delivery default** | final render unless a scene needs Cycles |
| `cycles_final` | Cycles Metal, 128 spp, adaptive 0.02, OIDN | 100 | hero shots needing true GI, glass, caustics | per scene, flagged in `lighting.json` |

`render.json → resolution` records the **base** resolution from the brief (e.g. 1080 × 1920). Actual frame pixels = base × the preset's `resolution_percentage` (`eevee_preview` at 50% gives 540 × 960 frames). The video-editor scales to the delivery size and QC flags any delivery rendered below 100%.

A project's default is `project.json → settings.render_preset`. A scene can override in `lighting.json → render_preset` only through a production-manager decision (it changes render time).

## EEVEE vs Cycles on this machine

| Need | EEVEE | Cycles (Metal) |
|---|---|---|
| Stylised house look, many frames | **yes** | overkill |
| Fast iteration, previews | **yes** | slow |
| Glass, water refraction, caustics | approximate | **yes** |
| Large soft interior bounce light | ok with RT/fast GI | **better** |
| Volumetric god rays | ok (tile 8; costly) | heavy (noise + time) |
| Motion blur | yes (`render.use_motion_blur`) | yes, slower |
| Hair/fur | ok | better but slow |
| Predictable frame time | **yes** | varies with lighting complexity |

Measured floor (trivial test scene, sphere + plane, 1080×1920 at 25%, 16 spp; 2026-12-12): EEVEE ≈ 0.19 s/frame, Cycles Metal ≈ 1.06 s/frame (incl. per-frame sync), Blender process start ≈ 0.3–0.4 s. Real scenes will be many times slower. Use the measurement method below before committing to a schedule. Cycles reported `Mem: 5825M` even on the trivial scene, so treat Cycles' `Mem:` figure as including fixed Metal/kernel overhead and compare deltas between scenes.

## Resumable frame-sequence rendering (verified)

Always render **PNG sequences**, never video files directly from Blender. A crash loses one frame, not the clip.

```bash
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
P=projects/<slug>
# EEVEE (the scene file already carries engine and preset settings from the build)
$BLENDER -b $P/scenes/s03.blend -o //../render/frames/s03/#### -s 1 -e 312 -a
# Cycles on Metal (device prefs are not in the .blend; pass the device explicitly)
$BLENDER -b $P/scenes/s03.blend -o //../render/frames/s03/#### -s 1 -e 312 -a -- --cycles-device METAL
```

- Argument order matters: `-b file.blend` → `-o` → `-s`/`-e` → `-a`. Flags after `-a` do not affect that render. `--` and anything after it come last.
- `-o //../render/frames/s03/####` is relative to the `.blend` (in `scenes/`) and writes `render/frames/s03/0001.png …` (verified; Blender creates the folder). Extension is added automatically (`use_file_extension`).
- With `use_overwrite = False` + `use_placeholder = True` (set by the build), re-running the same command **skips existing frames** and renders only missing ones (verified: deleted frames 3 and 5 of 6; the rerun logged `Skipping existing frame` for 1, 2, 4, 6 and re-rendered 3 and 5).
- **Trap: crashed placeholders.** A crash mid-frame leaves a **zero-byte** placeholder, and a resume would skip it. Before every resume, delete zero-byte and unreadable frames:
  ```bash
  find projects/<slug>/render/frames/s03 -name '*.png' -size 0 -print -delete
  ```
  `scripts/rendering/check_frames.py` (Phase 5) does this plus readability and black-frame checks, and records `missing_frames` / `invalid_frames` in `render.json`.
- Render log lines on 5.2 look like `00:00.489  render | Saved: '<path>'` and `render | Time: 00:00.19 (Saving: 00:00.04)`. Cycles adds `Fra: 2 | Mem: 5834M | Sample 16/16`. The runner parses `Saved:` (frame done), `Time:` (frame time) and `Mem:` (Cycles memory).

## Per-scene workflow

1. One scene per Blender process (memory hygiene, isolation, retry granularity).
2. Order: optional `workbench_layout` blocking pass, then the `preview` stage (`eevee_preview` at 50 %, `render/preview.json` `kind: "preview"`, frames in `render/preview/frames/sNN`), then the preview review, then the final preset (`render/render.json` `kind: "final"`). Never jump to final without a passed preview review.
3. Status per scene goes into `render/preview.json` or `render/render.json` (`pending → rendering → done | partial | failed`).
4. `done` only when `frames_rendered == frames_expected` and `missing_frames` and `invalid_frames` are empty. The render schema enforces the empty lists for `done`.
5. Encode a per-scene intermediate (`render/clips/sNN.mov`) only after the frames check passes. That is the video-editor's input.

## Measuring expected render time (do this before every final render)

1. Render three probe frames per scene at the final preset: first, middle, the most complex (the busiest beat):
   `$BLENDER -b scenes/s03.blend -o //../render/probe/s03_#### -f 1,156,290` (comma list, no spaces; verified)
2. Read each frame's `Time:` line. Take the maximum of the three, not the average (complex frames dominate).
3. Estimate: `scene_time ≈ max_frame_time × frames_expected + 2 s` (process plus first-frame shader compile).
4. Record the estimates in `templates/render-log.md`. If the total exceeds the budget agreed with the user, drop to `eevee_preview` quality knobs (samples, RT off, volumetric tile 16), reduce `resolution_percentage` for drafts, or simplify the scene. Never silently lower the delivery resolution.
5. First Cycles render after a Blender update compiles Metal kernels, which can take minutes. Do not treat that as the per-frame time.

## Memory budget (24 GB unified, shared by CPU and GPU)

| Consumer | Budget |
|---|---|
| macOS + apps (Claude Code, browser) | 6–8 GB: close heavy apps during final renders |
| Blender scene + textures + GPU buffers | target ≤ 12 GB peak, hard ceiling 16 GB |
| Headroom (swap is a crash risk) | ≥ 2 GB |

Measure: `/usr/bin/time -l <blender command>` reports maximum resident set size; Cycles prints `Mem:` per frame; watch `memory_pressure` during the probe frames. Unified GPU allocations may not all appear in RSS. Verify which metric tracks reality in Phase 5 and update this section.

Reducing memory, in order of least visual cost: textures to 2K on non-hero objects → instance instead of duplicate → subdivision render level −1 → `render.use_simplify` → split a heavy scene into layers (only with production-manager approval) → Cycles `tile_size` 512.

## Resolution and 4K policy

- Drafts use `resolution_percentage` (50%), never a different resolution in the brief.
- Delivery 1080 × 1920 (vertical) / 1920 × 1080 (horizontal) by default.
- 4K (`vertical_4k` 2160 × 3840 / `horizontal_4k` 3840 × 2160 in `deliveries`) **only** with `eevee_final`, **only** after a probe-frame timing test, and only when the user asked for it. Expect ~4× the frame time and ~4× the frame storage.
- Disk: PNG frames at 1080 × 1920, 8-bit, typically a few MB each, so a 30 s scene set is a few GB. Check `df -h` before 4K (251 GB free at inspection).

## Colour management in renders

Set by the render_settings pass from `lighting.json → color_management`. House default: `view_transform = "AgX"`, `look = "AgX - Punchy"` (both verified valid on 5.2; plain "Punchy" is rejected). PNG output is display-referred sRGB, ready for encoding. If EXR is ever used (compositing), it is linear and must go through a view transform before encoding.
