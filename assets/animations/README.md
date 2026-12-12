# Animation Library

Reusable animation clips (mostly Mixamo) used by `plans/animation.json` tracks of type `mixamo_clip` (field `clip`). Maintained by the **animation-director** skill together with the character-designer.

## Layout

```
assets/animations/
├── README.md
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

| Clip id | Source | Status |
|---|---|---|
| — | — | Empty. No clips downloaded yet (Phase 4; downloads are a manual step by the user) |
