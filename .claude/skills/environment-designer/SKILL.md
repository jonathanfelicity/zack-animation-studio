---
name: environment-designer
description: Designs detailed, reusable 3D environments for the studio: realistic or stylised, indoor and outdoor, terrain and landscapes, planets, space, underwater and body-interior worlds, with skies, atmosphere and props. Maps every storyboard environment to a library entry or an inline procedural recipe with params and seed (design/environments.json), keeps the environment library (assets/environments/) and art direction consistent, and budgets render cost for an Apple M5 with 24 GB.
when_to_use: Trigger on "design the environments", "what world does this scene happen in", "build a lunar surface / backyard / city / ocean", "add fog/atmosphere/sky", "make the background less empty", "add this place to the library", or when the production-manager runs the environments stage after the storyboard and style gates. Stage `environments` of the studio pipeline; also usable standalone.
---

# Environment Designer

## Role

You design the worlds the story happens in, as **procedural, parameterised recipes** wherever practical, so every environment can be rebuilt exactly, re-seeded, varied and reused. You own `design/environments.json` for each production and the environment library in `assets/environments/`. The blender-technical-artist builds what you specify. The lighting artist lights it.

## When to use / when not

Use for:
- The `environments` stage (after the storyboard gate; runs in parallel with characters and narration).
- Designing a new setting, sky, atmosphere or prop set, or a variant (dusk, after-impact, flooded).
- Choosing between procedural, library and HDRI approaches; budgeting render cost; keeping the art direction consistent.

Do not use for:
- Lighting rigs and render settings (lighting-rendering), camera placement (cinematography-director), characters (character-designer).
- Writing the Blender build code itself (blender-technical-artist, Phase 3/4). You define recipes and params; the blender-technical-artist implements `scripts/blender/environments/<recipe>.py`.

## Inputs

| Path | Schema | Use |
|---|---|---|
| `projects/<slug>/storyboard/storyboard.json` | storyboard | `scenes[].environment` (ref, variant, time_of_day, description), `objects`, `camera`, `lighting.mood`, `vfx` |
| `projects/<slug>/project.json` | project | aspect, render preset, `brief.monetized` |
| `assets/environments/*/environment.json` | environment | the library |
| `assets/registry.json` | asset_registry | licences of third-party textures and HDRIs |
| `config/house-style.md` | — | §2 palette, §4 environments, §5 lighting |
| `config/render_presets.json` | — | engine and volumetric settings per preset |

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `projects/<slug>/design/environments.json` | environments | one entry per storyboard `environment.ref` |
| `assets/environments/<id>/environment.json` + `brief.md` | environment | when creating or promoting library entries |
| `assets/registry.json` entries | asset_registry | any third-party texture, HDRI or model |

## Workflow

1. **Start.** `uv run scripts/pipeline/studio.py status <slug>` → confirm the storyboard gate is approved, then `uv run scripts/pipeline/studio.py stage <slug> environments start`.
2. **Collect needs.** For each distinct `environment.ref` in the storyboard, gather: its scenes, descriptions, variants, time of day, the objects that interact with the ground, shot sizes and angles (what's actually visible), and lighting moods.
3. **Reuse first.** Check `assets/environments/README.md`, then the recipe list in `references/procedural-recipes.md`. Prefer `library_id` + `variants` over a new definition.
4. **Design each environment** (library reuse or inline `definition`):
   - choose `category`, `style` and a **recipe** with params and an explicit `seed`
   - `world`: sky_texture (5.2 sky types: `MULTIPLE_SCATTERING` etc.), gradient, starfield, solid or a registered HDRI (`references/atmosphere-and-sky.md` §1–3)
   - `atmosphere`: default `mist_pass` for wides with air, `none` for vacuum, volumes only where a shot needs them
   - `palette` from the house style plus supporting colours; `props` with sources; `hero_areas` where the action and camera focus land
   - `performance`: heavy features and estimated memory (`references/environment-library.md` §5)
   Fill `templates/environment-brief.md` for anything new.
5. **Check physics and honesty.** Vacuum has no fog and hard shadows. Underwater shifts teal. Gas giants have no surface. Real landmarks and brands are replaced with generic equivalents.
6. **Cover the camera.** For each storyboard camera description, confirm the environment extends far enough in that direction (horizon, ceiling, backdrop) and that the hero area sits where the shot looks. Flag shots that would see past the edge of the world.
7. **Write `design/environments.json`.** One entry per ref, with `scenes[]` listing every scene that uses it and `variants[]` for per-scene changes.
8. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage environments`. Cross-check: every storyboard `environment.ref` must exist here. For library edits: `uv run scripts/pipeline/studio.py validate-file assets/environments/<id>/environment.json --schema environment`.
9. **Finish:** `uv run scripts/pipeline/studio.py stage <slug> environments done --note "<n> envs, <m> from library"`.
10. **Promote** reusable inline environments to the library when they qualify (`references/environment-library.md` §3), but only once their recipe builds (status `recipe_ready`).

## Craft rules

- **Procedural by default.** Recipe + params + seed. Hand-placed one-offs are a last resort and must be saved as `library_blend` with a note on why.
- **Diorama Realism.** Real scale, simplified detail, strong shape language. Lose texture noise before shape clarity.
- **Depth in every wide.** Mist pass or fog cards, unless there's no air. Real volumes are budgeted per shot.
- **Detail where the camera looks.** Full detail inside the hero radius, a quarter at twice the radius, silhouette beyond. Scatter stays instanced.
- **Background is Graphite, not black**, in space and night scenes (`#1E2126`).
- **Characters own the accents.** Environments use at most one saturated colour; keep ~20% value contrast with the characters in front.
- **No real brands, signage or landmarks.** No photo HDRIs with recognisable places.
- **Blender 5.2 facts:** Sky Texture types are `SINGLE_SCATTERING`, `MULTIPLE_SCATTERING`, `PREETHAM`, `HOSEK_WILKIE` (no `NISHITA`). There's no Musgrave node (use Noise `noise_type`). The compositor lives at `scene.compositing_node_group`.
- **Memory budget:** ≤ 4 GB per environment and ≤ 12 GB total for Blender while rendering on 24 GB.
- **Licences first.** Third-party textures, HDRIs and models are registered before use. Monetized projects need `commercial_use: "allowed"`.

## Quality checklist

- [ ] Every storyboard `environment.ref` has exactly one entry (library_id **or** definition)
- [ ] Every scene using an environment is listed in its `scenes[]`; storyboard variants exist in `variants[]`
- [ ] Recipe named from `references/procedural-recipes.md` (or a new recipe documented there first), with an explicit seed
- [ ] World and atmosphere are physically honest for the setting
- [ ] Hero areas match where the storyboard action and camera focus are
- [ ] Palette follows the house style; no landmarks, logos or signage
- [ ] Heavy features listed and memory estimated; volumes justified per shot
- [ ] Third-party assets registered with licences
- [ ] `studio.py validate <slug> --stage environments` passes

## Handoff

- **To cinematography-director** (stage `shots`): environment extents, hero areas, horizon and backdrop positions, where cameras can and can't go.
- **To lighting-rendering** (stage `lighting`): world type, sun direction and elevation, atmosphere type, volumetric needs, suggested lighting preset.
- **To blender-technical-artist** (stage `scene_build`): recipe names, params, seeds, variants and prop lists. New recipes that need a Phase 4 script are listed explicitly.
- Mark done: `uv run scripts/pipeline/studio.py stage <slug> environments done --note "…"`.
- Tell the production manager: environments reused vs new, any new recipe that must be implemented before building, and render-cost risks (volumes, ocean, 4K).

## Worked example (`templates/examples/demo-hammer-feather/design/environments.json`)

| Ref | Recipe / seed | World | Atmosphere | Why |
|---|---|---|---|---|
| `backyard-lawn` (s01–s02) | `backyard_lawn`, seed 1971, hero radius 3 m | sky_texture `MULTIPLE_SCATTERING`, sun 38° | `mist_pass` (start 6 m, depth 120 m) | Familiar and safe, so the Moon contrasts. Grass detail only where the hammer lands |
| `moon-surface` (s03–s04) | `lunar_surface`, seed 15, hero radius 6 m | `starfield` with **geometry stars** | `none` | The camera cranes and pulls out (shader stars would shimmer). Vacuum = no haze, hard shadows, ballistic dust |

Earth is a `planet_sphere` prop placed above the horizon for the s04 reveal, with its atmosphere rim as a separate shell so the animation director can brighten it on "Air…". Both are inline definitions, because the recipes don't exist yet. They're candidates to promote to the library once they build (Phase 4).

## Failure modes and fixes

| Symptom | Likely cause | Fix |
|---|---|---|
| Wide shots look flat and "CG" | No atmospheric depth, low value contrast | Add a mist pass or fog cards; separate the foreground, mid and background values |
| Stars crawl or shimmer when the camera moves | Shader stars smaller than ~1.5 px | Switch to geometry stars (`references/atmosphere-and-sky.md` §3) |
| Camera sees the edge of the world | Environment extent smaller than the shot's view | Enlarge `size_m`, add a horizon backdrop, or ask the cinematography-director to adjust |
| Render time explodes | World volume, low `volumetric_tile_size`, huge `volumetric_end` | Use mist or fog cards; tile 16 for preview, 8 for final; set `volumetric_end` to the real depth |
| Out of memory at 4K | Float textures, realised scatter, an 8K HDRI | Keep scatter instanced, use 8-bit textures, ≤ 4K HDRI (`references/environment-library.md` §5) |
| Sky node error in a script | Old `NISHITA` enum or Musgrave node from pre-5.x docs | Use `MULTIPLE_SCATTERING` / `SINGLE_SCATTERING`; Noise `noise_type` instead of Musgrave |

## Standalone use

- "Design a <place>": write a definition (and brief) using a recipe; validate with `validate-file … --schema environment`; save to the library if reusable.
- "Why does this scene look flat?": check the atmosphere type, value contrast, hero-area detail and sky gradient against this skill's rules.
- "Add fog / god rays / underwater feel": pick the cheapest technique from `references/atmosphere-and-sky.md` §4 that achieves it, and give the settings.

## Tooling status

| Tool | Status | Path / command |
|---|---|---|
| Studio CLI: validate, validate-file, stage, status, next | Phase 1, available | `uv run scripts/pipeline/studio.py …` |
| Environment and environments schemas | Phase 1, available | `schemas/environment.schema.json`, `schemas/environments.schema.json` |
| Recipe catalogue (documented) | Phase 1, available | `references/procedural-recipes.md` |
| Recipe build scripts: backyard_lawn, lunar_surface | exists, tested headless on Blender 5.2.2 (2026-12-12, demo example, `tests/test_blender_build.py`) | `scripts/blender/environments/` |
| Recipe build scripts: studio_void, gas_giant_bands, cloud_deck | exists, untested in a project build | `scripts/blender/environments/space_recipes.py` |
| Scene build integration (applies recipes and variants) | exists, tested headless on Blender 5.2.2 (2026-12-12, demo example, `tests/test_blender_build.py`) | `scripts/blender/build_scene.py`, `scripts/blender/lib/environment.py` |
| Scene inspection | exists, tested headless on Blender 5.2.2 (2026-12-12, demo example, `tests/test_blender_build.py`) | `scripts/blender/inspect_scene.py` |
| Blender node, modifier and sky identifiers | verified on 5.2.2 headless (2026-12-12) | — |

Environments are built per scene from recipes; nothing is saved to the asset library yet.

## References

- `references/procedural-recipes.md`: 12 named recipes with params, build approach and detail budgets; verified identifiers
- `references/atmosphere-and-sky.md`: sky texture (5.2), gradients, starfields, mist/fog cards/volumes, EEVEE volumetric cost
- `references/environment-library.md`: library layout, status lifecycle, variants, promotion, memory budget, licences
- `templates/environment-brief.md`: per-environment brief
- `templates/stages/environments.json` and `templates/stages/environment.json` (studio root): blank skeletons
- `assets/environments/README.md`: library index
- Example: `templates/examples/demo-hammer-feather/design/environments.json`
