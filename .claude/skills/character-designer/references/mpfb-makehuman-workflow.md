# MakeHuman via MPFB: Workflow

**Status:** MPFB 2.0.18 is installed with the MakeHuman system asset pack and the `faceunits01` pack (2026-12-12, user approved). The workflow below is automated by `scripts/blender/build_character.py` and was tested headless on Theo (`tests/test_character_pipeline.py`). Why MPFB and not CharMorph: `docs/decisions/0008-character-generator.md`.

## 1. Install facts

| Item | Where |
|---|---|
| Extension code (module `bl_ext.user_default.mpfb`) | `~/Library/Application Support/Blender/5.2/extensions/user_default/mpfb` (83 MB) |
| User data: asset packs, face units | `~/Library/Application Support/Blender/5.2/extensions/.user/user_default/mpfb/data` (287 MB) |
| Tested version | 2.0.18 (`charbuild/mpfb_gen.py → TESTED`). The build warns on other versions |

`--factory-startup` does not load user extensions, so the build enables MPFB and Rigify itself (`mpfb_gen.enable()`).

## 2. Describe the character, don't click it

Everything goes in `assets/characters/<id>/character.json → build` (schema: `character.schema.json → build`; template: `templates/stages/character.json`):

| Block | Controls |
|---|---|
| `body` | MakeHuman macros: `gender` 0–1, `age_years` (mapped to MakeHuman's age slider), `muscle`, `weight`, `proportions`. Height comes from `appearance.height_m` |
| `stylise` | `head_scale`, `hand_scale`, `eye_scale`, `shoulder_scale`, `leg_scale`: applied by a temporary rig *before* rigging, then the body is normalised back to the spec height |
| `face` | system assets: `eyes`, `eyebrows`, `eyelashes`, `teeth`, `tongue`. Thick brows read better on a phone (`eyebrow009` has the most coverage) |
| `hair` | `style: "mass"` grows a sculpted shell from the scalp (`thickness_m`, `top_extra_m`, `top_power`, `sweep`, `sweep_m`, `ridge_m`, …), or `"asset"` for an MPFB hair asset, or `"none"` |
| `wardrobes` | per wardrobe id: MPFB clothes (`mpfb`) and `recolour` rules (by loose part index, nearest source colour, or a band from the top or bottom) → palette hex |
| `clips` | `{id, source, action, loop}` from a registered clip source (see animation-director) |

## 3. What the build does

1. MPFB base human from the macros (no subdivision applied; the body stays at 19,158 verts).
2. **Stylise** with MPFB's default rig as a temporary armature: pose-scale `head`, `wrist.*`, `clavicle.*` (children don't inherit scale) and the leg segments, apply, delete the temporary rig. Enlarge each eye region around its centroid. Normalise to the spec height with the feet at z = 0.
3. Add the `rigify.human` metarig, then face parts and clothes with `set_up_rigging` (they fit and parent to the nearest skeleton, so add the metarig first). Clothes add a `Delete.<asset>` mask on the body.
4. Load the 52 ARKit face units, bake the house keys from `config/face_expressions.json` (exact names from `expressions-and-poses.md`, house strength 1.25 on expressions), copy them to the brows, lashes, teeth and eyes, drive those from the body keys, then drop the raw units (`keep_arkit_units: false`).
5. Generate the Rigify rig `<id>__rig` (children re-weighted to the `DEF-` bones).
6. Hair mass, skin (lip mask), textured eyes with the iris recoloured to `appearance.eye_color`, alpha-card brows and lashes, wardrobe recolour.
7. Retarget the clips, check the feet against the floor, save in the rest pose.
8. `CHAR_<id>` collection marked as an asset, textures copied next to the .blend, review renders and sheets.

Measurements against `design-language.md` §1 (head, hands, shoulders, hips, eye width) go into `build_report.json → checks`. A miss is a warning, not a failure.

## 4. Manual polish (Blender sculpting)

The automated look is a first pass: MakeHuman faces stay fairly realistic, and the hair mass is smooth. Do manual sculpt or shape fixes in a copy, and never hand-edit the built `<id>.blend` (the next build overwrites it). Once a manual step proves necessary every time, fold it into `charbuild/` and the spec.

## 5. Files produced (per character)

```
assets/characters/<id>/
├── character.json          # spec incl. build block
├── <id>.blend              # CHAR_<id> (asset): <id>__body, __rig, __hair, __eyes, … + clips <id>__<clip>
├── textures/               # images used by the .blend (relative paths)
├── build_report.json       # steps, timings, measurements, checks, rig, face keys, wardrobe parts, clips
└── renders/                # turnaround_sheet.jpg, expressions_sheet.jpg, silhouette_sheet.png, clips_sheet.jpg
```

## 6. Licences (verified 2026-12-12)

- The base mesh and every system asset used carry "This asset was explicitly released as CC0 in september 2020" in their own file headers. Every `faceunits01` entry has `license: CC0`. Verbatim copies: `assets/characters/_licenses/mpfb_cc0_statements.txt`. Registry: `mpfb-makehuman-theo`, `mpfb-makehuman-theo-textures`.
- MPFB's code is GPL-3. That covers the plugin, not the output meshes.
- **Community assets** (user-contributed hair, clothes, skins) carry their own licences, often CC-BY. Check the header of each file and register it before use. A new character using different MPFB assets needs its own registry entry.

## 7. Known issues

| Issue | Status / mitigation |
|---|---|
| The procedural eye material renders blank white in EEVEE | Fixed: the eyes use MakeSkin textures with an iris recolour (`materials.eyes`) |
| `shoulder_scale` only narrows the clavicles; the deltoid mass stays | Theo measures 0.471 m vs 0.44 ± 0.03 m. Next lever: an MPFB torso-width target |
| Clothes come in fixed CC0 cuts | The recolour gives palette-exact garments; distinctive cuts (zips, panels) need modelling |
| Default armature modifier duplicated on some children | The build removes duplicates (`build_report → rig.duplicate_armature_modifiers_removed`) |
