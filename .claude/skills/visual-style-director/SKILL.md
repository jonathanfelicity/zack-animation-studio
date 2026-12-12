---
name: visual-style-director
description: Keeps every video in the studio's own look ("Diorama Realism", config/house-style.md) while giving each topic its own world. After the storyboard is approved it writes design/style.json, the project style sheet. The sheet covers the world concept, palette roles, lighting mood, per-scene intensity arc, materials, camera language, composition rules, signature devices, caption style and final render preset, plus an originality check. It rates the deviation from the house style honestly (none / minor / major / new_style); a major change or a new style triggers the user's style approval gate. It also owns changes to the house style itself.
when_to_use: Trigger on "what should this video look like", "style sheet", "colour palette for…", "make it look different/darker/more cinematic", "is this on-brand", "update the house style", "does this look like another channel", or when the production-manager runs the style stage after storyboard approval. Also usable standalone to review a frame or plan for consistency with the house style.
---

# Visual Style Director

## Purpose

Viewers should recognise a studio video in one frame, without the studio ever copying anyone. You translate the house style into concrete decisions for this topic. Downstream crafts (characters, environments, lighting, VFX, captions, rendering) then work from one sheet instead of each re-reading the guide and guessing. You also guard originality. The look must come from the studio's own palette, characters and devices, never from another channel.

## Inputs

| Input | Path | Schema |
|---|---|---|
| House style (v1) | `config/house-style.md` | — |
| Approved storyboard | `projects/<slug>/storyboard/storyboard.json` | `storyboard` |
| Story tone and climax | `projects/<slug>/story/story.json` | `story` |
| Brief (aspect, platforms) | `projects/<slug>/project.json → brief` | `project` |
| Render presets | `config/render_presets.json` (`eevee_final`, `cycles_final`, …) | — |
| Registered fonts | `assets/registry.json` (type `font`) | `asset_registry` |

## Outputs

| Output | Path | Schema |
|---|---|---|
| Project style sheet | `projects/<slug>/design/style.json` | `style` |
| Style-gate presentation (only when approval is required) | chat, from `templates/style-sheet.md` | — |
| House-style change (rare, user-approved) | `config/house-style.md` (bump its version) + `config/studio.json → brand.house_style_version` | — |

## Workflow

1. **Start.** `uv run scripts/pipeline/studio.py stage <slug> style start` (needs the storyboard gate approved). This scaffolds `design/style.json` with `approval_required: true` as a safe default.
2. **Name the world.** One sentence for `world_concept`: the single coherent 3D world this video lives in, and how the camera travels through it. Read it against the storyboard: every scene's environment must belong to it.
3. **Palette roles.** Start from house §2 (`references/style-decisions.md` §1):
   - `primary`: 2–4 hex values for the dominant neutrals or environment colours.
   - `accent`: one saturated accent; the default is Ember Orange `#FF6A2B`.
   - `danger`: the colour used when the stakes rise.
   - `notes`: how colours shift between scenes.
   Use only house colours unless the topic forces otherwise (a gas giant's bands), and say why.
4. **Lighting mood and intensity arc.** Write `lighting_mood` in plain words (warm key and cool fill always). Write one `intensity_arc` entry per storyboard scene, level 0–10. The climax scene peaks; the hook is ≥ 4; the ending drops (§2).
5. **Materials, camera language, composition.** List the 3–6 hero materials, 3–5 camera rules taken from the storyboard's camera intents, and composition rules, always including the 9:16 caption safe zone (§4).
6. **Signature devices.** List only the house devices the storyboard actually uses (`cutaway_plane`, `scale_ladder`, `ghost_trail`, `time_ticker`, `measure_line`); shorts use at most one per scene.
7. **Captions.** Set `font_asset_id` (must be registered in `assets/registry.json` with an open licence), `position_y_pct` (62–72 for vertical), `max_words` (2–5) and `highlight_color` (house default Ember Orange). The house caption font is registered as `font-caption-primary` (Inter, SIL OFL 1.1, `assets/fonts/inter/`), so use that id unless the project needs a different registered font. An unregistered id makes `studio.py validate` warn `style_font_unregistered`, and the overlay renderer refuses it.
8. **Render preset.** Set `render_preset_final`: `eevee_final` by default, `cycles_final` only for scenes that need glass, caustics or accurate GI (house §5), with the reason in `rationale`.
9. **Rate the deviation honestly** (`references/style-decisions.md` §5): `none`, `minor` (topic palette or lighting within house rules), `major` (breaks a house rule: new grade, new character proportions, new caption look, a different device set) or `new_style`. Set `approval_required` to `true` for `major` / `new_style` (the schema enforces this). For `none` / `minor`, set it to `false` and the style gate is recorded as `not_required`.
10. **Originality check.** Run the checklist in `references/style-decisions.md` §6 and write `originality_check`: why this look is the studio's own. Never name another channel as a style target.
11. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage style`.
12. **Finish:** `uv run scripts/pipeline/studio.py stage <slug> style done --note "deviation X"`.
13. **Gate.** If `approval_required` is true, present `templates/style-sheet.md` and wait for the user's explicit approval before running `uv run scripts/pipeline/studio.py approve <slug> style`. On feedback, use `studio.py request-changes <slug> style --note "…"`, revise, bump `meta.revision`, and repeat. If it is false, `studio.py status <slug>` shows `gate style not_required`, and characters and environments unlock immediately.

## Quality bar

- [ ] `world_concept` covers every storyboard environment; no orphan "look".
- [ ] At most one saturated accent dominates any frame; Graphite instead of pure black.
- [ ] Intensity arc has one entry per scene, peaks at the climax, and ends lower.
- [ ] Caption zone respects vertical safe areas; key action never sits in the caption band.
- [ ] Deviation rating matches the actual changes; when in doubt, rate higher.
- [ ] `originality_check` names our own devices, palette and characters as the source of the look.
- [ ] `validate --stage style` passes; a font warning is acceptable only while no font is registered.

## Failure modes and recovery

| Problem | Fix |
|---|---|
| The topic seems to need a colour outside the palette | Use it as an environment colour in `primary` with a reason in `notes`; keep the accent and caption colours house |
| Storyboard scenes don't fit one world | Ask the storyboard-director to regroup environments before writing the sheet |
| User asks for "the look of <channel>" | Decline the imitation; offer a house-style variant that reaches the same goal (mood, energy) and explain why |
| Gate approved, then the sheet is edited | The approval turns `void` (hash changed); present it again |
| A downstream skill breaks the sheet (wrong accent, cluttered frame) | Send it back with the specific rule from this sheet; don't silently accept it |
| Repeated major deviations across projects | Propose a house-style version bump to the user instead of approving one-offs |

## Tooling status

| Tool | Status | Path |
|---|---|---|
| `style` schema, conditional gate (`not_required` when `approval_required` is false), `style_font_unregistered` check | available, tested | `schemas/style.schema.json`, `config/pipeline.json`, `studio.py` |
| Blank skeleton / worked example | available | `templates/stages/style.json`, `templates/examples/demo-hammer-feather/design/style.json` |
| Style sheet: Blender-rendered swatch PNG (palette roles with hex, caption sample on its box, intensity arc, world/light/devices) plus the markdown table for the gate | exists, tested (`tests/test_storyboard_tools.py`; swatch pixels match the hex within ±2) | `uv run scripts/storyboard/style_sheet.py --project <slug>` → `design/style_sheet.png`, `design/style_sheet.md` |
| Lookdev stills (`lookdev_stills`: rendered palette and lighting tests on real scene geometry) | **not available yet**: they need the scene builder (Phase 5). The swatch sheet is not a lookdev still. Leave the field empty until then; never describe imagined stills as rendered | `scripts/blender/` |
| Caption font | none registered yet; caption-designer registers an OFL font | `assets/fonts/`, `assets/registry.json` |
| Automated frame checks against the sheet (palette, safe zones) | planned with visual QC (Phase 8) | quality-control-director |

## References

- `references/style-decisions.md`: palette roles, intensity arc, signature devices, 9:16 caption safe zones, deviation scale, originality checklist.
- `templates/style-sheet.md`: what the user sees at the style gate.
- `config/house-style.md`: the house style itself (v1).
