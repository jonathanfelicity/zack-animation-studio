# Style Decisions

How to turn `config/house-style.md` into one project's `design/style.json`. House-style section numbers are given as "house §N".

## 1. Palette roles

| Field | What goes in | Default |
|---|---|---|
| `palette.primary` | 2–4 colours that fill most of the frame: environment and neutrals | Graphite `#1E2126`, Bone `#F2EDE4`, Deep Teal `#0F6E78` |
| `palette.accent` | The one saturated colour that draws the eye | Ember Orange `#FF6A2B` (Theo's jacket, highlights) |
| `palette.danger` | The colour that rises with the stakes | Coral `#E8735A` for organic topics, Signal Yellow `#FFC83D` for hazards |
| `palette.notes` | How the colours shift through the video | e.g. "Earth warm → Moon neutral grey" |

Rules (house §2):
- Warm key and cool fill, always.
- At most one saturated accent dominates a frame. If the environment is itself saturated (lava, a gas giant's bands), mute it or keep the accent off-screen in those shots.
- Space and night use Graphite, never `#000000`.
- Topic colours (Jupiter's ochre bands, blood red inside a body) go in `primary`, with the reason in `notes`. They are environment colours, not new brand colours.
- Captions and the Measure Line keep their house colours in every project.

## 2. Intensity arc

One `intensity_arc` entry per storyboard scene. Level 0–10 combines contrast, colour saturation, haze, camera energy and shake.

| Story purpose | Typical level |
|---|---|
| hook | 4–6 (must grab, but leave room) |
| setup | 3–5 |
| escalation | 5–8, rising |
| reveal / climax | 7–9 (the peak; only one scene at the top) |
| resolution / loop | 2–4 |

How the level shows on screen:
- **0–3:** soft key, low contrast, clean air, slow camera.
- **4–6:** standard house contrast, light atmosphere.
- **7–8:** hard key, deep shadows, haze or particles, faster moves.
- **9–10:** extreme contrast, strong haze or heat shimmer, near-silence in the sound.

Reserve 10 for genuinely extreme topics. Never sustain more than 8 for over a third of a short.

## 3. Signature devices

House §6 devices, listed in `signature_devices` only if the storyboard uses them:

| Device id | Use for | Not for |
|---|---|---|
| `cutaway_plane` | Showing inside an object or body | Decoration; gore (it hides gore by slicing cleanly) |
| `scale_ladder` | Size comparisons across 3–5 scales | A single size fact (use `measure_line`) |
| `ghost_trail` | Speed, trajectory, comparing two motions | Static objects |
| `time_ticker` | Countdown and timeline stories (stays on screen throughout) | One-off time mentions |
| `measure_line` | Distances, heights, temperatures with a value | Values the narration doesn't mention |

Shorts: at most one device per scene and usually 1–2 per video, so they stay special. The VFX plan (`plans/vfx.json`) builds them. This sheet only declares which ones belong to this video's look.

## 4. Caption safe zones for 9:16 (1080 × 1920)

```
 0% ┌──────────────────────┐
    │ top UI / status (8%) │
    │                      │
    │  subject: upper-     │  ← key action between 15% and 55%
    │  middle third        │
    │                      │
62% │ ── caption band ──── │  ← captions centred at 62–72% (position_y_pct)
72% │                      │
80% │ platform UI: title,  │  ← keep the bottom 20% clear
    │ buttons, progress    │     (and about 12% on the right edge)
100%└──────────────────────┘
```

- `position_y_pct`: 62–72 (the house default is about 66; the demo uses 72). The schema allows 40–85 so caption-designer can move a chunk away from key action, but the sheet sets the default.
- `max_words`: 2–5 on vertical (house §8); 4 is a good default for a brisk read.
- `highlight_color`: house default Ember Orange `#FF6A2B` for the active word. Another colour (e.g. Signal Yellow) is a **minor deviation**; say why in `rationale`.
- Composition rule to copy into every vertical sheet: "Keep key action out of the caption band and the bottom 20%."
- Horizontal (16:9): captions at about 82–88%, max 7 words, subject on the thirds.

## 5. Deviation scale

| `deviation` | Examples | `approval_required` |
|---|---|---|
| `none` | House palette, house lighting, house devices, house captions | false |
| `minor` | Topic colours in `primary`; a darker grade for a night topic within house rules; a different caption highlight colour | false (state it in `rationale`) |
| `major` | Breaking a house rule: pure-black space, a new colour grade, a device not in house §6, new character proportions, a different caption box style, a new type family | **true** (schema-enforced) |
| `new_style` | A whole new look (a series with its own identity) | **true** |

Rate honestly; when unsure, choose the higher level. A user who approves a major deviation may ask to fold it into the house style. That means a new house-style version (edit `config/house-style.md`, bump `brand.house_style_version` in `config/studio.json`), never silent drift.

## 6. Originality checklist

Before writing `originality_check`, confirm:

- [ ] The protagonist is a studio character (Theo or another from `assets/characters/`), not a look-alike of any channel's character.
- [ ] The palette and caption style are the house ones (or a declared deviation), not copied from a reference video.
- [ ] Devices are the studio's own (house §6). We don't reproduce another channel's recurring visual gimmick, intro, transition or title card.
- [ ] No other channel is named as a target in any prompt, sheet or brief.
- [ ] Reference analyses (`research/analyses/`) were used for *principles* (pacing, clarity), and their `visual_style_notes` were treated as things to avoid, not imitate.
- [ ] No logos, brands, insignia or text on clothing; no real-person likenesses.

Write the result in one or two sentences naming what makes the look ours: e.g. "House Diorama Realism palette, Theo in Ember Orange, Ghost Trail and Measure Line devices; no reference to any other channel's look."

## 7. Render preset choice

| Preset | When |
|---|---|
| `eevee_final` | Default for every scene |
| `cycles_final` | Only scenes that need glass, caustics, volumetric accuracy or accurate GI; name the scenes in `rationale` |
| `eevee_preview` / `workbench_layout` | Never in the style sheet (preview and layout only) |

Render cost matters on the M5 (24 GB). Cycles for a whole short needs a reason the user would accept.
