# Mixamo Clip Library (planned)

The planned starter set of Mixamo clips for `assets/animations/`, with the ids that `animation.json → tracks[].clip` will use. **No clips are downloaded yet.** Downloading is a manual browser step by the user (Adobe sign-in). Import and registration happen in Phase 4.

Download settings for every clip: **FBX Binary, Without Skin, 30 fps, keyframe reduction none**. Locomotion: **In Place on**. Full settings and the licence note are in `character-designer/references/mixamo-workflow.md`.

> Mixamo's catalogue names change over time. The "search term" column is what to type into Mixamo's search. Pick the closest match, then record the exact Mixamo name in the registry (`source.original_filename`) and in the table below. **Verify each clip on each character it's used with.**

## 1. Starter set

| Clip id | Mixamo search term | In place | Loop | Use |
|---|---|---|---|---|
| `idle_breathing` | "Breathing Idle" | n/a | yes | default standing idle |
| `idle_happy` | "Happy Idle" | n/a | yes | light, upbeat beats |
| `idle_look_around` | "Looking Around" | n/a | no | curiosity, establishing |
| `idle_nervous` | "Nervously Look Around" | n/a | yes | tension before danger |
| `walk_casual` | "Walking" | **yes** | yes | everyday movement |
| `walk_cautious` | "Sneak Walk" / "Crouched Walking" | **yes** | yes | approaching danger |
| `run_panic` | "Running" / "Fast Run" | **yes** | yes | fleeing, urgency |
| `jump_up` | "Jump" | no | no | small jumps (airtime may be replaced by procedural physics) |
| `fall_idle` | "Falling Idle" | n/a | yes | long falls (body loop while procedural root motion moves the character) |
| `fall_flail` | "Falling" | n/a | yes | panicked fall |
| `land_hard` | "Hard Landing" | no | no | heavy landings |
| `stumble_back` | "Stumble Backwards" | no | no | shock, being pushed |
| `react_surprised` | "Surprised" | n/a | no | reveals |
| `react_terrified` | "Terrified" | n/a | no | danger peaks |
| `gesture_point` | "Pointing" | n/a | no | directing attention |
| `gesture_shrug` | "Shrugging" | n/a | no | "who knows?" |
| `think_chin` | "Thinking" | n/a | yes | before a reveal (check hand/head clipping on 6.5-head rigs) |
| `wave_hello` | "Waving" | n/a | no | greetings, outros |
| `pick_up` | "Picking Up" | no | no | object interaction |
| `throw_object` | "Throw" | no | no | object interaction |
| `sit_idle` | "Sitting Idle" | n/a | yes | seated scenes |
| `swim_tread` | "Treading Water" | n/a | yes | water |
| `swim_forward` | "Swimming" | **yes** | yes | water travel |
| `float_zero_g` | "Floating" | n/a | yes | space (combine with `float_bob`) |

There's no good stock clip for "hold two objects up for comparison" (needed by the demo): keyframe it on IK controls or the arm bones (`hold_two_objects_up` pose, see `expressions-and-poses.md`).

## 2. Root motion

- Mixamo stores travel on `mixamorig:Hips`. **In Place** removes horizontal Hips travel and keeps the vertical bob.
- Travel is added by keying the character's root empty (`<scene>__char__<id>`) along the path. To avoid foot sliding, root speed = stride length × steps per second:

| Clip | Steps / s at 30 fps | Typical stride | Root speed |
|---|---|---|---|
| `walk_casual` | 2.0 (15 frames per step) | 0.65–0.75 m | 1.3–1.5 m/s |
| `walk_cautious` | ~1.4 | 0.45 m | ~0.6 m/s |
| `run_panic` | 3.0–3.75 | 1.2–1.5 m | 3.6–5.6 m/s |
| `swim_forward` | n/a | n/a | 0.6–1.0 m/s |

Measure the real stride once per clip on Theo (Phase 4) and replace these estimates in this table.

- Non-In-Place clips (`land_hard`, `stumble_back`, `pick_up`) contain real travel. Place them where the motion ends correctly, or bake their Hips travel into the root empty (Phase 4 helper).

## 3. NLA blending on Blender 5.2

All strips of one character go into its armature's NLA (`animation_data.nla_tracks`). Verified `NlaStrip` properties are listed in `mixamo-workflow.md` §5.

| Situation | Setup |
|---|---|
| Idle → action → idle | three strips on alternating tracks, overlapping 6–10 frames, `blend_in`/`blend_out` = overlap |
| Looping idle under one-off actions | idle on the bottom track with `repeat` to cover the scene; actions on an upper track (`blend_type = 'REPLACE'`) with blends |
| Hand-key fix on top of a clip (raise arm to clear the big head) | top track `blend_type = 'COMBINE'` or `'ADD'`, short strip |
| Speed change | strip `scale` (1.25 = 25% slower), or the `speed` field in the animation track |
| Last strip should hold its final pose | `extrapolation = 'HOLD_FORWARD'` |

Track fields mapping: `start_s`/`end_s` → strip frames, `loop` → `repeat` to fill the duration, `speed` → `1/scale`, `blend_in_s`/`blend_out_s` → frames.

## 4. Retargeting caveats

- Clips work directly on any character rigged with the Mixamo auto-rigger (same `mixamorig:` bone names). That's the studio default.
- Characters with other rigs (MPFB default or game-engine rig, Rigify) need retargeting. Blender 5.2 has no general built-in retargeter. Options (Phase 4 decision, needs user approval for any new extension): re-rig the character via Mixamo upload (preferred), or a free retargeting add-on (evaluate licence and 5.2 compatibility first).
- Proportion issues on 6.5-head characters: hands to face, arms crossing the chest. Fix with additive `COMBINE` strips (3–6° arm raise).
- Clips assume a flat floor. On terrain, key the root Z per contact or use a foot IK pass (Phase 4+).
- Slotted actions: when a clip action imported on one armature is used on another, the strip or animation data needs a suitable slot. Verify the strip slot assignment flow on 5.2 in Phase 4.

## 5. Registration

Each clip is registered in `assets/registry.json` (type `animation`, source Mixamo, licence per `mixamo-workflow.md` §8) **before** it's referenced in any plan. Once a clip is verified on a character, add its id to that character's `character.json → animations`.
