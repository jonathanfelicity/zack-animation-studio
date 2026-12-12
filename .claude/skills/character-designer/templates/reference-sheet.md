# Character Reference Sheet: <Name> (`<id>`)

> Copy to `assets/characters/<id>/reference_sheet.md`. Keep in sync with `character.json`: if they disagree, `character.json` wins.

| Field | Value |
|---|---|
| Status | concept / modeled / rigged / production_ready |
| Archetype | <story function, e.g. "everyman protagonist"> |
| First used in | <project slug, scene ids> |
| Build path | mpfb_makehuman → Mixamo auto-rig / procedural_bpy / blender_custom |
| Owner skill | character-designer |
| Last updated | YYYY-MM-DD |

## 1. One-line description

<Who this character is in one sentence a storyboard artist can draw from.>

## 2. Proportions

| Measure | Value |
|---|---|
| Height | <m> |
| Head heights | 6.5 (house) / <other + reason> |
| Build | <slim / average / stocky / …> |
| Age range | <…> |
| Notable proportion changes | <head ×1.12, hands +10%, …> |

## 3. Silhouette

- Hair mass: <shape that makes the head unique>
- Signature garment: <shape>
- Accessory (max one): <or none>
- Silhouette test (128 px, 3 poses): ☐ passed on YYYY-MM-DD, image `renders/silhouette.png`

## 4. Colour

| Part | Hex | Palette role |
|---|---|---|
| Skin | `#……` | — |
| Hair | `#……` | — |
| Eyes | `#……` | — |
| Main garment | `#……` | Ember Orange (Theo only) / Deep Teal / … |
| Secondary | `#……` | |
| Accent (≤5%) | `#……` | |

## 5. Wardrobes

| Wardrobe id | Items | Palette | Used in |
|---|---|---|---|
| `<default_id>` | <items> | <hex list> | default |
| `<alt_id>` | <items> | <hex list> | <story types> |

## 6. Face and expressions

- Supported expression keys: <list from expressions-and-poses.md §1>
- Component keys: blink_L/R, brow_up_L/R, …
- Visemes: none / full 9-key set
- Expression sheet render: `renders/expressions.png`

## 7. Poses

<List pose names from expressions-and-poses.md §3 that are tested on this character.>

## 8. Rig

| Item | Value |
|---|---|
| Rig type | mixamo / rigify / mpfb / custom / none |
| Skeleton | mixamo_standard / … |
| Root bone | `mixamorig:Hips` |
| Facial | shape_keys / bones / none |
| Scale note | <e.g. armature imported at 0.01: do not apply scale> |
| Verified clips | <clip ids that look right on this character> |

## 9. Continuity rules

- <rule: e.g. "collar stripe always visible">
- <rule>

## 10. Originality (required, from design-language.md §7)

- [ ] Not based on a real person. Real people in stories are shown generically.
- [ ] Three most distinctive features: 1) <…> 2) <…> 3) <…>. This combination is not a known character's signature look.
- [ ] No borrowed costume, uniform, logo, insignia or readable text.
- [ ] Not a lookalike of any other channel's recurring character.
- [ ] Name checked: not a famous character's name.
- [ ] All source assets registered in `assets/registry.json` with licences.

## 11. Source files and licences

| File | Source | Licence | Registry id |
|---|---|---|---|
| `<id>.blend` | MPFB base + studio edits | CC0 base (verify) + original work | `<id>` |
| `<id>_rigged.fbx` | Mixamo auto-rig | Mixamo / Adobe terms (verify) | `<id>_rig` |

## 12. Turnaround and renders

| View | File | Date |
|---|---|---|
| Front | `renders/turnaround_front.png` | |
| Side | `renders/turnaround_side.png` | |
| Back | `renders/turnaround_back.png` | |
| 3/4 | `renders/turnaround_3q.png` | |
