# Environment Brief: <Name> (`<id>`)

> Fill for every new environment (library or inline). Library: save as `assets/environments/<id>/brief.md`. Inline: put the essentials in the definition's `description` and keep this file in `projects/<slug>/design/env_<id>.md`.

| Field | Value |
|---|---|
| Used in | <project slug> scenes <sNN, …> |
| Category | space / planet_surface / atmosphere / interior / exterior_urban / nature / underwater / microscopic / body_interior / abstract / studio |
| Style | stylized / realistic / hybrid |
| Build method | procedural_bpy / geometry_nodes / library_blend / hdri_plus_props / mixed |
| Recipe | <recipe name from procedural-recipes.md> |
| Seed | <int> |
| Status target | concept / recipe_ready / production_ready |

## 1. Story purpose

<What this place must communicate in one or two sentences, e.g. "an ordinary, safe backyard, so the later Moon scene feels alien by contrast".>

## 2. What the camera sees

| Shot (from storyboard) | Shot size / angle | What must be in frame | Hero area |
|---|---|---|---|
| <sNN> | <wide, low> | <ground, horizon, prop> | <impact spot, 2 m radius> |

## 3. Look

- Palette (hex): <…> (from `config/house-style.md` + supporting colours)
- Time of day / light mood: <…> → lighting preset suggestion: <house_three_point / space_hard_sun / …>
- World: sky_texture (`MULTIPLE_SCATTERING`, sun elevation …) / gradient (<name>) / starfield / solid / hdri (<registered id>)
- Atmosphere: none / mist_pass (start, depth) / fog_cards / local_volume / world_volume, with the reason
- Physical honesty notes: <e.g. vacuum: no fog, hard shadows>

## 4. Parameters

| Param | Value | Why |
|---|---|---|
| <size_m> | <…> | <…> |

## 5. Props

| Prop id | Source (procedural / library / new_asset) | Count | Notes |
|---|---|---|---|
| <…> | <…> | <…> | <…> |

## 6. Variants

| Variant | Changes | Used in |
|---|---|---|
| <dusk> | <world.params.sun_elevation_deg: 6> | <sNN> |

## 7. Performance

- Heavy features: <volumes, ocean resolution, dense scatter>
- Estimated memory: <GB> (planning estimate; replace with a measurement in Phase 4)
- Measured frame time at eevee_final: <s> (Phase 4)

## 8. Originality and licences

- [ ] No real brands, logos, readable signage or recognisable landmarks
- [ ] No third-party assets, **or** all registered in `assets/registry.json` with licences (ids: <…>)
- [ ] Look follows the house style (Diorama Realism) and is not modelled on another channel's environments
