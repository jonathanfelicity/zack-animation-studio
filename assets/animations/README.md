# Animation Library

Reusable animation clips. Two routes exist:

- **Built into a character asset (tested).** A character's `character.json → build.clips` names clips from a registered source. `scripts/blender/build_character.py` retargets them onto the character's Rigify rig and saves them as actions in `<id>.blend` (docs/decisions/0008). Sources are listed in `scripts/blender/charbuild/spec.py → CLIP_SOURCES`, and each has a bone map in `config/retarget/`.
- **Mixamo FBX per clip (planned).** These are for `plans/animation.json` tracks of type `mixamo_clip` (field `clip`). Downloads are a manual step by the user. The bone map `config/retarget/mixamo__rigify_human.json` exists but has not been run yet.

Maintained by the **animation-director** skill together with the character-designer.

## Layout

```
assets/animations/
├── README.md
├── quaternius_ual/          # Quaternius Universal Animation Library, Standard: UAL1_Standard.glb + License.txt (CC0)
├── <clip_id>.fbx            # Mixamo download: FBX Binary, Without Skin, 30 fps, no keyframe reduction
└── mixamo_clips.blend       # (Phase 4) all clips imported as actions with fake users, one per clip id
```

`<clip_id>` is lowercase snake case (`walk_casual`) and is the id used in plans and in `assets/registry.json`.

## Rules

1. **Register before use.** Each clip gets an entry in `assets/registry.json` (type `animation`, source Mixamo, licence per `.claude/skills/character-designer/references/mixamo-workflow.md` §8, `verified_at` date) before any plan references it.
2. **Download settings** are fixed: FBX Binary, Without Skin, 30 fps, keyframe reduction none, In Place for locomotion. Record Overdrive, Arm-Space or Trim adjustments in the registry `notes`.
3. **Verify per character.** A clip counts as working on a character only after it's checked on that character (clipping on 6.5-head proportions). Then add the clip id to the character's `character.json → animations`.
4. **Never redistribute** raw Mixamo files outside the studio (Mixamo terms; verify current wording).
5. Custom (keyframed) actions that are reused also live here as `<clip_id>.blend` and are registered as original work.

## Planned starter set

See `.claude/skills/animation-director/references/mixamo-clips.md` for the 24 planned clip ids, Mixamo search terms, In Place flags and root speeds.

## Current library

| Source (registry id) | File | Licence | Status |
|---|---|---|---|
| `quaternius-ual1-standard` | `quaternius_ual/UAL1_Standard.glb`: 43 actions, 24 fps, Unreal-mannequin-style skeleton | CC0 (shipped License.txt; pack and itch.io pages checked 2026-12-12). Do not redistribute the raw file | Tested 2026-12-12: `Idle_Loop`, `Walk_Loop` and `Idle_Talking_Loop` retargeted onto the MPFB Theo (`assets/characters/theo/theo.blend`, actions `theo__idle`/`__walk`/`__talk`). Idle and talk use a wide, staggered game-ready stance |
| Mixamo | none downloaded | Adobe terms (register each clip) | Not run: downloads need the user's Adobe sign-in |
