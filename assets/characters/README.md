# Character Library

The central library of reusable characters, maintained by the **character-designer** skill. Productions reference characters by id in `projects/<slug>/design/cast.json`.

## Folder per character

```
assets/characters/<id>/
├── character.json          # spec + status; validates against schemas/character.schema.json
├── reference_sheet.md      # human-readable sheet (template: .claude/skills/character-designer/templates/reference-sheet.md)
├── <id>.blend              # asset: CHAR_<id> collection (marked as asset), Rigify rig, shape keys, materials, clips
├── textures/               # images the .blend uses (copied by the build, relative paths)
├── build_report.json       # measurements vs house proportions, rig, face keys, clips, timings
└── renders/                # turnaround_sheet.jpg, expressions_sheet.jpg, silhouette_sheet.png, clips_sheet.jpg
```

`<id>` is lowercase kebab or snake case (`theo`, `dr-ines`) and is identical to `character.json → id`.

## Building a character asset (MPFB pipeline, docs/decisions/0008)

Add a `build` block to `character.json` (body macros, stylise scales, face parts, hair, wardrobes with CC0 MPFB clothes and recolour rules, clips), validate, then run:

```bash
uv run scripts/blender/build_character.py --id <id>            # about 50 s on the M5; --no-renders about 25 s; --out DIR for a scratch build
```

The build is headless and reproducible. It writes `<id>.blend`, `textures/`, `build_report.json` and review sheets in `renders/`, and exits 1 if a step failed (the report says which). Review the sheets before raising the status. The template build block is in `templates/stages/character.json`. CC0 statements for the MPFB assets are in `_licenses/`.

## Status lifecycle

| Status | Meaning | Exit criteria to the next status |
|---|---|---|
| `concept` | Spec and reference sheet only. No 3D file | Mesh built, stylised to house proportions, silhouette test passed → `modeled` |
| `modeled` | `<id>.blend` has the stylised mesh, materials and wardrobes | Rigged (Rigify via the MPFB build by default), 3 standard poses and 1 clip tested → `rigged` |
| `rigged` | Skinned and posable | Shape keys for all listed expressions, test close-up render reviewed, verified clips listed in `animations` → `production_ready` |
| `production_ready` | Safe to use in any production | — |

Only lower a status when something breaks. Record why in `meta.notes`.

## Rules

1. **Validate on every edit:** `uv run scripts/pipeline/studio.py validate-file assets/characters/<id>/character.json --schema character`.
2. **Register sources before use.** Any third-party input (MPFB/MakeHuman assets, community clothes or hair, the Mixamo rig) gets an entry in `assets/registry.json` with its licence and a `verified_at` date. Original studio work is registered too (`source.name: "original"`).
3. **Originality.** Every character passes the checklist in `character-designer/references/design-language.md` §7 before it leaves `concept`.
4. **Shared skeleton.** Humans built by the MPFB pipeline share one Rigify rig layout (`rigify_human_mpfb`), so every clip retargeted through `config/retarget/` fits all of them. The older plan (the Mixamo skeleton for everyone) is replaced by retargeting onto Rigify.
5. **Never delete** a character used by a delivered production. Mark it in `meta.notes` instead.

## Current library

| Id | Name | Status | Archetype |
|---|---|---|---|
| `theo` | Theo | rigged | House protagonist / audience stand-in. Productions use the procedural build (`scripts/blender/characters/theo.py`). The MPFB asset `theo.blend` (built 2026-12-12, Rigify, 32 face keys, 3 clips) is not yet loaded by scene builds |

Generic one-off figures that a production asks for in `cast.json → requests` with `plan: "procedural_bpy"` are not library entries. They are built per scene by a recipe in `scripts/blender/characters/` (currently `astronaut.py`: plain white EVA suit, gold visor always down, no insignia or likeness of a real person). Promote one to the library only when it recurs across productions.
