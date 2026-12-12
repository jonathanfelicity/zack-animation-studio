# Captions: delivery on this machine

The caption-designer owns the words, timing, chunking, style and overlay frames (`edit/captions.json`, `edit/captions/captions.srt`, `edit/captions/overlay/####.png`). The video-editor composites and muxes what it delivers, and never re-times or re-words a caption. Chunking, style and safe-zone rules are in caption-designer `references/caption-rules.md`.

## 1. The constraint on this machine

The local ffmpeg 9.1 was built **without libass and libfreetype**, so the `subtitles` and `drawtext` filters do not exist (checked 2026-12-12: `ffmpeg -filters` lists neither). Captions cannot be burned in by ffmpeg alone, so we render them another way.

## 2. Options, ranked

| Rank | Method (`edit.json → captions.method`) | How | Pros | Cons |
|---|---|---|---|---|
| **1** | `blender_overlay` (**house default**) | The caption-designer renders the captions in headless Blender as a transparent RGBA PNG sequence at delivery resolution; ffmpeg composites it with `overlay` (ffmpeg-recipes R9, tested) | Full house typography, frame-exact, no new software | One extra Blender render pass, which is cheap (text only) |
| 2 | `soft_subtitle_track` + sidecar | `mov_text` stream in the MP4 (R10, tested) plus the `.srt` uploaded to the platform by the user | Zero rendering, accessible, editable on the platform | Not visible by default on Shorts/Reels/TikTok, and no house styling |
| 3 | `sidecar_only` | Deliver the `.srt` only | Simplest | Same as 2 |
| 4 | `ffmpeg_subtitles_filter` | Burn in an ASS/SRT with `subtitles=` | One ffmpeg command | **Needs a different ffmpeg build with libass.** Installing one is a system-level change: **ask the user first**, and record the build in `config/studio.json` |

Short-form deliveries (`brief.platforms` includes Shorts/Reels/TikTok) get **burned-in captions via method 1, plus the SRT muxed as `mov_text` and delivered as a sidecar**. Long-form YouTube gets the SRT, with burned-in captions optional (`project.json → settings.captions`).

## 3. Hand-off checks (before compositing)

| Check | Pass | On failure |
|---|---|---|
| `captions.json` validates, no `captions_stale` warning | `timeline_hash` = sha256 of the current `plans/timeline.json` | Ask the caption-designer to rebuild (`scripts/captions/build_captions.py`) |
| Overlay frame count | = `timeline.total_frames`, numbered from `0001` | Caption-designer re-renders the overlay |
| Overlay resolution | = the delivery's resolution (an overlay is never scaled) | Re-render per delivery (vertical and horizontal need separate overlays) |
| `captions.source` | `elevenlabs_alignment` for delivery; `script_estimate` only for previews | Note it in `edit.json → captions.source` and tell QC |
| SRT | `edit/captions/captions.srt`, UTF-8, LF, same chunks as `captions.json` | Rebuild with the builder |

## 4. What goes where

- Composite: ffmpeg-recipes **R9a** (PNG sequence) or **R9b** (ProRes 4444 intermediate), after colour tagging R12.
- Soft track: **R10** muxes `edit/captions/captions.srt` as `mov_text`, `language=eng`.
- Record in `edit.json → captions`: `method`, `srt_file: "edit/captions/captions.srt"`, `source` (copied from `captions.json`).
- At delivery the production manager copies the SRT to `output/final/<slug>/<slug>.srt`.

## 5. QC evidence

Spot-check 3 frames (the first caption, a highlight change, the last caption) in the composited picture and add them to the QC evidence. Captions over a key visual, outside the safe band or out of sync are caption-designer fixes, not editor fixes.
