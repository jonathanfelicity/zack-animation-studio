# scripts/captions

Caption tooling owned by the **caption-designer** skill (`.claude/skills/caption-designer/`).

## build_captions.py: working, tested

Builds `edit/captions.json` (schema `captions`) and `edit/captions/captions.srt` for a project.

```bash
uv run scripts/captions/build_captions.py <slug-or-path>              # use narration/alignment/sNN.json where present
uv run scripts/captions/build_captions.py <slug-or-path> --estimate   # ignore alignment; spread words over sentence windows
uv run scripts/captions/build_captions.py <slug-or-path> --dry-run    # print chunks only
uv run scripts/captions/build_captions.py <slug-or-path> --max-words 3 --max-chars 18
```

Exit code 0 means the document validates and has no caption cross-check errors. Exit code 1 means an error was printed.

**Pipeline:**
1. **Timing per scene.** ElevenLabs alignment (`alignment`, or `normalized_alignment` when its characters do not reproduce `text_sent`) is turned into words, mapped onto the script's words with `difflib` (pronunciation substitutions share the spoken span), and offset to global time with the timeline: `(frame_start − 1)/fps + audio.offset_s + t`. Scenes without a usable alignment (missing file, or < 60 % of words matched) are estimated from `plans/timeline.json` sentence windows.
2. **Chunking per sentence** (`caption-designer/references/caption-rules.md` §2): number groups kept whole, breaks at punctuation and pauses, `max_words` / `max_chars_per_line` from `design/style.json → captions` (overridable), no weak endings, no orphans.
3. **Timing per caption:** 0.05 s lead-in, 0.15 s hold, ≥ 0.5 s when possible, snapped to frames, no overlaps, no gaps under 2 frames, clamped to the programme length. Word times are clamped inside their caption.
4. **Output:** `captions.json` with `source` (`elevenlabs_alignment` only if every scene was aligned), `timeline_hash`, style, chunks and per-word times. Notes about estimated scenes go into `meta.notes`. Manual `position_override_y_pct` values are carried over for unchanged chunks, and `meta.revision` increments.
5. **Checks:** schema validation, then the project cross-checks restricted to captions (`studio_core.crosscheck.check_captions`).

**Status:**
- Unit and end-to-end tests are in `tests/test_captions.py`: estimate mode on a copy of the example, alignment mode with synthetic alignment files, the parser, the substitution mapping, chunking rules and SRT format.
- The alignment parser has **not been run against live ElevenLabs output** (no API key yet). Re-check it on the first real narration in Phase 6.

## render_overlay.py: working, tested (Phase 7)

Renders the transparent caption overlay with headless Blender (EEVEE) from `edit/captions.json`.

```bash
uv run scripts/captions/render_overlay.py --project <slug>                       # primary delivery → edit/captions/overlay/
uv run scripts/captions/render_overlay.py --project <slug> --delivery horizontal_1080   # → edit/captions/overlay_horizontal_1080/
uv run scripts/captions/render_overlay.py --project <slug> --dry-run             # state and frame counts only
uv run scripts/captions/render_overlay.py --project <slug> --force               # re-render every state image
```

**How it works:**
1. **Font.** `style.font_asset_id` must be a `font` in `assets/registry.json`, with a file whose sha256 matches. For a monetized project its `commercial_use` must be `allowed`. The house font is Inter (OFL-1.1) under the id `font-caption-primary` (`assets/fonts/inter/`).
2. **States.** Every programme frame maps to a state: the chunk on screen, the active word, and the pop-in scale. With `pop_in_subtle`, a caption's first two frames are at 96 % and 98 %. The active word is the last word that started at the frame's midpoint. It holds through gaps between words, and clears before the first word (the lead-in) and after the last word (the hold).
3. **Render.** One RGBA PNG per distinct state goes into `edit/captions/overlay_states/<hash>.png`. The renderer uses an orthographic camera, emission materials and the *Standard* view transform, so colours come out exactly as the hex values (measured: Bone 242,237,228; Ember 255,106,43; box Graphite 30,33,38 at alpha 179/255 = 0.70). State images whose inputs are unchanged are reused, and `--force` re-renders them.
4. **Layout.**
   - `font_size_px` is the em size (CSS convention). Cap height is 0.72 em (Inter 0.727), so 72 px gives 52 px caps.
   - Lines are balanced and wrapped at `max_chars_per_line`, up to `max_lines`. A caption that still does not fit gets a warning.
   - Box padding is 0.85 × cap (sides) and 0.65 × cap (top and bottom), with a 0.45 × cap corner radius. The text gets a slight outline offset (0.012 em per side), which makes Inter Regular read close to semibold.
   - The box is centred at x = 50 % and kept inside x 8–86 % (8–92 % on 16:9). If the text is too wide, it is scaled down for that caption and a warning is given.
   - The vertical centre is `position_override_y_pct` or `position_y_pct`. It sits at 84 % when a vertical project gets a 16:9 delivery. A vertical caption outside the 62–70 % band without an override gets a warning.
5. **Frame sequence.** `edit/captions/overlay/0001.png … NNNN.png` (global frames, `total_frames` long) are hardlinks to the state images, or copies if the filesystem refuses links. Frames without a caption link to one transparent PNG written with the stdlib. ffmpeg reads the folder as a normal image sequence, so timing is exact to the frame.
6. **Manifest.** `edit/captions/overlay_manifest.json` records the captions, timeline and font sha256, the delivery, the resolution, frame and state counts, the render time and any warnings. `scripts/editing/assemble.py` refuses an overlay whose manifest no longer matches.

**Measured:** the 28.8 s example (22 captions, 864 frames at 1080×1920) has 134 states, rendered in 24 s on the M5.

**Tests:** `tests/test_editing.py` covers frame ranges, active-word timing, pop-in, token mapping, balanced wrapping, the PNG writer and reader, and an end-to-end run. That run renders an overlay in Blender, assembles it, and checks the composited box pixels in the encoded video.

**Limits:**
- Inter is a variable font, and Blender renders its default (Regular) instance. The weight is a faux semibold made with an outline offset.
- Two lines at most, matching the schema.
- An override position is honoured as given. Checking that it does not cover the action is still a visual QC step.
