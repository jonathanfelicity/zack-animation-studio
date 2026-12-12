# scripts/editing: FFmpeg assembly

Owned by the **video-editor** skill (`.claude/skills/video-editor/`). The interface with the other stages is `docs/architecture/media-contracts.md`.

| Path | Status | Purpose |
|---|---|---|
| `assemble.py` | **working, tested** (Phase 7) | Frames → clips → picture edit → caption overlay → programme audio → delivery or preview, recorded in `edit/edit.json` |
| `contact_sheet.py` | fork L (Phase 8) | Frame grids for preview review and QC |

## assemble.py

```bash
uv run scripts/captions/render_overlay.py --project <slug>          # caption overlay first (if captions are on)
uv run scripts/editing/assemble.py --project <slug>                 # final: edit/<slug>_<delivery>.mp4
uv run scripts/editing/assemble.py --project <slug> --preview       # review copy from render/preview.json frames
uv run scripts/editing/assemble.py --project <slug> --dry-run       # check preconditions, print the ffmpeg commands
```

Options: `--delivery vertical_1080` (default: the first `edit.json` output, otherwise the project aspect at 1080), `--encoder libx264|videotoolbox` (default libx264), `--preview-dir DIR` (default `output/previews/<slug>/`), `--keep-work` (keep `edit/work/`). Exit code 0 only when every output check passes.

Run `uv run scripts/pipeline/studio.py validate <slug>` before assembling. The assembler checks its own inputs (below) but not the rest of the cross-document rules.

**What it does:**
1. **Preconditions** (all problems are listed together, then it stops):
   - every timeline scene is `done` in `render/render.json` (`render/preview.json` with `--preview`);
   - frames are complete: `NNNN.png` from `0001` (scene-local, the contract; global numbering from `frame_start` is tolerated). A missing, zero-byte or out-of-range frame is a hard error naming the scene and range. Nothing is padded;
   - final frames match the delivery resolution, and every scene has the same size;
   - when captions are burned in, `edit/captions/overlay_manifest.json` matches the current `captions.json`, timeline and delivery, and the overlay has `total_frames` frames;
   - there is programme audio: `sound/stems/master.wav`, otherwise every narration file in the timeline.
2. **Clips:** each scene's frames are encoded to `render/clips/<sNN>.mov` (`render/clips/preview/` for previews): ProRes 422 HQ, BT.709 limited range, tagged. The decoded frame count is checked against the timeline.
3. **Picture:** transitions come from `storyboard.json → transition_out`, mapped by the video-editor's R3 table (in-camera whips, morphs and zooms become cuts), or from `edit.json → clips[].transition_in` when there is no storyboard. Dissolves and other xfades are length-preserving: one `tpad` with cloned handle frames per clip, and the xfade offset is computed from the original cut times. Dips go to Graphite `#1E2126` with fades and no overlap. A transition longer than post-roll + pre-roll gives a warning. The programme always has exactly `timeline.total_frames` frames.
4. **Captions:** the RGBA overlay is composited in RGB (`overlay=format=gbrp`), then converted once to BT.709 limited range yuv420p and tagged with `setparams`. Previews scale the overlay down to the preview size.
5. **Audio:** the master mix (or the narration placed with `adelay` at `(frame_start−1)/fps + audio.offset_s`), resampled to 48 kHz stereo and padded or trimmed to the programme length, then two-pass `loudnorm` (linear) to the `edit.json` targets (default `config/audio.json`). If AAC encoding pushes the true peak over the limit, it re-normalises once with a lower true-peak target. A fall-back to dynamic loudnorm is reported as a warning.
6. **Export:** libx264 `-preset slow -crf 18 -profile:v high -level 4.2 -g 60 -bf 2` (previews: `veryfast` CRF 23), 30 fps CFR, AAC 192k (previews 128k) at 48 kHz stereo, a `mov_text` track from `edit/captions/<slug>.srt` (written from `captions.json` as the sidecar), and `+faststart`.
7. **Verification:** ffprobe (codec, High profile, resolution, SAR, fps 30/1, pix_fmt, colour tags, frame count, video/container duration ±1 frame, A/V difference ≤ 1 frame, AAC 48 kHz stereo, subtitle track), the top-level atom order (moov before mdat), and ebur128 integrated loudness (target ± 1 LU) and true peak (≤ target).
8. **Record:** `edit/edit.json` gets the outputs' `status` and `measured` values, the clips with their `transition_in`, `audio.programme_source` (`master_mix` or `narration_only`), the captions method and source, and every ffmpeg command in order with project-relative paths (`previews[].ffmpeg_commands` for previews).

**Measured on this M5** (2026-12-12, the 28.8 s example timeline with synthetic `testsrc2` frames at 1080×1920, while other render jobs ran):
- final libx264: 24–28 s end to end; with `--encoder videotoolbox`: 20.5 s, at about the same size. libx264 stays the default for deliveries;
- the 540×960 preview: 8.5 s (libx264) and 8.7 s (VideoToolbox). Clip encoding and PNG decoding dominate, so VideoToolbox brings nothing there.

**Tests:** `tests/test_editing.py` covers transition planning, length-preserving dissolve and dip on real ffmpeg, frame scanning, ebur128 parsing, atom order, and an end-to-end mini project. The end-to-end test runs a real Blender overlay, the final and preview assembly, checks the caption box pixels in the output, a missing-frame error and a stale-overlay error.

**Not done yet / limits:**
- No real Blender render has been assembled yet. Real renders and real mixes are tested at integration.
- The narration-only fallback is not a mix: no SFX, music or ducking. `edit.json` says so in `audio.programme_source` and `meta.notes`.
- Only one delivery per run, and one overlay per delivery (`render_overlay.py --delivery`).
- Reframing (R7) and 4K are not automated: give a 4K delivery 4K frames.
