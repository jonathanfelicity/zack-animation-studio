# Procedural Actions

Recipes for `animation.json → tracks[].procedural.recipe`. Each recipe has a name, params (the `procedural.params` object), the maths, and the Blender approach.

**Reference code:** `../templates/procedural_recipes_sample.py` implements every recipe below and passes its self-test on **Blender 5.2.2 LTS** (headless, 2026-12-12):

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
  --python .claude/skills/animation-director/templates/procedural_recipes_sample.py -- --self-test
# → SELFTEST_OK moon_land=1.405s earth_land=0.571s bounce_end=1.37s ghosts=3 fcurves(hammer)=1
```

Phase 4 moves this code into `scripts/blender/animation/`, applied by the scene build from `plans/animation.json`.

## 0. Blender 5.x animation API facts (verified on 5.2.2)

- **`Action.fcurves` no longer exists.** Actions are layered/slotted. Get F-curves through the channelbag:
  ```python
  from bpy_extras import anim_utils
  ad = obj.animation_data
  bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
  for fc in bag.fcurves: ...
  ```
  Also available: `action_ensure_channelbag_for_slot`, `animdata_get_channelbag_for_assigned_slot`, `action_get_first_suitable_slot`.
- `obj.keyframe_insert(data_path, index=i, frame=f)` still works and creates the action and slot automatically. It works on constraints (`con.keyframe_insert("offset_factor", …)`) and shape keys (`key_block.keyframe_insert("value", …)`).
- Keyframe `interpolation`: `CONSTANT`, `LINEAR`, `BEZIER`, plus easing curves `SINE`, `QUAD`, `CUBIC`, `QUART`, `QUINT`, `EXPO`, `CIRC`, `BACK`, `BOUNCE`, `ELASTIC`. `easing`: `AUTO`, `EASE_IN`, `EASE_OUT`, `EASE_IN_OUT`. Handle types: `FREE`, `ALIGNED`, `VECTOR`, `AUTO`, `AUTO_CLAMPED`.
- F-curve modifier types: `GENERATOR`, `FNGENERATOR`, `ENVELOPE`, `CYCLES`, `NOISE`, `LIMITS`, `STEPPED`, `SMOOTH`. All share `use_restricted_range`, `frame_start`, `frame_end`, `blend_in`, `blend_out`, `influence`.
  - `NOISE`: `scale` (noise period in frames), `strength`, `phase`, `offset`, `depth`, `lacunarity`, `roughness`.
  - `CYCLES`: `mode_before`/`mode_after` (`NONE`, `REPEAT`, `REPEAT_OFFSET`, `MIRROR`), `cycles_before`/`cycles_after`.
- Drivers: `obj.driver_add("location", 2).driver.expression = "sin(frame/10)*0.1"` works (`frame` is in the driver namespace). Prefer baked keys or modifiers for anything that has to render identically on every machine.
- Constraints used here: `TRACK_TO`, `DAMPED_TRACK`, `LOCKED_TRACK`, `FOLLOW_PATH` (`target`, `offset_factor`, `use_fixed_location`, `use_curve_follow`, `forward_axis`, `up_axis`), `CHILD_OF`, `COPY_LOCATION`, `CLAMP_TO`, `PIVOT`.
- Transparent materials for EEVEE: `material.surface_render_method = 'BLENDED'` (or `'DITHERED'`).

## 1. Time mapping

Plans use scene-local seconds. Convert with:

```
frame = scene_frame_start + t_s * fps
```

The build script decides `scene_frame_start` per scene .blend (see the build report). Recipes never hardcode frame numbers.

## 2. Recipe catalogue

| Recipe | Params (defaults) | Typical target |
|---|---|---|
| `ballistic_fall` | `g` (9.81), `drop_height_m` (current z), `ground_z` (0), `v0` (0), `time_scale` (1.0) | dropped objects, falling people (short drops), debris |
| `flutter_fall` | `v_terminal` (0.5), `g` (9.81), `sway_m` (0.15), `sway_hz` (0.8), `tilt_deg` (25), `ground_z` (0) | feathers, leaves, paper, ash |
| `float_bob` | `amplitude_m` (0.05), `period_s` (2.4) | zero-g, buoyant objects, hovering probes |
| `spin` | `turns_per_s` (0.5), `axis` (2 = Z) | planets, coins, debris, propellers |
| `shake` | `strength` (0.05), `frequency_hz` (8), `blend_s` (0.15), `data_path` ("location"), `seed` (0) | impacts, rumbles, shivering, engines |
| `squash_bounce` | `drop_height_m` (1.0), `g` (9.81), `restitution` (0.55), `bounces` (3), `squash` (0.7), `ground_z` (0) | balls, droplets, soft props (never humans or rigid props) |
| `ghost_trail` | `copies` (3), `lag_s` (0.12), `alphas` ([0.55, 0.32, 0.15]), `color` (Deep Teal) | house device: speed and trajectory |
| `path_follow_ease` | `curve` (object name), `easing` ("EASE_IN_OUT"), `follow` (true) | flights, orbits, cells in vessels, camera-like object moves |
| `breathing_idle` | `period_s` (4.0), `amount` (0.015) | idle characters, sleeping creatures |
| `look_at_switch` | `targets` ([[t_s, target], …]), `turn_s` (0.25) | heads and eyes switching attention |

### 2.1 `ballistic_fall`

z(t) = z₀ + v₀t − ½gt². Landing when z = ground: t_land = (v₀ + √(v₀² + 2gd)) / g, with d = z₀ − ground.

- **Approach:** bake one key per frame on `location[2]`, interpolation `LINEAR`, plus a final key at ground. Per-frame baking gives an exact parabola with no Bezier overshoot.
- `time_scale` < 1 = slow motion (screen duration = t_land / time_scale). **Write it in the track notes.**
- g values: Earth 9.81 · Moon 1.62 · Mars 3.71 · Jupiter 24.79 (1-bar level; no surface).
- Example: 1.6 m drop → Earth 0.571 s, Moon 1.405 s (self-test values).
- Horizontal throw: add x(t) = x₀ + vₓt on `location[0]` with the same per-frame loop.
- No drag. For objects where air matters (feathers, people falling more than a few metres on Earth), use `flutter_fall` or a drag model: v_t = √(2mg / (ρC_dA)).

### 2.2 `flutter_fall`

Linear-drag descent with a pendulum sway:
- τ = v_t/g; z(t) = z₀ − v_t·(t − τ(1 − e^(−t/τ)))
- x(t) = x₀ + A·sin(2πft); tilt(t) = θ·cos(2πft) on rotation Y (the object tilts into the swing)
- Sway and tilt stop when it lands.
- Typical values: feather v_t 0.3–0.8 m/s, f 0.6–1.2 Hz; paper v_t 1–2 m/s; leaf v_t 1–3 m/s.
- **Approach:** per-frame keys on `location` (X, Z) and `rotation_euler[1]`, `LINEAR`.

### 2.3 `float_bob`

z(t) = z₀ + A·sin(2πt/P). Key one period with Bezier (0, +A, 0, −A, 0 at quarter periods), then add a `CYCLES` modifier (`mode_after = 'REPEAT'`) restricted to the track window. For zero-g, add a tiny `spin` (0.02–0.05 turns/s) on another axis.

### 2.4 `spin`

Two `LINEAR` keys for one full turn plus `CYCLES` with `mode_after = 'REPEAT_OFFSET'`, restricted to the window. Real planetary spin is invisible over seconds, so any visible planet spin is **dramatic licence** and goes in the notes.

### 2.5 `shake`

`NOISE` modifier per axis: `strength` = amplitude (metres or radians), `scale = fps / frequency_hz` (the noise period in frames), `phase` offset per axis to decorrelate, `use_restricted_range` with `blend_in`/`blend_out` = `blend_s × fps` for a smooth start and end. The channel needs one key so the F-curve exists. Camera shake belongs to the cinematography-director (`shots.json → movement.shake`); this recipe is for objects and characters.

### 2.6 `squash_bounce`

- Apex after each bounce: hₙ₊₁ = e²·hₙ (e = restitution). Air time per hop = 2√(2h/g).
- On each contact: 1 frame before at scale 1, the contact frame at sz = squash scaled by bounce energy, sx = sy = 1/√sz (volume preserved), recovered 2 frames later.
- Only for soft or cartoony objects. Rigid props get a hard contact plus a tiny rebound (3–5 frames) and settle.

### 2.7 `ghost_trail` (house device)

N copies of the object, each baked from the original's F-curves evaluated at `frame − k·lag` (`fcurve.evaluate`). Material: Deep Teal emission mixed with Transparent at alpha [0.55, 0.32, 0.15], `surface_render_method = 'BLENDED'`. Copies share the mesh data copy, not the original's materials. Use it to compare two motions side by side (e.g. two identical trails proving equal fall rates).

### 2.8 `path_follow_ease`

A `FOLLOW_PATH` constraint with `use_fixed_location = True`. Key `offset_factor` 0 → 1 with Bezier `EASE_IN_OUT`. For constant speed (orbits), use `LINEAR` interpolation and a cyclic curve plus `CYCLES`. Forward axis `FORWARD_Y`, up `UP_Z` by default. Set `use_curve_follow` for banking.

### 2.9 `breathing_idle`

- Rigged: rotate the chest/spine bone ±1.5° on X, period 3.5–5 s, with Bezier keys plus `CYCLES`.
- Unrigged or primitive: scale Z 1.0 ↔ 1.015.
- Layer it under Mixamo idles only if the clip has no breathing already.

### 2.10 `look_at_switch`

A `DAMPED_TRACK` constraint on the head (or a pose bone) targeting an empty `<head>__look`. The empty jumps between target points, easing over `turn_s` (0.2–0.35 s) with `EASE_IN_OUT`. Eyes lead by 2–3 frames when the eyes are rigged. Add a blink on long turns (> 60°).

## 3. Physics (simulated, not procedural)

| Kind (`physics.kind`) | Use | Notes |
|---|---|---|
| `rigid_body` | tumbling debris, collapsing stacks | Types `ACTIVE` / `PASSIVE`; shapes `BOX`, `SPHERE`, `CAPSULE`, `CYLINDER`, `CONE`, `CONVEX_HULL`, `MESH`, `COMPOUND` (verified). Set the world gravity for the setting (`scene.gravity` z = −g). **Always bake** before rendering |
| `particles` | dust, sparks, air flow, marine snow | Particle settings type `EMITTER`. Vacuum dust: no drag, gravity = setting g. Air flow: force-field wind + turbulence |
| `cloth` | flags, capes, sheets | Costly. Bake; prefer shape-key fakes for short shots |
| `soft_body` | jelly, organs (stylised) | rare |
| `fluid` | splashes | very costly on 24 GB; prefer stylised mesh splashes or particles |

Rules: set `bake: true` in the track. The build bakes to a cache inside `scenes/`. Unbaked simulations are a render-time failure risk (a resumed render recomputes them differently).

## 4. Choosing a method (the storyboard says what, you choose how)

| Need | Method |
|---|---|
| Physically defined motion (fall, orbit, projectile) | `procedural` (exact maths) |
| Human body language (walk, react, gesture) | `mixamo_clip` (+ additive keyframe fixes) |
| Specific posed action not in Mixamo (holding two objects up) | `keyframes` on IK controls or bones |
| Faces | `shape_key` tracks |
| Many small objects colliding | `physics` (rigid_body / particles), baked |
| Following a route | `path_follow` or `path_follow_ease` |
| Something held in a hand | `constraint` (`CHILD_OF` to the hand bone; key influence to release) |

Releasing a held object: key the `CHILD_OF` influence 1 → 0 on the release frame. Apply the visual transform first so the object doesn't jump. Then start its fall recipe on the same frame.
