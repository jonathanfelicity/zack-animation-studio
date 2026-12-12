# 0008: Character generator and character pipeline

**Status:** accepted (2026-12-12). MPFB 2 is the primary generator and CharMorph is the optional alternative. The pipeline is tested on one character (Theo).

## Context

The studio needs stylised, exaggerated, polished 3D humans that read on a phone. That means a larger head, hands and eyes than real people, a clean silhouette, simple saturated materials, and faces that carry big expressions. Each character must be a reusable Blender asset (rig, expressions, materials, clips), not a one-off render, and must look the same in every video.

No character generator produces that look by itself. Both candidates output realistic humans. The house look comes from a studio layer on top of them, driven by each character's JSON spec. The look itself is defined in `config/house-style.md` and `.claude/skills/character-designer/references/design-language.md`. It is original; no other creator's characters are a target.

Eight tools were evaluated on 2026-12-12 on this machine (Apple M5, 24 GB, Blender 5.2.2, headless `--factory-startup`):

| Tool | Role | How it was evaluated | Result |
|---|---|---|---|
| **MPFB 2.0.18** (MakeHuman for Blender) | character generator | installed with its CC0 asset packs (user approved); same sample character built; then the full pipeline below | **primary** |
| **CharMorph 0.4.0** (downloader branch) + Vitruvian 1.6.1 | character generator | installed (user approved); same sample character built | **alternative** (installed, no studio adapter) |
| **Rigify 0.6.10** (bundled) | control rig | generated from MPFB's `rigify.human` metarig; FK, IK and IK/FK switch tested by deforming the body | used for every character |
| **Quaternius Universal Animation Library**, Standard edition | reusable clips | downloaded (user approved); 3 clips retargeted onto Theo | used; first clip source |
| **Mixamo** (Adobe) | standard humanoid clips | on paper: downloads need the user's Adobe sign-in, and Claude never signs in for the user | bone map written, **not run** |
| **Rokoko Vision** | custom motion capture from video | on paper: needs a Rokoko account | optional, user-side |
| **Moveset Free** | extra clips | the free page was unavailable (404); the paid edition was not bought | not available |
| **Blender sculpting** | manual modelling | not a generator; no automation | manual polish tool |

## Same sample character in both generators

Both generators built the same spec (Theo: male, late 20s, 1.78 m, slightly lanky, narrow shoulders), each with its own controls only, before any studio layer. Scripts, raw metrics and the render sheet are in `docs/decisions/0008-evidence/` (`mpfb_sample.py`, `charmorph_sample.py`, `rig_check.py`, `render_check.py`, `cm_perf.py`, `measurements.md`, `generator_comparison.jpg`: MPFB top row, CharMorph bottom row).

Scores are a judgement on a 1–5 scale. The evidence column is what was measured or read.

| Criterion | MPFB 2 | CharMorph | Evidence |
|---|---|---|---|
| Ease of stylisation | 4 | 3 | MPFB macros plus the studio stylise step (temporary rig, pose-scaled head, hands, clavicles and legs, eye field) run before rigging and reach 6.49 heads. CharMorph has hand, eye and shoulder morphs but no head-scale morph, so the stylise step would need porting |
| Face customisation | 3 | 3 | Both expose per-feature face shape sliders. Not compared in depth |
| Body proportions | 4 | 3 | MPFB macros plus stylise pass 4 of 5 house checks (shoulders 1 mm over tolerance, see Gaps). CharMorph was not stylised |
| Topology | 4 | 4 | MPFB body 19,158 verts, CharMorph 39,168. Both all quads; MPFB is lighter |
| Rig quality | 4 | 3 | Both generate Rigify, and FK, IK and the IK/FK switch deform the body in both (MPFB: FK moves 2,209 verts, IK 2,130; CharMorph: 5,119 / 5,062). CharMorph prints 199 "Error adding driver" lines on 5.2 |
| Facial expression controls | 5 | 3 | MPFB: 52 ARKit face units (CC0) with standard names, from which the studio bakes its own keys. CharMorph: 148 `Exp_*` FACS-style keys with custom names; `Exp_Happy` at 1.0 is barely visible |
| Blender integration | 5 | 2 | MPFB is an official extension that works on 5.2. CharMorph is a legacy add-on: its last release (v0.4.0-3) is from 2025-03-27, the 5.x fix exists only on an unreleased branch, and issue #59 says it "doesn't really have a maintainer" |
| Python automation | 5 | 3 | MPFB has a public services API (HumanService, TargetService, FaceService, RigService, AssetService). CharMorph is driven through operators and window-manager properties, headless only once Rigify is enabled |
| Asset consistency | 4 | 3 | MPFB rebuilds from the JSON spec; the test suite's temp rebuild passes the same house checks. CharMorph's defaults add a bra even at Gender_Male 1.0, and its particle hair hung across the face on this morph |
| Apple Silicon performance | 5 | 2 | Build: 8.85 s and 360 MB peak RSS vs 13.2 s and 3,076 MB. EEVEE 720×1280 frame: 0.7 s vs 22–65 s as built (15.2 s without particle hair, 1.9 s without hair and subdivision). Textures: 1–2K vs 4K UDIM |
| Licensing, commercial use | 5 | 4 | MPFB code is GPL-3; every asset used carries "explicitly released as CC0" in its own file header (copied to `assets/characters/_licenses/`). CharMorph code is GPL-3; Vitruvian's `config.yaml` says CC0, but other CharMorph bases are CC-BY or AGPL, so check each one |
| **Total** | **48** | **33** | |

Install sizes: MPFB extension 83 MB plus 287 MB of asset packs; CharMorph 1.2 GB (almost all Vitruvian).

## Decision

1. **MPFB 2 is the primary character generator.** Characters are built headless from `assets/characters/<id>/character.json → build`.
2. **CharMorph stays installed as the optional alternative.** It is not wired into the pipeline: `generator: "charmorph"` is refused with "adapter is not built" until someone ports the stylise and expression steps. If disk space matters, it can be removed (1.2 GB); ask the user first.
3. **Rigify** is the control rig for every human (FK/IK, face controls). The studio keys clips onto the Rigify FK controls.
4. **Clips:** Quaternius UAL (CC0) is the first tested source. Mixamo is used for standard humanoid moves once the user downloads clips: the bone map `config/retarget/mixamo__rigify_human.json` exists but has not been run, so expect fixes on the first clip. Rokoko Vision is the route for custom motion when the user records it on their own account. Moveset is not available.
5. **Sculpting** is the manual tool for what the generator cannot do (hair shapes, face simplification). It sits outside the automated build.

## The pipeline (tested on Theo)

```
character.json → build                      (spec: body macros, stylise, face parts, hair, wardrobes, clips)
  uv run scripts/blender/build_character.py --id <id>      (about 50 s; --no-renders about 25 s)
    MPFB base human → stylise (temporary rig) → Rigify metarig → face parts, clothes
    → ARKit face units → studio expression keys (config/face_expressions.json), driven on brows, lashes, teeth, eyes
    → Rigify rig → hair mass → materials, wardrobe recolour → retargeted clips (config/retarget/*.json)
    → CHAR_<id> collection marked as an asset, textures copied next to the .blend
  → assets/characters/<id>/<id>.blend, textures/, build_report.json, renders/*_sheet.*
```

Code: `scripts/blender/charbuild/` (spec, mpfb_gen, stylise, expressions, materials, hair, wardrobe, retarget, assetize, renders). Tests: `tests/test_character_pipeline.py`. The spec tests run without Blender. The build test rebuilds Theo into a temp folder and opens the saved `.blend` to check the asset mark, rig properties, 3 actions, that `smile` moves the face, that no textures are missing, and that the rest pose is saved.

Theo's results (build 5, `assets/characters/theo/build_report.json`):

| Check | Measured | House |
|---|---|---|
| Height / head | 1.78 m / 0.274 m (6.49 heads) | 1.78 m / 0.27 ± 0.02 m (6.5 heads) |
| Hand length | 0.226 m | 0.21 ± 0.02 m |
| Hip height | 0.89 m | 0.87 ± 0.04 m |
| Eye width | 0.039 m | 0.036 ± 0.004 m |
| Shoulder width | **0.471 m** | 0.44 ± 0.03 m (1 mm over) |
| Rig | Rigify, 930 bones, 181 deform | |
| Face | 32 shape keys (23 house expressions, 9 visemes); peak vertex offset 4–39 mm per key (vis_rest is the neutral mouth) | exact names from expressions-and-poses.md |
| Clips | idle 95 f, walk 51 f, talk 111 f at 30 fps; 53/53 bones mapped; feet 0.7–2.8 cm below the floor at worst | |
| Asset | `theo.blend` 4.4 MB + 10 textures; scene 30,177 verts | |

## Dependencies

| Dependency | Purpose | Licence | Size | Alternatives |
|---|---|---|---|---|
| MPFB 2.0.18 (Blender extension) + MakeHuman system assets + faceunits01 pack | base humans, clothes, face units, metarig | code GPL-3; assets CC0 (per-file headers) | 83 MB + 287 MB | CharMorph (below); MakeHuman standalone app |
| CharMorph 0.4.0 (downloader branch) + Vitruvian 1.6.1 | evaluated alternative | code GPL-3; Vitruvian CC0 | 1.2 GB | MPFB |
| Rigify 0.6.10 | control rig | GPL (bundled with Blender) | 0 (bundled) | MPFB's default rig (no IK/FK controls) |
| Quaternius UAL1 Standard (`assets/animations/quaternius_ual/UAL1_Standard.glb`) | clip source | CC0 (shipped License.txt; pack and itch.io pages, 2026-12-12) | 7.3 MB | Mixamo, Rokoko Vision |

Registry entries: `mpfb-makehuman-theo`, `mpfb-makehuman-theo-textures` and `quaternius-ual1-standard` in `assets/registry.json`.

## Paper evaluations (read 2026-12-12)

- **Mixamo.** Free with an Adobe ID, browser-only, no public API, so downloads are a manual step for the user. The licence statement was read in Adobe's community FAQ repost (community.adobe.com, "Mixamo FAQ: licensing, royalties, ownership, EULA and TOS"): royalty-free in personal, commercial and non-profit projects, and the raw files may not be redistributed or sold. The official helpx page returned 403, so register each downloaded clip and re-check the terms then.
- **Rokoko Vision.** rokoko.com/products/vision, /pricing and the terms page were read. An account is required. The free plan allows 30 s of processing per month with FBX export; BVH needs a paid plan. The terms (v2.0.1) leave the rights to user content, including animations, with the user. Commercial use on the free plan is implied, not stated outright. The Rokoko Blender add-on (Studio Live 1.4.4) shows its retargeting panel only after a browser login. The studio's own retargeter can be used instead once a bone map for Rokoko's skeleton is written.
- **Moveset.** nomicrostudio.itch.io/moveset-free was unavailable (404). The paid edition (nomicrostudio.itch.io/moveset, $30) is a purchase and was not made.
- **Quaternius.** Besides CC0 on the pack and itch.io pages, quaternius.com/license shows a site-wide "QAL v1.0" (last updated 8/28/2026) that does not name this pack. It also allows commercial videos without attribution and forbids redistributing the raw files. Do not redistribute the `.glb`.

## Gaps and consequences

- **The look is a first pass, not final.** The generator layer gives correct proportions, working eyes, expressions and clean colours. The face is still MakeHuman-realistic, and the hair is a procedural mass that reads as a glossy cap. A manual sculpt pass (hair shape, simplified features) or a better hair generator is the next quality step. The user should review the sheets in `assets/characters/theo/renders/`.
- **Shoulders are 1 mm over the house tolerance.** The clavicle lever is at its range limit (0.8) and `muscle` 0.45 barely changed it. Next: an MPFB torso-width target, or a decision that the tolerance measures the deltoids too.
- **The wardrobe is a CC0 approximation.** `utility_jacket` is MPFB's `male_casualsuit05` recoloured to Ember Orange, graphite and white. It has no zip, and the collar stripe is a recoloured strip. `spacesuit_white` is not built.
- **Clip choice.** Quaternius `Idle_Loop` and `Idle_Talking_Loop` are a wide, staggered game-ready stance (source feet about 0.36 m apart). The retarget reproduces this faithfully, but it is not a relaxed narrator stance, so pick calmer clips or author one. Walk dips up to 2.8 cm below the floor at its lowest frame (no foot-lock pass).
- **Scene builds use the asset (since 2026-12-12, at the user's request to remake the demo).** `scripts/blender/characters/library_asset.py` appends `theo.blend` and adapts its Rigify rig to the existing animation plan (hand IK, finger curl, look-at, breathing, holds). Pose recipes (`point_forward`, `fall_flail`, …) and `mixamo_clip` tracks have no mapping on this rig yet.
