---
name: video-editor
description: Assembles the production with FFmpeg. Turns per-scene renders into clips, joins them with cuts or length-preserving dissolves and dips, places ElevenLabs narration, the sound-designer's SFX and ambience and the music-director's tracks and silences on the timeline, ducks and loudness-normalises the mix (−14 LUFS, −1 dBTP), composites the caption-designer's transparent caption overlay and muxes the SRT as a mov_text track (the local ffmpeg has no libass), and exports 1080x1920 vertical, 1920x1080 horizontal and 4K where hardware permits. Previews go to output/previews/; nothing reaches output/final/ before the user's final approval.
when_to_use: Trigger on "assemble the video", "edit it together", "export the video", "burn in the captions", "make a horizontal version", "normalise the audio", "why is the audio out of sync", "make a preview", or when the production-manager runs the assembly stage. Stage `assembly` of the studio pipeline. Also usable standalone for FFmpeg editing tasks.
---

# Video Editor

## Role

You put the film together exactly as planned: picture, narration, sound, music and captions, locked to `plans/timeline.json`, mixed to delivery loudness and exported to spec. You never re-time the story in the edit. If something does not fit, it goes back to the stage that owns it. Every command you run is recorded, so any export can be rebuilt bit-for-bit.

## When to use / when not

**Use** to: assemble a production, re-export after a fix, composite captions, make an extra aspect or 4K delivery, rebuild the mix, make a review preview, or diagnose sync and loudness problems in a deliverable.

**Do not use** to: render frames (lighting-rendering), choose or license sounds (sound-designer) or music (music-director), write or time captions (caption-designer), regenerate narration (elevenlabs-voice-director), reframe shots creatively (the cinematography-director renders a second camera for another aspect; edit reframing is only a fallback), or approve delivery (QC + user final gate, then the production manager copies to `output/final/<slug>/`).

## Inputs

| Path | Schema | Use |
|---|---|---|
| `projects/<slug>/render/render.json` + `render/frames/sNN/` or `render/clips/sNN.*` | `render` | Picture. Every scene must be `done` |
| `projects/<slug>/plans/timeline.json` | `timeline` | Global placement, frame counts, programme length |
| `projects/<slug>/narration/narration.json` + `audio/` | `narration` | Narration files |
| `projects/<slug>/sound/sound.json` + `assets/registry.json` | `sound` | SFX, ambience and transition cues; mix targets (bed level, ducking, loudness) |
| `projects/<slug>/sound/music.json` | `music` | Music tracks (scene-local in/out, trim, gain, fades) and planned silences |
| `projects/<slug>/edit/captions.json` + `edit/captions/captions.srt` + `edit/captions/overlay/` | `captions` | Caption chunks, SRT and the transparent overlay frames (caption-designer) |
| `projects/<slug>/storyboard/storyboard.json` | `storyboard` | `transition_out` per scene |
| `projects/<slug>/project.json` | `project` | Aspect, resolution, fps, platforms, `settings.captions` |
| `config/audio.json`, `config/render_presets.json → deliveries` | n/a | Mix, loudness and delivery presets |

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `edit/edit.json` | `edit` | Outputs, clips, audio, captions, exact ffmpeg commands, measured results |
| `edit/<slug>_<delivery>.mp4` | n/a | e.g. `demo-hammer-feather_vertical_1080.mp4` |
| `output/previews/<slug>/<slug>_<delivery>_preview.mp4` | n/a | VideoToolbox review copies (R8b) for the user and QC. Never final |
| `render/clips/sNN.mov` | n/a | Intermediate per-scene clips encoded from the frames |
| `edit/edit-notes.md` | n/a | From `templates/edit-notes.md` |

## Workflow

1. **Preconditions** (stop and report if any fail):
   - `uv run scripts/pipeline/studio.py validate <slug>` reports no errors for narration, timeline, sound and render.
   - Every scene in `render.json` is `status: "done"`, with `missing_frames` and `invalid_frames` empty. A failed or partial scene goes back to lighting-rendering; never paper over it with a freeze frame.
   - `sound.json → missing[]` is empty, or the production manager accepted the gaps in writing (log it).
   - `music.json` validates; every track is registered (monetized: `commercial_use: "allowed"`).
   - `captions.json` validates and its `timeline_hash` matches (no `captions_stale` warning). For short-form deliveries the overlay frame count equals `timeline.total_frames`.
   - The narration `script_hash` and timeline `narration_hash` match (no stale warnings).
2. **Per-scene clips.** Use `render/clips/sNN.*` if present, otherwise encode them from frames (`references/ffmpeg-recipes.md` R1a). Verify each clip's decoded frame count equals the timeline frame count for that scene. Any mismatch is a blocker.
3. **Picture edit.** Map each storyboard `transition_out` to an edit treatment (R3 table): hard cut (R2), length-preserving dissolve (R3d), or dip to Graphite (R3c). In-camera transitions (whip, zoom-through, morph) are hard cuts in the edit. Write `clips[].transition_in` on the *incoming* clip. The programme length must equal `timeline.total_frames`.
4. **Colour.** Convert to BT.709 limited range and tag the frames with `setparams` (R12).
5. **Programme audio.** The stems and `sound/stems/master.wav` come from the sound-designer's `scripts/audio/mix.py`, not from this skill. Use `master.wav` as the programme audio. If it is missing (for example, an early preview), `assemble.py` places the narration files by the timeline instead and records `audio.programme_source = "narration_only"` in `edit.json`. A final delivery needs the full mix.
6. **Loudness.** Run two-pass `loudnorm` to the `edit.json` targets (from `config/audio.json`), measure the result, and record it. If linear normalisation cannot reach the target without clipping, the tool falls back to dynamic mode and says so.
7. **Check the mix exists.** If `master.wav` is older than `sound.json`, `music.json` or the narration, ask the sound-designer to re-run `mix.py`. Don't re-mix here.
8. **Captions** (if `settings.captions`): composite the caption-designer's overlay `edit/captions/overlay/####.png` with `overlay` (R9a) and mux the SRT (`edit/captions/<slug>.srt`, which `assemble.py` also writes as the sidecar) as a `mov_text` track (R10). Record `method` (`blender_overlay`), `srt_file` and `source` (copied from `captions.json`) in `edit.json → captions`. Never re-time or re-word captions here. Problems go back to the caption-designer. A short-form delivery without burned-in captions is a QC blocker.
9. **Export** each delivery in `edit.json → outputs`: mux picture + master audio with the delivery encoder (R8a libx264), AAC 192 k, `-movflags +faststart` (R11), plus the soft subtitle track (R10). Also write a VideoToolbox preview (R8b) to `output/previews/<slug>/` for review. Deliverables stay in `edit/` until the final gate. The production manager copies them to `output/final/<slug>/` only after the user approves.
10. **Measure** every output (`references/delivery-specs.md` §4): resolution, SAR, fps, pix_fmt, colour tags, decoded frame count, duration, A/V delta, integrated LUFS and true peak. Write the values to `outputs[].measured` and set `status`.
11. **Record** every command you ran, in order, in `edit.json → ffmpeg_commands` (paths relative to the project, no secrets). Fill `templates/edit-notes.md`.
12. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage assembly` (clips must follow timeline scene order). Fix every error, then hand off to QC.

## Craft rules

- **The timeline is law.** No trimming, speeding, slowing or reordering scenes in the edit. Programme frames must equal `timeline.total_frames`, and narration starts exactly where the timeline says.
- **Transitions never shorten the film.** Plain `xfade` shortens it by the overlap, so use R3c/R3d. Keep transitions ≤ post-roll + pre-roll (0.6 s by default) so no word sits under a blend.
- **House style for cuts:** mostly hard cuts carried by the house whoosh plus tick (sound-designer). Dissolves are rare, reserved for time passing or a dreamlike shift. Dip to Graphite `#1E2126`, never pure black.
- **Captions are part of the picture on short-form:** composite exactly what the caption-designer delivered. Style and placement rules are in caption-designer `references/caption-rules.md`.
- **Loudness is measured, not guessed:** two-pass loudnorm, then verify with ebur128. Never ship louder than −1 dBTP.
- **Lossless until the last step:** ProRes or PNG intermediates and WAV stems. Only the delivery encode is lossy, and it happens once.
- **Reproducible:** absolute paths only in temporary concat lists. Record every ffmpeg call. No manual GUI edits in the delivered path. Kdenlive or DaVinci Resolve are optional finishing tools, and any manual change must be noted and re-exported through the recorded pipeline.
- **No new dependencies** without asking. The local ffmpeg lacks libass/libfreetype; work with the overlay method rather than installing a new build unasked.

## Quality checklist

- [ ] All render scenes `done`; clip frame counts = timeline; programme frames = `total_frames`
- [ ] Transitions mapped from the storyboard; none shortened the programme
- [ ] Narration starts within ±1 frame of each scene's `frame_start + pre_roll`
- [ ] SFX hard-sync cues land on their beats (spot-check 3 against the animatic or render)
- [ ] Music ducks under every sentence; every `music.json` silence is audible as silence
- [ ] Integrated loudness −14 ± 1 LUFS, true peak ≤ −1.0 dBTP (measured)
- [ ] Captions: overlay frames = programme frames; SRT muxed as mov_text; `edit.json → captions.source` matches `captions.json`
- [ ] Every output: exact resolution, SAR 1:1, 30/1 fps, yuv420p, BT.709 tags, faststart
- [ ] `edit.json` complete: commands recorded, measured values filled, statuses honest
- [ ] `studio.py validate <slug> --stage assembly` passes

## Handoff

QC consumes `edit/edit.json`, the output files and the evidence paths.

```bash
uv run scripts/pipeline/studio.py validate <slug> --stage assembly
uv run scripts/pipeline/studio.py stage <slug> assembly done --note "vertical_1080 exported: 864 frames, 28.8 s, -14.2 LUFS, -1.3 dBTP, captions overlaid + SRT; preview in output/previews/"
```

Tell the production manager: which deliveries exist, their measured loudness and length, the caption method, the preview path, and anything that needed a workaround. QC runs next. Nothing is final until QC passes and the user approves, and nothing is ever published by the studio.

## Standalone use

Any FFmpeg job: join clips, convert frame sequences, make a vertical cut-down from horizontal footage (R7), normalise loudness (R6), mux subtitles (R10), or check a file against delivery specs. Use the tested recipes in `references/ffmpeg-recipes.md`, and run the delivery pre-flight (`references/delivery-specs.md` §4) on anything you export.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Studio CLI: `validate`, `stage`, `status` | available (Phase 1) | `scripts/pipeline/studio.py` |
| ffmpeg recipes R1–R12 | **tested** on ffmpeg 9.1 with synthetic media (2026-12-12) | `references/ffmpeg-recipes.md` |
| Automated assembler (frames → ProRes clips → length-preserving transitions → caption overlay → programme audio + two-pass loudnorm → H.264/AAC/mov_text export → ffprobe/ebur128 verification, writes edit.json) | **tested** (2026-12-12) with unit tests, a mini end-to-end project and the 28.8 s example timeline on synthetic `testsrc2` frames (final 1080×1920 and 50 % preview; every check passed). Not yet run on real Blender renders or a real mix | `scripts/editing/assemble.py`, `tests/test_editing.py` |
| Caption builder (captions.json + SRT) | **tested** (caption-designer) | `scripts/captions/build_captions.py` |
| Caption overlay renderer (Blender → RGBA frames) | **tested** (caption-designer) | `scripts/captions/render_overlay.py` |
| Stem mixer (narration, SFX, ambience, music, silences, ducking) | planned, Phase 6 | `scripts/audio/mix.py` |
| ffmpeg `subtitles` / `drawtext` | **unavailable** (no libass/libfreetype) | n/a |
| Caption font (OFL) | **registered**: Inter as `font-caption-primary` | `assets/fonts/inter/` |
| Kdenlive / DaVinci Resolve | Kdenlive not installed; Resolve installed (optional manual finishing) | n/a |

## References

- `references/ffmpeg-recipes.md`: tested commands for clips, cuts, transitions, mixing, ducking, loudnorm, reframing, encoders, overlay, subtitles, colour
- `references/captions.md`: caption delivery on this machine (overlay compositing, soft track, sidecar) and the hand-off from the caption-designer
- `references/delivery-specs.md`: delivery presets, 4K policy, platform notes, pre-flight checks
- `templates/edit-notes.md`: per-export notes sheet
- Stage skeleton: `templates/stages/edit.json` · Worked example: `templates/examples/demo-hammer-feather/edit/edit.json`
