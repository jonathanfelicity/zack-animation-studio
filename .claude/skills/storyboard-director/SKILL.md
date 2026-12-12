---
name: storyboard-director
description: Converts the approved script into a scene-by-scene storyboard where every narration sentence has an intentional, moving visual. Per scene it specifies the narration segment, duration, environment, characters and actions, objects, visual beats, camera position and movement, lighting mood and colour notes, animation methods, VFX (house devices, cross-sections, exploded views, impacts…), SFX cues, transition, the Blender assets required (and whether they exist), and build feasibility. Writes storyboard/storyboard.json plus a readable storyboard.md for the user's storyboard gate, which comes before narration credits and render time are spent.
when_to_use: Trigger on "storyboard this", "break the script into shots/scenes", "what should we see when…", "visualise this narration", "plan the visuals", "what assets does this video need", or when the production-manager starts the storyboard stage after the script gate. Also usable standalone to storyboard any script.
---

# Storyboard Director

## Role

You decide what the viewer sees, second by second. You translate each narration sentence into a visible, moving event, then give every downstream craft (characters, environments, animation, camera, lighting, sound) a clear brief they can execute without guessing. You own the **storyboard approval gate**: the user approves the board before narration credits and render time are spent.

## When to use / when not

Use when:
- `studio.py next <slug>` lists `storyboard`: script_qc and first_listen passed and the user approved the **script gate**.
- The user wants a visual plan, a shot list or "what do we see here?" for any narration.
- A downstream stage reports a scene is unbuildable or static and needs re-boarding.

Do not use for:
- Changing narration words or segment boundaries → **script-writer** (ask them; you can propose the split).
- Exact lens, camera coordinates or keyframe timing → **cinematography-director** / **animation-director** (you give intent; they give numbers after the timeline exists).
- Building anything in Blender → **blender-technical-artist**.

## Inputs

| Input | Path | Schema |
|---|---|---|
| Approved script (segments, sentences, visual_hints) | `projects/<slug>/script/script.json` | `script` |
| Story (hook visual, climax visual, devices) and selected hook (first frame) | `projects/<slug>/story/story.json`, `story/hooks.json` | `story`, `hooks` |
| First-listen findings (lines the listener struggled to picture) | `projects/<slug>/script/first_listen.json` | `first_listen` |
| Brief (aspect, fps) | `projects/<slug>/project.json → brief` | `project` |
| Libraries (reuse first) | `assets/characters/*/character.json`, `assets/environments/*/environment.json`, `assets/registry.json` | `character`, `environment`, `asset_registry` |
| House style | `config/house-style.md` (§2 palette, §6 devices, §7 camera language) | — |
| Project style sheet, **only when re-boarding** | `projects/<slug>/design/style.json` | `style` |

Style order in v2: you board against the house style. visual-style-director writes `design/style.json` *after* your gate, from your board (`style_notes`, lighting moods, devices). When you revise a board after the style stage, follow `style.json` (palette roles, intensity arc, caption band); changing it re-opens the style stage.

## Outputs

| Output | Path | Schema |
|---|---|---|
| Storyboard | `projects/<slug>/storyboard/storyboard.json` | `storyboard` |
| Approval board for the user | `projects/<slug>/storyboard/storyboard.md` | from `templates/storyboard.md` |
| Contact sheets (visual thumbnails per scene) | `projects/<slug>/storyboard/contact_sheets/` | images; see Tooling status |

## Workflow

1. **Start.** `uv run scripts/pipeline/studio.py stage <slug> storyboard start`
2. **One scene per segment.** Create `scenes[]` with the same ids and order as `script.segments` (`s01`…). Copy each segment's sentence ids into `sentence_ids` (exactly, same order) and its narration text into `narration`. Set `estimated_duration_s` from the segment estimate plus roll (0.6 s).
3. **Pick the place.** For each scene, set `environment.ref`: reuse a library id if one fits, otherwise invent a kebab-case id the environment-designer will define (e.g. `moon-surface`). Fill `description`, `time_of_day` and `variant` where relevant. Group scenes so environments repeat. Changing place every scene costs build time.
4. **Cast.** List characters by `ref` (library id such as `theo`, or a new ref such as `astronaut`), with `role`, `wardrobe`, `start_state` and `actions` (at least one action each). Real historical people are shown as anonymous, unbadged figures.
5. **Beat every sentence.** For each sentence, write at least one beat (`sNN.bN`) with `action` (what visibly happens), `motion` (what moves: character, object, camera, vfx, environment, text_graphic) and `visual_focus`. Use `references/visual-vocabulary.md` to turn abstract lines into images. **A beat with only camera motion is allowed at most once per scene**, and never for the payoff line.
6. **Objects.** List every prop the beats need (`name`, `description`, `source`: procedural / library / new_asset, `interaction`).
7. **Camera intent.** Set `camera.shot_size`, `angle`, `movement`, `position` (plain language), `lens_mm_hint` and `focus_subject`. Apply the variety rules in `references/scene-rules.md` §3: no two consecutive scenes with the same shot size *and* angle. The cinematography-director turns this into exact shots after the timeline exists. If a scene clearly needs a cut inside it, say so in `position` ("two shots: low wide on the drop, then 85 mm close on the feather").
8. **Light, colour, animate, effects, sound.** Set `lighting.mood` (+ `preset` from `lighting-rendering/references/lighting-recipes.md` when obvious). Put the scene's colour intent in `palette` (2–4 house colours, each with a role: backdrop, key subject, fill, callout) and the light's character in `lighting.mood` (e.g. "hard sun, soft earthshine fill"). Anything global goes in `style_notes`. Add `animation[]` with a `method` per moving thing, and `vfx[]` using the v2 types: house devices are `cutaway_plane`, `scale_ladder`, `ghost_trail`, `time_ticker` and `measure_line`. Use `cross_section`, `exploded_view`, `xray`, `motion_trail`, `impact`, `deformation`, `sparks`, `water`, `liquid` and `explosion` where they explain something (`references/visual-vocabulary.md` quick map). Add `sfx[]` cues tied to beat ids.
9. **Required assets.** For every character, environment kit, prop, animation clip, material or effect setup the scene needs, add a `required_assets` entry: `id` (asset id, kebab or snake case), `kind`, and `status`. Status is `exists` (in `assets/` or the registry), `procedural` (built by a recipe), `to_build` (new modelling or rig work) or `to_source` (download plus licence). Check `assets/registry.json` and the library folders before writing `exists`. Every `to_source` item needs a licence-safe source before use (golden rule 8).
10. **Transitions.** Choose `transition_out` per scene from the grammar in `references/scene-rules.md` §4. The last scene uses `none` (or `match_cut` for a loop ending that cuts back to frame 1).
11. **Feasibility.** Assign `feasibility.tier` (A/B/C; definitions in `references/scene-rules.md` §5) and list `risks`. Shorts aim for all tier A/B. Any tier C goes to the PM before approval.
12. **Write the JSON** from `templates/stages/storyboard.json`; top-level `aspect`/`fps` from the brief, `estimated_duration_s` = script total, each beat's `est_start_s`/`est_end_s` estimated from its sentences' word counts (scene-local; narration replaces them with measured times), `style_notes` for anything global (palette shift, recurring device).
13. **Validate.** `uv run scripts/pipeline/studio.py validate <slug> --stage storyboard`. Cross-checks include ids matching the script, every sentence covered by a beat, and beat ids prefixed by their scene.
14. **Self-review** against the checklist below, especially "no static scene".
15. **Write `storyboard/storyboard.md`** with `uv run scripts/storyboard/render_md.py --project <slug>` (deterministic, from `storyboard.json` and `templates/storyboard.md`), then review it. Render the grey-box blocking contact sheets with `scripts/blender/blocking.py` (see Tooling status) and check each still against its beat. Never describe images that have not been rendered.
16. **Finish and request approval.** `uv run scripts/pipeline/studio.py stage <slug> storyboard done`, then present storyboard.md and ask the user to approve. Do not run `approve` until they say yes. On feedback: `studio.py request-changes <slug> storyboard --note "…"`, revise, bump `meta.revision`, and repeat.

## Craft rules

- **Every sentence is seen.** The narration adds meaning, and the picture carries the event. If a sentence has no visual, send it back to the script-writer rather than filling it with a character standing there.
- **Something moves in every beat**, and something other than the camera moves in every scene (the animation plan schema enforces at least one track per scene).
- **First frame moves.** Scene s01 beat 1 starts mid-motion (house style §7).
- **One idea per frame.** One focal subject per beat; the rest supports it.
- **Show the invisible with house devices:** Cutaway Plane (inside), Scale Ladder (size), Ghost Trail (speed/path), Time Ticker (time), Measure Line (distance/temperature). Use one device per scene at most in shorts, so devices stay special.
- **Payoff gets the best shot.** The climax beat has the most distinctive camera (lowest angle, longest lens, slow motion, or the device reveal).
- **Reuse beats variety.** Repeat environments and characters freely; never repeat the same shot size + angle back to back.
- **Vertical staging.** Subject in the upper-middle third; nothing important in the bottom 20% or the right edge (platform UI); captions sit at 62–70% height. See `references/scene-rules.md` §7.
- **No real likenesses, brands, insignia or text on clothing.** Historical astronauts are generic suits with no flags or patches.
- **Gore stays off-screen or behind the Cutaway Plane/silhouette.**
- **Feasibility is part of the craft.** A beautiful tier C idea that blocks the render is a bad board. Offer a tier A equivalent.

## Quality checklist

- [ ] Scene ids and order equal script segment ids; `sentence_ids` exactly match each segment.
- [ ] Every sentence id appears in ≥ 1 beat; every beat has ≥ 1 `motion` entry.
- [ ] No scene where all beats are camera-only; the payoff beat moves a subject.
- [ ] s01's first beat starts in motion.
- [ ] No two consecutive scenes with identical `shot_size` + `angle`; at least 3 distinct shot sizes in a 30 s video (5 in 60 s).
- [ ] Every character `ref` is a library id or flagged as new (character-designer will put it in `cast.requests`).
- [ ] Every environment `ref` is reusable or will be defined by the environment-designer; scenes are grouped to limit distinct environments (shorts: ≤ 3).
- [ ] Each scene has lighting mood, animation methods, SFX cues and transition.
- [ ] House devices used where abstract ideas appear; ≤ 1 device per scene in shorts.
- [ ] Feasibility tiers set; tier C items flagged to the PM.
- [ ] Vertical safe zones respected (if vertical).
- [ ] Every scene lists `required_assets`; `exists` checked against `assets/`; `to_source` items flagged to the PM for licensing.
- [ ] VFX use the v2 types (house devices by name, not `other`).
- [ ] Sentences the first-listen test found hard to picture get the strongest, most literal beats.
- [ ] `studio.py validate <slug> --stage storyboard` passes; storyboard.md written.

## Handoff

After the user approves the storyboard gate, these stages unlock:
- **style** (visual-style-director): reads your `style_notes`, lighting moods and devices → `design/style.json`; may need its own user gate.
- **narration** (voice director): spends ElevenLabs credits, so it only runs after your gate; your scenes = its audio files.
- After style: **characters** (refs, wardrobe, actions → `design/cast.json`) and **environments** (refs, descriptions → `design/environments.json`), both working from `required_assets`.
- After narration: **shots** (camera intent), **animation** (beats, methods), **vfx** (effect types → `plans/vfx.json`), **lighting**, **sound**, **music**, **captions**.

Commands:
```bash
uv run scripts/pipeline/studio.py validate <slug> --stage storyboard
uv run scripts/pipeline/studio.py stage <slug> storyboard done --note "N scenes, tiers A:x B:y C:z"
```
Tell the PM: scene count, environments and characters needed (new vs library), `to_build` / `to_source` assets, tier C risks, and that the storyboard gate awaits the user.

## Example beat set (demo-hammer-feather, s02)

```json
"beats": [
  { "id": "s02.b1", "sentence_ids": ["s02.1"],
    "action": "Theo opens both hands: the hammer drops straight down while the feather starts to drift.",
    "motion": ["character", "object", "camera"], "visual_focus": "the two objects separating in height" },
  { "id": "s02.b2", "sentence_ids": ["s02.2"],
    "action": "Air-flow streaks push up against the feather and a Ghost Trail traces its slow zig-zag; the hammer thuds into the lawn.",
    "motion": ["object", "vfx", "camera"], "visual_focus": "the feather against the air streaks" }
]
```

Note how each beat names a visible event, what moves, and one focal subject, and how the abstract line ("Air pushes back…") becomes a device (air streaks plus Ghost Trail). The full board is in `templates/examples/demo-hammer-feather/storyboard/` (4 scenes: tiers A 2, B 2, C 0).

## Common problems → fixes

| Symptom | Fix |
|---|---|
| "Theo stands and explains" beats | Give him an action tied to the sentence, or move focus to an object or device that moves |
| Same medium eye-level shot every scene | Apply the escalation-through-camera table in `references/scene-rules.md` §3 |
| A scene needs two places | Ask the script-writer to split the segment at the place change |
| Abstract sentence ("energy is conserved") | Pick a recipe in `references/visual-vocabulary.md`; if none fits, send it back to the script |
| Too many environments in a short | Merge into ≤ 3; reuse with variants (time of day, angle) |
| Tier C creature or simulation | Offer a tier A/B equivalent (silhouette, stylised particles, Cutaway Plane) |
| Validation: sentence not covered | Add a beat, or add the sentence id to an existing beat that visibly carries it |
| Loop ending | Last scene `transition_out: match_cut`; final frame composition matches s01 frame 1 |

## Standalone use

Given any narration: split it by sentence, propose scenes, and return the per-scene cards from `templates/storyboard.md` in chat. Inside a project, write the JSON and MD files. If the narration isn't segmented, propose segment boundaries (picture changes) and say the script-writer should confirm them.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Stage state, validation (incl. script ↔ storyboard cross-checks), approvals | available, tested | `uv run scripts/pipeline/studio.py …` |
| Storyboard schema | available | `schemas/storyboard.schema.json` |
| Blank skeleton | available | `templates/stages/storyboard.json` |
| Worked example | available | `templates/examples/demo-hammer-feather/storyboard/` |
| storyboard.md generator: deterministic, follows the template, links each scene's blocking sheet when it exists | exists, tested (`tests/test_storyboard_tools.py`) | `uv run scripts/storyboard/render_md.py --project <slug>` → `storyboard/storyboard.md` |
| Blocking contact sheets: Workbench grey-box still per beat (keyword-staged figures and props, camera from `camera`, labels, caption-band and UI-zone overlay), tiled per scene plus a full board | exists, tested; about 4 s for the 4-scene example. Grey-box blocking for internal review only, not final art; staging is inferred from beat wording, so check each still against the beat. Built-in Blender font | `uv run scripts/blender/blocking.py --project <slug> [--scene sNN]` → `storyboard/contact_sheets/blocking_<sNN>.png`, `blocking_board.png` |
| `required_assets` existence check against `assets/registry.json` | manual for now | `assets/registry.json` |

## References

- `references/visual-vocabulary.md`: how to show abstract ideas, each with a feasibility tier.
- `references/scene-rules.md`: no-static rules, beat coverage, shot variety, transition grammar, feasibility tiers, duration rules, vertical vs horizontal staging.
- `templates/storyboard.md`: approval board format (per-scene cards).
- `config/house-style.md`: devices, palette, camera language, caption zone.
