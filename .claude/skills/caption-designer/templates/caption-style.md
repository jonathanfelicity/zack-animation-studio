# Caption style sheet: <project or brand>

Fill this in when a project or brand needs caption settings different from the house defaults. Then copy the values into `design/style.json → captions` (the visual-style-director owns that file) and rebuild with `scripts/captions/build_captions.py`.

## Font

| Field | Value |
|---|---|
| Family / weight | <e.g. a rounded sans, Bold> |
| File | `assets/fonts/<file>` |
| Registry id (`font_asset_id`) | <asset id, type `font`> |
| Licence (name, URL, read on) | <e.g. OFL-1.1, link, date> |

## Layout (vertical 1080 × 1920)

| Field | House default | This project | Why |
|---|---|---|---|
| `font_size_px` | 72–84 | | |
| `position_y_pct` (box centre, % from top) | 66 (band 62–70) | | |
| `max_words` | 4 | | |
| `max_chars_per_line` | 22 | | |
| `max_lines` | 1 (2 only for a long number group) | | |
| Box padding / corner radius | 0.5 × / 0.35 × text height | | |

## Colour

| Field | House default | This project |
|---|---|---|
| `text_color` | Bone `#F2EDE4` | |
| `highlight_color` (active word) | Ember Orange `#FF6A2B` | |
| `box_color` / `box_opacity` | Graphite `#1E2126` / 0.55–0.70 | |

## Behaviour

| Field | House default | This project |
|---|---|---|
| `word_highlight` | true | |
| `animation` | `pop_in_subtle` | |
| Placement overrides allowed | yes (28–35 % when action is in the band) | |

## Readability check (on a phone-sized preview)

- [ ] Readable at arm's length on the brightest and darkest shots
- [ ] No caption under the right rail or in the bottom 20 %
- [ ] Highlight colour distinct from the scene's dominant colours
- [ ] Numbers and units stay together on one line
