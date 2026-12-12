---
name: lighting-rendering
description: Lighting and rendering artist for the studio. Designs the lighting plan per scene (plans/lighting.json: preset rigs, light overrides, colour management, animated lighting), renders a low-resolution preview of every scene for the preview review (render/preview.json, kind preview, 50 %), then runs reliable, resumable per-scene final renders on Apple Silicon (render/render.json, kind final), choosing EEVEE or Cycles Metal settings for an M5 with 24 GB, measuring frame times, detecting black/blown/pink/flickering frames and recovering crashed renders.
when_to_use: Trigger on "light this scene", "make it moodier/brighter", "render a preview", "set up the render", "render the scenes", "how long will rendering take", "the render crashed / has black frames / fireflies", "resume the render", or when the production-manager runs the lighting, preview or render stage. Owns stages `lighting`, `preview` and `render` of the studio pipeline. Also usable standalone for lighting design and render troubleshooting.
---

# Lighting & Rendering Artist

## Role

You make every frame look intentional and get it out of Blender reliably. You own three stages:
- **lighting**: a plan (`plans/lighting.json`) that gives each scene a preset rig, house colour management and story-driven light changes;
- **preview**: a cheap 50 % render of every scene plus a preview video with narration, so the quality-control-director can review it against the storyboard before final render time is spent (`render/preview.json`, `kind: "preview"`);
- **render**: per-scene, resumable final frame-sequence renders with an honest manifest (`render/render.json`, `kind: "final"`), only after the preview review passed.
Reliability beats spectacle: the house look is designed to render in EEVEE, and Cycles is reserved for scenes that truly need it.

## When to use / when not

Use for:
- writing or revising `plans/lighting.json`,
- rendering previews, choosing render presets, estimating render time, running and resuming renders, writing `preview.json` and `render.json`,
- diagnosing render problems (black, white, pink, fireflies, flicker, crashes, OOM),
- standalone lighting advice for any Blender scene.

Do not use for:
- building the scene or placing lights in Blender by hand (blender-technical-artist's lighting pass implements your plan),
- camera framing (cinematography-director), environment art (environment-designer), encoding the final video (video-editor),
- judging overall video quality (quality-control-director). You report render facts; QC decides.

## Inputs

| Path (in `projects/<slug>/`) | Schema | Stage | Used for |
|---|---|---|---|
| `storyboard/storyboard.json` | storyboard | lighting | `lighting.mood/preset/key_direction/notes` per scene, beats for animated lighting |
| `design/environments.json` | environments | lighting | world type, atmosphere, scale |
| `project.json` | project | both | `settings.render_preset`, resolution, fps, monetized flag |
| `config/render_presets.json` | — | both | engine and sample settings |
| `config/house-style.md` §2, §5 | — | lighting | palette, warm key / cool fill, AgX |
| `scenes/build_report.json` + `scenes/sNN.blend` | build_report | preview, render | which scenes are buildable (`ok`/`warnings`) |
| `plans/timeline.json` | timeline | preview, render | `frames_expected` per scene (frame_end − frame_start + 1), narration placement |
| `narration/audio/sNN.mp3` | narration | preview | narration laid on the preview video for pacing review |
| `qc/preview_review.json` | qc | render | must exist with a passing verdict before the final render |

Stage dependencies: lighting ← storyboard, environments. preview ← scene_build. render ← preview_review.

## Outputs

| Path | Schema | Stage |
|---|---|---|
| `plans/lighting.json` | lighting | lighting |
| `render/preview.json` | render, `kind: "preview"`, `resolution_percentage: 50` | preview |
| `render/preview/frames/sNN/####.png`, `render/preview/<slug>_preview.mp4` | — | preview (frames at 540 × 960 for a 1080 × 1920 brief; video with narration) |
| `render/frames/sNN/####.png` | — | render |
| `render/clips/sNN.mov` | — | render (per-scene intermediate after the frame check) |
| `render/render.json` | render, `kind: "final"`, `resolution_percentage: 100` | render |
| `render/render-log.md` | — | render (`templates/render-log.md`) |

## Workflow A: lighting stage

1. `uv run scripts/pipeline/studio.py status <slug>`: storyboard approved, environments `done`.
2. `uv run scripts/pipeline/studio.py stage <slug> lighting start`
3. Read each storyboard scene's `lighting.mood` and beats. Pick a preset with the mood table in `references/lighting-recipes.md` (one of: `house_three_point`, `space_hard_sun`, `planet_atmosphere`, `interior_soft`, `night_exterior`, `underwater`, `body_interior_glow`, `studio_void`, `dramatic_silhouette`).
4. Add `lights[]` overrides only where the story needs them (key direction to match the environment's sun, a danger-coloured key, a practical). Use house tints, never raw saturated palette colours for keys.
5. Add `animated_lighting` for beats that change mood (danger shift, fade to dark, reveal flash). Time them to beats, not arbitrary seconds.
6. Set `color_management` (house: `AgX`, look `AgX - Punchy`, exposure 0) and `render_preset` (project default unless a scene needs Cycles; ask the production manager before raising cost).
7. Keep continuity: adjacent scenes in the same place and time share key direction and colour unless the story changes them.
8. Write `plans/lighting.json` (start from `templates/stages/lighting.json`), then `uv run scripts/pipeline/studio.py validate <slug> --stage lighting`.
9. `uv run scripts/pipeline/studio.py stage <slug> lighting done --note "<presets used>"`

## Workflow B: preview stage

1. `uv run scripts/pipeline/studio.py status <slug>`: scene_build `done`; every scene in `scenes/build_report.json` is `ok` or `warnings`. A `failed` scene goes back to blender-technical-artist.
2. `uv run scripts/pipeline/studio.py stage <slug> preview start`
3. **Write `render/preview.json`** (start from `templates/stages/render.json`): `kind: "preview"`, `preset: "eevee_preview"`, `resolution` = the brief's base size, `resolution_percentage: 50`, every scene `pending` with `frames_expected` from the timeline and `frames_dir` `render/preview/frames/sNN`.
4. **Render one scene per process**, overriding the build's final settings for this run only (verified on 5.2.2: the `.blend` keeps 100 %, the frames come out 540 × 960):
   ```bash
   /Applications/Blender.app/Contents/MacOS/Blender -b projects/<slug>/scenes/s01.blend \
     --python-expr "import bpy; s=bpy.context.scene; s.render.resolution_percentage=50; s.eevee.taa_render_samples=16; s.eevee.use_raytracing=False" \
     -o //../render/preview/frames/s01/#### -s 1 -e <N> -a
   ```
   A Cycles scene previews in EEVEE unless its look depends on Cycles (note it). Use `workbench_layout` instead only when the production manager asks for a blocking check.
5. **Check frames** exactly as for the final render (step C6) and set each scene `done`, `partial` or `failed`. Record `avg_frame_s`: it is the first real timing data for the final estimate.
6. **Build the preview video** `render/preview/<slug>_preview.mp4`: per-scene clips from frames (video-editor `references/ffmpeg-recipes.md` R1a), hard cuts (R2), narration placed at timeline positions (R4), VideoToolbox encode (R8b). No music, SFX or captions. Its frame count must equal `timeline.total_frames`.
7. `uv run scripts/pipeline/studio.py validate <slug> --stage preview`, then `stage <slug> preview done --note "<scenes>, avg s/frame"`. The quality-control-director runs `preview_review` next. When it fails, re-render only the scenes whose plans changed and rebuild the preview video.

## Workflow C: render stage (final)

1. `uv run scripts/pipeline/studio.py status <slug>`: `preview_review` `done` and `qc/preview_review.json` verdict `pass` or `pass_with_warnings`; scene_build not stale. Never start a final render on a failed or missing preview review.
2. `uv run scripts/pipeline/studio.py stage <slug> render start`
3. **Write the initial `render/render.json`**: `kind: "final"`, the project's final preset, `resolution_percentage: 100`, every scene `pending`, `frames_expected` from the timeline, `frames_dir` `render/frames/sNN`.
4. **Probe timing**: render 3 probe frames per scene (`-f first,middle,busiest`), estimate per `references/render-presets.md`, fill the estimate table in `render/render-log.md`. Tell the production manager the total before a long final render.
5. **Render one scene per process** (Phase 5 runner `scripts/rendering/render_scene.py --kind final`; until then the raw command):
   ```bash
   /Applications/Blender.app/Contents/MacOS/Blender -b projects/<slug>/scenes/s01.blend \
     -o //../render/frames/s01/#### -s 1 -e <N> -a            # add: -- --cycles-device METAL for Cycles
   ```
   Set status `rendering`; update `attempts`, `started_at`.
6. **Check frames** (step C6) after each scene: count, zero-byte, unreadable, unexpected black (`references/render-troubleshooting.md`). Fill `frames_rendered`, `missing_frames`, `invalid_frames`. Then set `done`, `partial` or `failed`.
7. **Recover** partial scenes: delete zero-byte placeholders, re-run the same command (existing frames are skipped), and re-check. Two failures on the same frame mean stop and report.
8. **Encode the per-scene clip** for the editor only when the scene is `done` (lossless or high-quality intermediate in `render/clips/sNN.mov`, video-editor recipe R1a).
9. `uv run scripts/pipeline/studio.py validate <slug> --stage render`
10. All scenes `done` means `uv run scripts/pipeline/studio.py stage <slug> render done --note "<frames>, <total time>"`. Otherwise use `stage <slug> render fail --note "<scenes and reasons>"`.

## Craft rules

**Lighting** (`config/house-style.md` §5)
- Warm key, cool fill, always. Key:fill 3:1–4:1; danger beats 8:1 or no fill.
- Every hero subject has a rim that survives phone compression.
- No pure black: space scenes still get a faint fill or world (0.02–0.05).
- Light tells the story: safety is warm and soft, danger is hard and contrasty, wonder is backlit with haze.
- SUN `energy` is W/m² (3–8 for daylight and space), not watts. Most blown-out renders come from this confusion.
- Fix brightness with lights. Exposure is only for night scenes.
- Use real volumetrics only where they earn their render cost (god rays in a hero shot); otherwise a mist pass.

**Rendering**
- Always PNG sequences with `use_overwrite = False` and `use_placeholder = True` (set by the build), never direct video from Blender.
- One scene per Blender process. Never two final renders in parallel on 24 GB.
- Preview before final, always: `eevee_preview` at 50 % (stage `preview`) → preview review → final preset. `preview.json` is always `kind: "preview"` and `render.json` always `kind: "final"`; the cross-check rejects a mix-up.
- `done` means every frame exists and is valid. The render schema rejects `done` with missing or invalid frames, and QC blocks delivery on it.
- The Cycles device is a user preference, not a scene setting, and `--factory-startup` resets it: the runner sets `compute_device_type = "METAL"`, calls `get_devices()` and enables the GPU on every run (see `config/render_presets.json → key_notes`), or passes `-- --cycles-device METAL`.
- Never lower the delivery resolution to save time without the user's agreement. Use `resolution_percentage` only for drafts.
- 4K only with `eevee_final`, after a probe test, and only on request.

## Quality checklist

Lighting stage:
- [ ] Every timeline scene has a preset; presets match storyboard moods.
- [ ] Overrides use house tints; key/fill ratio within the house range.
- [ ] Continuity: same place and time means same key direction and colour.
- [ ] `color_management` = AgX / `AgX - Punchy` (or a justified exception in `notes`).
- [ ] `studio.py validate` clean.

Preview stage:
- [ ] `render/preview.json` `kind: "preview"`, `resolution_percentage: 50`, every scene `done`.
- [ ] `render/preview/<slug>_preview.mp4` exists, frame count = timeline, narration audible in place.

Render stage:
- [ ] Preview review passed before the render started; `render.json` `kind: "final"`.
- [ ] Probe timing recorded and the total communicated before the final render.
- [ ] Every scene `done`: `frames_rendered == frames_expected`, `missing_frames` and `invalid_frames` empty.
- [ ] No unexpected black or white frames (blackdetect / signalstats).
- [ ] No magenta (missing texture) frames.
- [ ] Per-scene clips encoded for done scenes.
- [ ] Incidents logged in `render/render-log.md` and `render.json → errors`.
- [ ] `studio.py validate` clean.

## Handoff

- After **lighting**, the next stage is scene_build (blender-technical-artist reads `plans/lighting.json` in its lighting and render_settings passes). Mark done: `uv run scripts/pipeline/studio.py stage <slug> lighting done --note "<summary>"`
- After **preview**, the next stage is preview_review (quality-control-director). Mark done: `uv run scripts/pipeline/studio.py stage <slug> preview done --note "<summary>"`
- After **render**, the next stage is assembly (video-editor needs `render/clips/sNN.mov` or the frame dirs, and `render/render.json` with every scene `done`). Mark done: `uv run scripts/pipeline/studio.py stage <slug> render done --note "<summary>"`
- Tell the production manager: presets per scene and any Cycles scenes (cost), the render-time estimate vs actual, scenes that needed recovery, and anything QC should inspect (e.g. "s03 frames 280–300 had fireflies, fixed with clamp; check the feather edge").

## Standalone use

- "How should I light this?" Pick a recipe from `references/lighting-recipes.md` and adapt the energies and placement to the scene's scale.
- "My render is black / pink / flickering / crashed." Follow `references/render-troubleshooting.md` (detect → cause → fix).
- "Render this .blend safely." Use the resumable command pattern and recovery procedure in `references/render-presets.md`.
- "How long will this take?" Use the probe-frame method in `references/render-presets.md`.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Studio CLI validate / stage / status | exists (Phase 1) | `scripts/pipeline/studio.py` |
| Headless EEVEE and Cycles Metal rendering, resume-skip with `use_overwrite=False` + placeholders, `-o //…/####`, `-f a,b,c` | verified manually on Blender 5.2.2 (test scene) | `references/render-presets.md` |
| Render keys in `config/render_presets.json` (`use_persistent_data`, Cycles-only `texture_limit_render`, `compute_device_type` as a runtime preference) | verified headless on 5.2.2 (2026-12-12) | `references/render-presets.md` |
| Preview override (`--python-expr` before `-a` → 50 %, 16 spp) | verified headless on 5.2.2 (540 × 960 frames, `.blend` unchanged) | Workflow B |
| Lighting preset builder | planned (Phase 5) | `scripts/blender/lighting/presets.py` |
| Resumable per-scene render runner: `uv run scripts/rendering/render_scene.py --project <slug> (--scene sNN|--all) --kind preview|final [--preset NAME] [--frames a-b]` | exists, tested (`tests/test_rendering.py`, including a real SIGKILL-and-resume run: only missing frames re-rendered, finished frames untouched) | `scripts/rendering/render_scene.py` |
| Frame checker: missing, zero-byte, truncated (PNG signature + IEND), black, wrong resolution; prints ranges to re-render, `--json` | exists, tested | `scripts/rendering/check_frames.py` |
| Preview video (frames + programme audio → low-res mp4) | exists, tested: `scripts/editing/assemble.py --preview` (video-editor) | `output/previews/<slug>/`, copy at `render/preview/<slug>_preview.mp4` |
| Preset timings | measured 2026-12-12 on this M5 with `scripts/rendering/benchmark.py` on a synthetic scene (workbench 0.03 s/frame, eevee_preview 0.13, eevee_final 0.88, cycles_final 6.4–8.6); re-measure on a real built scene | `config/render_presets.json → measured` |
| Recipe energies | starting values, **not yet tuned** by test renders | `references/lighting-recipes.md` |

## References

- `references/lighting-recipes.md`: all nine presets with rigs, energies, colours, softness, mood; animated lighting patterns; mood → preset table.
- `references/render-presets.md`: config → Blender property mapping (verified), EEVEE vs Cycles, resumable rendering, probe-time method, memory budget, 4K policy, colour management.
- `references/render-troubleshooting.md`: black/white/pink frames, fireflies, flicker, Metal errors, OOM, crash recovery, wrong size, stutter.
- `templates/render-log.md`: per-production render log.
- Stage skeletons: `templates/stages/lighting.json`, `templates/stages/render.json`. Examples: `templates/examples/demo-hammer-feather/plans/lighting.json`, `render/preview.json`, `render/render.json`.
- Schemas: `schemas/lighting.schema.json`, `schemas/render.schema.json`. Config: `config/render_presets.json`.
