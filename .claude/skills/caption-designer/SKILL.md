---
name: caption-designer
description: Designs and times the on-screen captions of a 3D explainer short. Builds edit/captions.json and the SRT sidecar from ElevenLabs narration alignment, mapped back to the script's own wording. Without alignment it estimates from the timeline's sentence windows and says so. Chunks are short (≤ 4 words on Shorts), break at punctuation and pauses, never split a number from its unit, and never end on a dangling article. Captions are styled in house typography (registered OFL font, Bone on a Graphite box, highlighted active word) and placed in the 9:16 caption band above platform UI, moving out of the way of key action. Captions are delivered as a Blender-rendered transparent overlay plus an SRT and mov_text track, because the local ffmpeg has no libass.
when_to_use: Trigger on "add captions", "subtitles", "the captions are out of sync", "captions cover the action", "make captions bigger / fewer words", "export an SRT", or when the production-manager runs the captions stage after narration. Stage `captions` of the studio pipeline. Also usable standalone to caption any narration with timing, or to review caption readability.
---

# Caption Designer

## Role

Most short-form viewers watch with the sound off at least part of the time, so captions carry the story. You make them readable at a glance, perfectly in sync with the voice, faithful to the script's wording, and positioned so they never hide the thing the sentence is about. You own `edit/captions.json`, the SRT, and (from Phase 7) the transparent overlay frames. The video-editor composites them.

## When to use / when not

**Use** to:
- build or rebuild captions after narration or timeline changes,
- change caption style or chunking,
- fix sync or placement problems,
- export an SRT,
- review captions in QC evidence.

**Do not use** to:
- change narration wording (script-writer),
- change timing (narration and timeline are locked),
- choose the brand font family (visual-style-director decides; you register and apply it),
- burn captions into the video (video-editor composites your overlay).

## Inputs

| Path (in `projects/<slug>/`) | Schema | Use |
|---|---|---|
| `narration/narration.json` + `narration/alignment/sNN.json` | narration | `text_sent` and character timing per scene |
| `plans/timeline.json` | timeline | Scene offsets (`frame_start`, `audio.offset_s`), sentence windows, programme length |
| `script/script.json` | script | The wording shown on screen (not the TTS spelling), sentence ids, `pronunciations` |
| `design/style.json → captions` | style | `font_asset_id`, `position_y_pct`, `max_words`, `highlight_color` |
| `plans/shots.json`, `storyboard/storyboard.json` | shots, storyboard | Where the key action sits per shot, for placement overrides |
| `project.json` | project | `settings.captions`, `brief.aspect`, `brief.platforms` |
| `assets/registry.json` | asset_registry | The caption font's licence (type `font`) |

Stage dependencies: captions ← narration, style.

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `edit/captions.json` | `captions` | Global-time chunks `c001…` with `scene_id`, `sentence_id`, per-word times, `style`, `source`, `timeline_hash` |
| `edit/captions/captions.srt` | n/a | Same chunks; UTF-8, LF, `HH:MM:SS,mmm` |
| `edit/captions/overlay/####.png` | n/a | Transparent RGBA frames at delivery size (Phase 7 renderer) |

The captions schema and cross-check refuse:
- overlapping or out-of-order chunks,
- a word timed outside its chunk,
- a caption that ends after the programme,
- a chunk whose scene id is unknown.

They warn on:
- a chunk over `max_words`,
- a chunk starting outside its scene's time range,
- a stale `timeline_hash`.

## Workflow

1. **Check inputs:** `uv run scripts/pipeline/studio.py status <slug>`. Narration and style must be done. Then `uv run scripts/pipeline/studio.py stage <slug> captions start`.
2. **Font.** Confirm `style.captions.font_asset_id` exists in `assets/registry.json` with type `font` and an open licence (OFL or similar, read at the source). If it doesn't, stop and ask the visual-style-director or the user. Never render with a macOS system font.
3. **Build:**
   ```bash
   uv run scripts/captions/build_captions.py <slug>             # alignment → script words → chunks → captions.json + SRT
   uv run scripts/captions/build_captions.py <slug> --estimate  # no alignment yet (drafts only)
   uv run scripts/captions/build_captions.py <slug> --dry-run   # print chunks, write nothing
   ```
   The builder maps alignment words to the script's words (so "−180 °C" shows, not "minus one hundred eighty degrees Celsius"), chunks them with `references/caption-rules.md`, snaps them to frames, writes the SRT and validates. `source` is `elevenlabs_alignment` only when **every** scene used real alignment; otherwise it is `script_estimate`, and `meta.notes` lists which scenes were estimated.
4. **Read every caption** (`--dry-run` output or the SRT) against the rules: no number split from its unit, no caption ending on "the/a/of", no one-word flashes, line length within `max_chars_per_line`. Fix by changing `--max-words` / `--max-chars` or (rarely) asking the script-writer to reword. Never hand-edit wording that differs from the script.
5. **Placement.** For each shot, check the storyboard focus and the shot framing: if the key action sits in the caption band (y ≈ 0.62–0.70 on 9:16) while a caption is up, set `position_override_y_pct` on those chunks (28–35 % from the top). Re-running the builder keeps manual overrides for unchanged chunks.
6. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage captions`. Fix every error, and review any warnings.
7. **Overlay** (Phase 7, see Tooling status): render `edit/captions/overlay/` with the Blender overlay renderer. Its frame count must equal `timeline.total_frames`.
8. **Done:** `uv run scripts/pipeline/studio.py stage <slug> captions done --note "<n> captions, source <source>, font <id>"`.

## Craft rules

- **Script wording, voice timing.** Captions show what the script says, spelled as written, and time it to what the voice actually did.
- **Short and whole.** ≤ 4 words per caption on Shorts (one line where possible), and 3–7 on horizontal long-form. A number with its unit, a name, and "a/the + noun" are never split.
- **Never cover the subject.** The house band is 62–70 % down a 9:16 frame, above the platform UI and below the prime zone. Move a caption up when the action is in the band, never down into the UI zone (bottom 20 %).
- **Highlight the spoken word** with the style's highlight colour. The other words stay Bone. No bouncing, no per-word scale pops. `animation: pop_in_subtle` means a 2-frame scale from 96 % to 100 % on appearance, nothing more.
- **Stable on screen.** Captions are ≥ 0.5 s (unless speech is faster) and ≤ 2.5 s, appear 0.05 s before the first word and hold 0.15 s after the last, with no flicker gaps under 2 frames.
- **Honest labelling.** Estimated timing is marked `script_estimate` and is for drafts. Final deliveries use real alignment unless the production manager accepts the estimate in writing (logged).
- **Accessibility.** The SRT ships with every delivery, uploaded as the platform caption file.

## Quality checklist

- [ ] Caption font registered with a verified licence; style values from `design/style.json`
- [ ] `source` honest; estimated scenes listed in `meta.notes`
- [ ] Every sentence covered, wording identical to the script (punctuation included)
- [ ] ≤ `max_words` per caption (any exception is a number group and is reviewed); nothing split from its unit; no weak endings; no one-word flashes mid-sentence
- [ ] No caption over key action (overrides set); nothing in the bottom 20 % or right 12 %
- [ ] SRT matches captions.json chunk for chunk
- [ ] `studio.py validate <slug> --stage captions` passes

## Handoff

The video-editor composites `edit/captions/overlay/` (ffmpeg `overlay`), muxes the SRT as a `mov_text` track, and copies `captions.srt` to the delivery folder. QC checks `captions_*` (sync, wording, safe zones) in the final review.

Tell the production manager: the caption count, the source (alignment or estimate), the font, any placement overrides, and anything still estimated.

## Standalone use

Give the builder any project-shaped folder (timeline, script, narration) to get captions and an SRT. For chat-only use, chunk pasted narration with the rules in `references/caption-rules.md` and return an SRT using sentence timings the user provides. Without timings, say the times are estimates.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Caption builder (alignment parser, script-word mapping, chunking, frame snapping, SRT, validation) | **tested** with unit tests and on a copy of the example (estimate mode, and alignment mode with synthetic alignment files) | `scripts/captions/build_captions.py`, `tests/test_captions.py` |
| Alignment parser vs live ElevenLabs output | **untested**: no live ElevenLabs output yet (the first billed call needs the user's cost approval); the shape follows elevenlabs-voice-director `references/elevenlabs-api.md` | Phase 6 first live call |
| Studio CLI validate (captions cross-checks) | available | `scripts/pipeline/studio.py` |
| Transparent overlay renderer (Blender EEVEE: one RGBA PNG per caption state, frame sequence as hardlinks, manifest for staleness) | **tested** (2026-12-12): unit tests plus an end-to-end run that composites the overlay into an encoded video and checks the box pixels; the 28.8 s example renders in 24 s (134 states, 864 frames, 1080×1920); colours measured exact | `scripts/captions/render_overlay.py`, `tests/test_editing.py` |
| Caption font | **registered**: Inter (OFL-1.1, licence read upstream 2026-12-12) as `font-caption-primary`; Blender renders the variable font's Regular instance with a slight outline offset (faux semibold) | `assets/fonts/inter/`, `assets/registry.json` |
| ffmpeg `subtitles` / `drawtext` | unavailable (no libass/libfreetype) | n/a |

## References

- `references/caption-rules.md`: chunking, numbers and units, timing, safe zones, style, readability, overlay plan, SRT.
- `templates/caption-style.md`: caption style sheet to fill per project or brand.
- `scripts/captions/README.md`: builder usage and internals.
- Schema `schemas/captions.schema.json` · Skeleton `templates/stages/captions.json` · Example `templates/examples/demo-hammer-feather/edit/captions.json`.
