# Character Library

The central library of reusable characters, maintained by the **character-designer** skill. Productions reference characters by id in `projects/<slug>/design/cast.json`.

## Folder per character

```
assets/characters/<id>/
├── character.json          # spec + status; validates against schemas/character.schema.json
├── reference_sheet.md      # human-readable sheet (template: .claude/skills/character-designer/templates/reference-sheet.md)
├── <id>.blend              # production file: mesh, rig, shape keys, materials   (from status "modeled")
├── <id>_mixamo_upload.fbx  # mesh sent to the Mixamo auto-rigger                   (optional)
├── <id>_rigged.fbx         # Mixamo "With Skin" download                           (optional)
└── renders/                # turnaround_*.png, expressions.png, silhouette.png
```

`<id>` is lowercase kebab or snake case (`theo`, `dr-ines`) and is identical to `character.json → id`.

## Status lifecycle

| Status | Meaning | Exit criteria to the next status |
|---|---|---|
| `concept` | Spec and reference sheet only. No 3D file | Mesh built, stylised to house proportions, silhouette test passed → `modeled` |
| `modeled` | `<id>.blend` has the stylised mesh, materials and wardrobes | Rigged (Mixamo skeleton by default), 3 standard poses and 1 clip tested → `rigged` |
| `rigged` | Skinned and posable | Shape keys for all listed expressions, test close-up render reviewed, verified clips listed in `animations` → `production_ready` |
| `production_ready` | Safe to use in any production | — |

Only lower a status when something breaks. Record why in `meta.notes`.

## Rules

1. **Validate on every edit:** `uv run scripts/pipeline/studio.py validate-file assets/characters/<id>/character.json --schema character`.
2. **Register sources before use.** Any third-party input (MPFB/MakeHuman assets, community clothes or hair, the Mixamo rig) gets an entry in `assets/registry.json` with its licence and a `verified_at` date. Original studio work is registered too (`source.name: "original"`).
3. **Originality.** Every character passes the checklist in `character-designer/references/design-language.md` §7 before it leaves `concept`.
4. **Shared skeleton.** Humans use the Mixamo skeleton (`rig.skeleton: "mixamo_standard"`) so the clip library in `assets/animations/` works on all of them.
5. **Never delete** a character used by a delivered production. Mark it in `meta.notes` instead.

## Current library

| Id | Name | Status | Archetype |
|---|---|---|---|
| `theo` | Theo | rigged | House protagonist / audience stand-in (procedural: `scripts/blender/characters/theo.py`) |

Generic one-off figures that a production asks for in `cast.json → requests` with `plan: "procedural_bpy"` are not library entries. They are built per scene by a recipe in `scripts/blender/characters/` (currently `astronaut.py`: plain white EVA suit, gold visor always down, no insignia or likeness of a real person). Promote one to the library only when it recurs across productions.
