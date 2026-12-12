# Media file contracts (Phases 4–8)

This document fixes the files that pass between stages, so each tool can be built and tested on its own. Paths are relative to the project folder `projects/<slug>/`. The JSON documents are defined by their schemas in `schemas/`, and this page covers the media files and conventions around them.

## Time and frames

- `plans/timeline.json` is the clock. `fps` is 30. Scenes are contiguous: scene *k* covers global frames `frame_start_k … frame_end_k`, and `duration_s = pre_roll_s + audio.duration_s + post_roll_s`.
- Plans (shots, animation, vfx, lighting, sound cues) use **scene-local seconds**. Scene-local frame `f` (from 1) is at `t = (f - 1) / fps`, and the frame for time `t` is `round(t * fps) + 1`.
- Global frame of local frame `f` in scene *k*: `g = frame_start_k + f - 1`.

## Files by producer

| Stage (tool folder) | File | Contract |
|---|---|---|
| narration (`scripts/audio`) | `narration/audio/<sNN>.mp3` or `.wav` | One file per scene. The path is recorded in `narration.json → segments[].file` and `timeline.json → scenes[].audio.file`. |
| | `narration/alignment/<sNN>.json` | Character-level alignment (character, start and end seconds, relative to the audio file). |
| | `narration/narration.json` | `provider` is `"elevenlabs"` (deliverable) or `"macos_say"` (a local draft for previews and tests, **never deliverable**). |
| | `plans/timeline.json` | Built from measured durations only, never estimates. |
| | `logs/costs.jsonl` | One JSON object per billed call: `{"ts", "service", "operation", "scene", "units", "unit", "estimated_credits", "status", "request_id"}`. Free calls are not logged here. |
| scene_build (`scripts/blender`) | `scenes/<sNN>.blend` | One .blend per scene. Frame range `1 … N` with `N = frame_end - frame_start + 1`, fps 30, resolution = delivery size at 100% (render presets set the percentage), active camera set. |
| | `scenes/build_report.json` | Per scene: objects built, passes run, warnings, errors. |
| preview / render (`scripts/rendering`) | `render/preview/frames/<sNN>/NNNN.png`, `render/frames/<sNN>/NNNN.png` | 4-digit scene-local frame numbers from `0001`, PNG RGB 8-bit, resolution = delivery size × preset percentage. `render/preview.json` and `render/render.json` record `frames_rendered`, `status`, attempts and errors. |
| sound + music (`scripts/audio`) | `sound/elevenlabs/*.wav` | ElevenLabs sound effects and music (the default: the user wants ElevenLabs for all audio). 48 kHz stereo WAV, one-shots peak −1 dBFS, loops and beds −23 LUFS. Licence: `license_check` in sound.json / music.json. |
| | `sound/generated/*.wav` | Studio-generated procedural SFX and music (no third-party licence). Disabled while `config/audio.json → procedural.enabled` is false. |
| | `sound/stems/{narration,sfx,ambience,music}.wav`, `sound/stems/master.wav` | 48 kHz stereo PCM WAV, full programme length (`timeline.total_duration_s`), t = 0 at global frame 1. `master.wav` is the complete programme mix (narration plus ducked beds and SFX), measured against `config/audio.json`. |
| captions (`scripts/captions`) | `edit/captions.json` | From `build_captions.py`. |
| | `edit/captions/overlay/…` | Transparent RGBA caption overlay at delivery resolution, timed in global frames. |
| | `edit/captions/captions.srt`, `edit/captions/<slug>.srt` | `build_captions.py` writes `captions.srt`. `assemble.py` writes the delivery-named sidecar `<slug>.srt` and muxes it as `mov_text`. `edit.json → captions.srt_file` names the delivery copy that QC checks. |
| assembly (`scripts/editing`) | `render/clips/<sNN>.mov` | Intermediate per-scene clip. |
| | `render/preview/<slug>_preview.mp4`, `output/previews/<slug>/<slug>_<delivery>_preview.mp4` | `assemble.py --preview`: the project copy is what `studio.py qc --preview` measures, and the output copy is for the user to watch. Both are low resolution and never deliverable. |
| | `edit/<slug>_<delivery>.mp4` | H.264 High, yuv420p, 30 fps CFR, AAC 48 kHz stereo 192 kbps, `+faststart`, `mov_text` caption track. Every ffmpeg command is recorded in `edit/edit.json`. |
| qc (`scripts/qc`) | `qc/qc_report.json`, `qc/qc_report.md`, `qc/evidence/*` | Frame grabs and contact sheets for the visual QC reviewer. |
| deliver (`studio.py deliver`) | `output/final/<slug>/` | Only after the final gate is approved and QC has no blocker. Nothing is uploaded anywhere. |

## Rules that cross stages

- A missing frame is a hard error that names the scene and frame range. Tools never pad or duplicate frames to hide it.
- Draft narration (`provider` other than `elevenlabs`) can be used for previews and tooling tests. QC blocks it in a final delivery.
- Studio-generated media (procedural SFX, music, Blender recipes) needs no third-party licence. Every third-party file (fonts included) is registered in `assets/registry.json` before use.
- Tools accept `--project <slug|path>` (resolved by `studio_core.paths.resolve_project`) and write JSON through `studio_core.jsonio.write_json_atomic`. Documents must validate against their schema.
