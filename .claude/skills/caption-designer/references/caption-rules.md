# Caption rules

These rules are implemented in `scripts/captions/build_captions.py`. If a rule changes here, change the builder and `tests/test_captions.py` too.

## 1. Word timing

**From alignment (final deliveries).** `narration/alignment/sNN.json` holds per-character times relative to the start of the scene's audio file (ElevenLabs with-timestamps shape; see elevenlabs-voice-director `references/elevenlabs-api.md`). Global time of a character:

```
t_global = (timeline.scenes[i].frame_start − 1) / fps + timeline.scenes[i].audio.offset_s + t_char
```

Words are runs of non-space characters (trailing punctuation stays attached): start = first character's start, end = last character's end. Use `alignment` when its characters reproduce `text_sent`, otherwise `normalized_alignment`.

**Back to script wording.** The spoken text may differ from the script because of pronunciations (`script.json → pronunciations`) and number normalisation. The builder aligns the two word lists (normalised, punctuation-insensitive) with a sequence matcher:
- equal runs take the spoken times one to one;
- a replaced span (e.g. "−180 °C" ↔ "minus one hundred eighty degrees Celsius") shares the spoken span's time across the script words;
- script words with no spoken counterpart sit between their neighbours.

If fewer than 60 % of a scene's script words match, its alignment is not trusted and that scene is estimated.

**Estimate (drafts only).** Each sentence's words share its timeline sentence window, weighted by word length (longer words get more time). `source: "script_estimate"`.

## 2. Chunking

| Rule | Vertical 9:16 (Shorts, Reels, TikTok) | Horizontal 16:9 |
|---|---|---|
| Words per caption | **≤ 4** (`max_words`), aim for 2–4 | 3–7 |
| Characters per line | ≤ 22 (`max_chars_per_line`) | ≤ 34 |
| Lines | 1; a 2nd line only for one long number group | 1 |
| Break **after** | `. ? !` always; `, ; : —` once the caption has ≥ 2 words | same |
| Pause between words > 0.35 s | forces a break | same |
| Never across a sentence | each sentence is chunked on its own | same |

**Never split:**
- a **number from its unit or scale**: "180 degrees", "140,000 kilometres", "9.8 metres per second", "600 km/h", "two hundred kilometres", "minus 110 degrees Celsius", "about 3 billion";
- a name ("Apollo 15") or a closed compound ("light-year"). Hyphenated tokens are one word.

**Never end a caption on a weak word** (a, an, the, and, or, but, of, at, in, on, to, with, for, from, by, as, than, that, is, was…) when the next caption can take it. "Drop a hammer and | a feather" becomes "Drop a hammer | and a feather".

**No orphans:**
- a lone last word moves back with its neighbour when the limits allow ("on everything the | same way." becomes "on everything | the same way.");
- a single weak word that would flash alone before a number group ("At | minus 180 degrees Celsius") joins it, even if that caption reaches 5 words. The cross-check reports that as a warning to review; prefer asking for a rewording.

## 3. Timing

| Parameter | Value |
|---|---|
| Lead-in (caption before its first word) | 0.05 s |
| Hold after the last word | 0.15 s, never past the next caption's start |
| Minimum on screen | 0.5 s when the next caption allows it |
| Maximum on screen | 2.5 s (longer only if the speech itself is slower) |
| Frame snapping | start rounded down, end rounded up to whole frames (30 fps) |
| Gaps | none shorter than 2 frames (closed by extending the earlier caption) |
| Overlap | never; ends stop at the next start |
| End of programme | no caption after `timeline.total_frames / fps` |

Display word times are clamped inside their caption window so the highlight never jumps ahead of the caption.

## 4. Safe zones and placement (9:16)

From cinematography-director `references/vertical-composition.md` (practical guidance, re-check against current app screenshots before a campaign):

- **Caption band:** box centre at **62–70 %** of frame height from the top (`position_y_pct`; schema allows 40–85). The house default is 66.
- **Keep out:** the bottom 20 % (channel name, description, audio and progress UI), the right 12 % (like, comment and share rail), and the top 10 %.
- **Horizontal extent:** the box stays within x 0.08–0.86 of the frame width; wrap or shorten rather than run under the right rail.
- **Override** when the shot's key action is in the band while the caption is up: set `position_override_y_pct` to 28–35 for those chunks. The storyboard's `visual_focus` and the shot framing in `plans/shots.json` tell you where the action is.
- **16:9:** lower third, box centre at about 84 % (no app UI on desktop YouTube).

## 5. Style and readability

- **Font:** an open-licence (OFL) rounded or grotesque sans registered in `assets/registry.json` (type `font`), chosen with the visual-style-director. macOS system fonts are not used in rendered video.
- **Colours:** text Bone `#F2EDE4`; the active word in `style.highlight_color` (house Ember Orange `#FF6A2B`, unless the project style sets another house colour); box Graphite `#1E2126` at 55–70 % opacity, corner radius ≈ 0.35 × text height, padding ≈ 0.5 × text height.
- **Size:** `font_size_px` is the em size (CSS convention). Inter's cap height is about 0.72 em, so the house value of 72 px at 1920 high gives about 52 px caps (≈ 2.7 % of frame height), which keeps 18 characters per line inside the x 8–86 % box limit. Go up to 84 px only with `max_chars_per_line` ≤ 15. On horizontal deliveries, keep the same px values (the renderer scales a caption down, with a warning, if it does not fit).
- **Contrast:** the box guarantees contrast. Never drop the box over busy backgrounds; check the brightest frames in the preview.
- **Case and punctuation:** sentence case exactly as scripted, punctuation kept (it carries meaning in silent viewing). No emojis, no ALL CAPS emphasis; the highlight already shows emphasis.
- **Motion:** none beyond `pop_in_subtle` (a 2-frame scale from 96 % to 100 %). Captions must not compete with the 3D action.

## 6. Overlay render (`scripts/captions/render_overlay.py`, exists, tested)

These Blender identifiers were checked on 5.2.2 headless (2026-12-12):
- `bpy.data.curves.new(name, type="FONT")`
- `bpy.data.fonts.load(path)`, which loads the registered Inter woff2
- `scene.render.film_transparent`
- `image_settings.color_mode = "RGBA"`
- the *Standard* view transform, which reproduces the hex colours exactly

How it works:
1. **Inputs.** Read `edit/captions.json`, `plans/timeline.json` (fps, `total_frames`) and the font through `style.font_asset_id` in `assets/registry.json`. The font's sha256 must match, and for monetized projects it must have `commercial_use: allowed`.
2. **States, not keyframes.** Each programme frame maps to one state: the chunk on screen, the active word and the pop-in scale. One RGBA PNG is rendered per distinct state into `edit/captions/overlay_states/` (the 28.8 s example has 134 states, rendered in 24 s). Unchanged states are reused on the next run.
3. **Frame sequence.** `edit/captions/overlay/0001.png … NNNN.png` (global frames) are hardlinks to the state images, or copies if links fail. Empty frames point to one transparent PNG. ffmpeg reads the folder as an ordinary image sequence, so timing is exact to the frame.
4. **Manifest.** `edit/captions/overlay_manifest.json` records the input hashes, resolution, frame and state counts and any warnings. The assembler refuses an overlay whose manifest is stale.
5. **Check.** QC spot-checks the first caption, a highlight change and the last caption in its frame evidence.

The video-editor composites the overlay with ffmpeg `overlay` (`scripts/editing/assemble.py`).

## 7. SRT

```
1
00:00:00,200 --> 00:00:01,033
Drop a hammer

2
00:00:01,033 --> 00:00:01,833
and a feather
```

- Indexes from 1, `HH:MM:SS,mmm` with a comma, a blank line between cues, UTF-8 without BOM, LF endings.
- Same chunks and times as `captions.json`, without highlight markup.
- File `edit/captions/captions.srt`. It is muxed as `mov_text` (R10) and copied to `output/final/<slug>/<slug>.srt` at delivery.
