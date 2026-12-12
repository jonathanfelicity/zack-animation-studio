# VFX recipes

Each recipe is a named technique that `plans/vfx.json → effects[].recipe` can reference. Recipes marked **tested** have a working function in `scripts/vfx_recipes_sample.py`. Its self-test passed headless on Blender 5.2.2 LTS (2026-12-12, 9/9 checks plus one EEVEE frame). Recipes marked **documented** list node and property identifiers confirmed to exist in 5.2.2 with a probe script, but the full recipe has not been built or rendered yet: test before first production use.

Cost ratings are **estimates** until Phase 5 measures them on the M5 (`params.measured_frame_s`).

## Cost table (M5, 10-core GPU, 24 GB, 1080 × 1920)

| Rating | Meaning | Typical techniques |
|---|---|---|
| `low` | < 10 % extra frame time, < 200 MB | shaders, keyed mesh/curve animation, simple GN instances (< 5k), compositor glare |
| `medium` | 10–50 % extra, or 200 MB–2 GB | GN with 5k–100k instances, transparent overdraw (many BLENDED layers), boolean on dense meshes, EEVEE volumes at low resolution |
| `high` | > 50 % extra, a bake, or Cycles | fluid/smoke simulations, high-resolution volumes, rigid-body fracture, Cycles-only caustics |

Rules: every `medium` or `high` effect has a `fallback`. More than one `high` in a short needs the production manager's agreement.

## Blender 5.2 API notes that apply to every recipe

- Transparency: `material.surface_render_method = "BLENDED"` (sorted, soft) or `"DITHERED"` (default, cheaper, noisy at low samples). The old `blend_method` still exists but is legacy.
- New materials already have a node tree. `Material.use_nodes` warns that it will be removed in 6.0, so only set it when `node_tree is None`.
- F-curves: `Action.fcurves` is gone. Use `bpy_extras.anim_utils.action_get_channelbag_for_slot(action, slot).fcurves`.
- Bloom: the EEVEE scene bloom settings are gone. Use emission plus a compositor `CompositorNodeGlare` in `scene.compositing_node_group`, a `CompositorNodeTree` that ends in a `NodeGroupOutput`; `CompositorNodeComposite` no longer exists. Glare's `Type` is a **menu input socket** (`NodeSocketMenu`), not a node property. Confirm its item names with a probe or `mcp__blender__search_api_docs` before scripting it.
- Noise: there is no Musgrave node. Use `ShaderNodeTexNoise` with `noise_type` in `FBM`, `MULTIFRACTAL`, `RIDGED_MULTIFRACTAL`, `HYBRID_MULTIFRACTAL` or `HETERO_TERRAIN`.
- Boolean solvers are `EXACT`, `MANIFOLD` and `FLOAT` (the old "Fast"). `material_mode` is `INDEX` or `TRANSFER`.
- Geometry Nodes scene time: `GeometryNodeInputSceneTime` outputs `Seconds` and `Frame`. Effects that are pure functions of these need no bake and render the same in every process.
- Legacy particles still exist (`bpy.data.particles`, `drag_factor`, `effector_weights.gravity`, `render_type = "OBJECT"`), and so does the `EXPLODE` modifier. Prefer GN for new work.
- Naming: FX objects are `<scene>__fx__<name>` in the `FX` collection. House devices use fixed names (`sNN__fx__cutaway_plane`, `sNN__fx__measure_line`, `sNN__fx__<subject>_ghost1..3`, `sNN__fx__time_ticker`).

---

## House signature devices (`config/house-style.md` §6)

### ghost_trail: **tested**
- **What:** three fading after-images of a moving subject at fixed time lags (speed and trajectory).
- **Method:** `mesh_animation`. Linked duplicates of the subject's mesh with an object-linked, transparent, emissive Bone material (alpha 0.45 → 0.15). Per-frame keys are baked from the subject's evaluated world matrix k × `interval_frames` earlier. `hide_render` is keyed CONSTANT outside the window.
- **Params:** `copies` (3), `interval_frames` (6 at 30 fps), `color`, `base_alpha`.
- **API:** `bpy.data.objects.new(name, target.data)`, `material_slots[i].link = "OBJECT"`, `keyframe_insert("location"|"rotation_euler"|"scale"|"hide_render", frame=…)`.
- **Cost:** low (one draw per copy; BLENDED overdraw is small).
- **Fallback:** a single motion-trail curve (`motion_trail`), or `DITHERED` instead of `BLENDED`.
- **Pitfalls:** do not use the house ghost for a deforming character, since linked mesh copies do not carry the pose. For characters, use 3 baked evaluated-mesh copies or the motion trail.

### measure_line: **tested**
- **What:** a Signal Yellow dimension line that draws itself between two points, with end ticks; the value label appears when it arrives.
- **Method:** `mesh_animation`. A POLY curve with `bevel_depth`, `bevel_factor_mapping_end = "SPLINE"`, and `bevel_factor_end` keyed 0 → 1 over `draw_s` (SINE, EASE_OUT). End ticks are child curves whose visibility is keyed.
- **Params:** `a`, `b` (world coordinates), `draw_s` (0.6), `thickness` (0.006 m at human scale; scale with the shot), `tick_length`.
- **Label:** a `FONT` curve (`bpy.data.curves.new(n, "FONT").body`) using the registered caption font. It appears at `start_s + draw_s`. If the font is not registered yet, the scene pass leaves the label out and logs a warning; it never falls back to a system font.
- **Cost:** low. **Fallback:** a static line with a fade-in.

### cutaway_plane: **tested**
- **What:** a glowing Deep Teal plane sweeps through an object and removes everything on one side, revealing the inside.
- **Method:** `boolean_clip`. A Boolean `DIFFERENCE` modifier on the target, with a hidden wire-display cutter box that moves with the visible plane. `material_mode = "TRANSFER"` gives the cut faces the cutter's material (a Coral cap by default), so the inside reads.
- **Params:** `axis` (`X`/`Y`/`Z`), `sweep_s` (1.0), `solver` (`EXACT` default; `MANIFOLD` is faster on clean manifold meshes), `cap_color`, `plane_color`.
- **Interior:** the boolean shows a cap, not organs or layers. For real interior structure, model the interior as separate nested meshes (each with its own Cutaway modifier pointing at the same cutter), so the sweep reveals the layers.
- **Cost:** low on < 50k faces, medium on dense meshes (EXACT re-solves every frame while the cutter moves). **Fallback:** a shader clip (below), or `MANIFOLD`.

### cross_section: **documented** (the shader variant of the cutaway)
- **Method:** `shader`. In the target's material, compute `dot(Position − plane_point, plane_normal)` (Geometry → Position, Vector Math DOT_PRODUCT) and feed `step(0, d)` into a Mix Shader between the surface and a `ShaderNodeBsdfTransparent`. Set `surface_render_method = "DITHERED"` and turn on backface display of the inside (separate interior meshes with their own material).
- **Pros/cons:** no topology change and constant cost, but there is no solid cap, so the inside must be modelled. **Cost:** low. **Fallback:** cutaway_plane.

### scale_ladder: **documented**
- **What:** one continuous zoom through 3–5 nested scales, each with a size label.
- **Method:** `mesh_animation` plus camera. Nested objects are scaled by powers of ten in the same scene. Camera `location` and `lens` are keyed on an exponential curve so the move feels constant across scales (keyframe in log space: interpolate `log(distance)` linearly). Labels are FONT curves (registered font) that fade in as each scale passes.
- **Owner split:** the camera move belongs to cinematography-director (`scale_transition` shot); this recipe supplies the nested set and the labels.
- **Pitfalls:** clipping range. Set `camera.data.clip_start/clip_end` per segment (key them), or split the move into hidden cuts at scale boundaries.
- **Cost:** low–medium. **Fallback:** a hard cut between scales with a label card.

### time_ticker: **documented**
- **What:** a minimal corner counter (`T+00:12`) that advances with on-screen story time.
- **Method:** `geometry_nodes`. Scene time Seconds → Math (map to story time, e.g. × 60 when one screen second is one minute) → `FunctionNodeValueToString` (Decimals 0) → `GeometryNodeStringToCurves` (Font = registered caption font) → `GeometryNodeFillCurve` → Set Material (Bone emission). It is parented to the camera at the top-left safe position (about x 0.06, y 0.12 of frame, from cinematography `vertical-composition.md`). Deterministic, with no frame handlers.
- **Zero padding:** build minutes and seconds separately with `Padding` on Value to String, then join strings with `GeometryNodeStringJoin` (verify the node name before use).
- **Cost:** low. **Fallback:** keyed visibility of pre-made text objects, one per second.

---

## Physical effects

### air_streaks: **tested**
- **What:** thin streaks flowing past a subject to show air resistance or wind.
- **Method:** `geometry_nodes` (no bake). Points node with Count, then a Position of random x/y in the radius and `z = (fract(rand + time·speed/height) − 0.5)·height`. Instance thin cylinders on the points, realise them, and set a BLENDED Bone emission material. The emitter is parented to the subject.
- **Params:** `count` (40), `radius`, `height`, `speed`, `streak_length`, `direction` (`+Z`/`-Z`), `seed`.
- **Cost:** low. **Fallback:** fewer streaks, or `DITHERED`.

### regolith_puff (Moon dust): **documented**
- **What:** a dust puff on impact in vacuum. Particles fly on ballistic arcs and fall back. No billowing and no lingering cloud: that is the honest-physics point.
- **Preferred method:** `geometry_nodes`, deterministic. Ico-sphere instances on N points with seeded random launch velocity v (cone, 0.5–2 m/s). Position `p0 + v·t + ½·g·t²` with `g = (0, 0, −1.62)` m/s² (Moon). Clamp `z ≥ ground` and hide points that have landed (Compare node, Delete Geometry). Here `t = SceneTime.Seconds − impact_s`, with points hidden while t < 0.
- **Alternative:** a legacy particle system: `physics_type = "NEWTON"`, `effector_weights.gravity = 0.165` (Moon/Earth gravity ratio), `drag_factor = 0`, `normal_factor` for launch speed, `render_type = "OBJECT"`. This needs a cache bake for the final render, so prefer GN.
- **Cost:** medium (300–2000 instances). **Fallback:** pre-rendered card sprites (`card_sprites`).

### dust / smoke (in air): **documented**
- **Method:** `volume_shader` on a cube domain (`ShaderNodeVolumePrincipled`, Density driven by a noise texture whose W is keyed over time). Or `card_sprites`: camera-facing planes with a soft noise alpha. Use real fluid simulation only for a hero shot (high cost, needs a bake).
- **Cost:** medium (volume) or low (cards). **Fallback:** cards.

### sparks: **documented**
- **Method:** GN ballistic points like regolith_puff, with Earth gravity, short lifetimes, emissive Signal Yellow → Coral by age, and stretched instances along velocity. Use compositor glare for the glow.
- **Cost:** low–medium. **Fallback:** fewer sparks without glare.

### impact / shockwave: **documented**
- **Method:** `mesh_animation`. A thin torus or ring (`GeometryNodeMeshCircle` → Curve to Mesh, or a torus primitive) scaled 0 → R over 0.3–0.6 s, ease-out, with a BLENDED emission whose alpha fades with scale. Add a 2–4 frame camera shake (cinematography) and a hit sound (sound-designer) on the same frame.
- **Cost:** low. **Fallback:** a flash frame (one bright emission frame).

### explosion / fire: **documented**
- **Method:** a stylised fireball from a noise-displaced ico-sphere with an emission colour ramp (Signal Yellow → Ember Orange → Graphite smoke), scale-keyed, plus card-sprite smoke. A Mantaflow fire simulation is `high` and needs approval.
- **Cost:** medium (stylised) or high (sim). **Fallback:** the stylised version without smoke cards.

### water / liquid: **documented**
- **Method:** for surfaces, a shader-animated plane (noise displacement keyed via W, glass or principled with transmission in EEVEE raytracing). For pours and splashes, Mantaflow liquid is `high`. Prefer a stylised GN blob path (metaball-like instances along a curve).
- **Cost:** low (surface) or high (simulation). **Fallback:** the surface only, with the splash suggested by sound and spray cards.

### deformation: **documented**
- **Method:** `mesh_animation` with shape keys (squash on impact, bulge under pressure), or GN `Set Position` driven by a keyed factor. Keep it to the volume-preserving squash and stretch already used in animation.
- **Cost:** low. **Fallback:** scale keys.

### heat_haze: **documented**
- **Method:** `compositor`. `CompositorNodeDisplace` on the render, with the Displacement input from a moving noise (a Cryptomatte or object-index mask limits it to the hot region). Keep the amplitude under 3 px at 1080 wide.
- **Cost:** low. **Fallback:** a subtle emissive shimmer card.

### glow: **documented**
- **Method:** emission (strength 2–8) plus `CompositorNodeGlare` in `scene.compositing_node_group`. The group output goes through `NodeGroupOutput`. Set Glare's menu-socket `Type` (verify the item names in 5.2 first), Threshold about 1.0, and Strength 0.3–0.6.
- **Cost:** low. **Fallback:** emission only.

### atmosphere_layer / rim_atmosphere: **tested**
- **What:** a planet's thin glowing atmosphere limb, which is where the air is.
- **Method:** `shader`. A shell sphere at radius × (1 + thickness), parented to the planet. Its BLENDED material mixes Transparent → Emission by `LayerWeight.Facing ^ falloff`; Facing is 0 toward the camera and 1 at the limb.
- **Params:** `color` (`#7FB8FF` for Earth), `thickness` (0.02 of the radius), `strength`, `falloff` (3).
- **Verified:** an early version used `(1 − Facing)` and rendered an opaque disc. The test render caught it.
- **Cost:** low. **Fallback:** emission ring card.

### xray / transparency: **documented**
- **Method:** `shader`. Outer surface: a Mix of Transparent and Emission by Layer Weight Fresnel (an edges-only glow, Deep Teal). Inner parts render normally. Key the outer opacity to fade between the skin view and the x-ray view.
- **Cost:** low (DITHERED) or medium (many BLENDED layers). **Fallback:** cutaway_plane.

### exploded_view: **documented**
- **Method:** `mesh_animation`. Model the parts as separate objects (or `GeometryNodeSplitToInstances` by a part attribute, then `GeometryNodeTranslateInstances` along `normalize(part_centre − object_centre) × offset × factor`). Key `factor` 0 → 1 with ease-in-out and stagger the parts by 2–3 frames. Label the parts with FONT curves.
- **Cost:** low. **Fallback:** cut to a still exploded state.

### scientific_vis: **documented**
- **Method:** case by case, as fields shown as GN instances (arrows on a grid oriented by a vector function), heat as an emission colour ramp on geometry, or flow as curve lines animated with `bevel_factor_start/end`. One quantity per visual. Add a legend label only if the narration does not name it.
- **Cost:** low–medium. **Fallback:** a single representative arrow or line.

### motion_trail: **documented**
- **Method:** a curve built from the subject's sampled positions (frame_set loop) with `bevel_factor_end` keyed to follow the subject. Use an emissive Bone colour that fades toward the tail (a colour ramp on the spline parameter).
- **Cost:** low. **Fallback:** ghost_trail.

## Adding a recipe

1. Name it (`snake_case`) and add a section here: what, method (one of the schema `method` values), params, API identifiers, cost and fallback.
2. Probe the identifiers in Blender 5.2 headless before writing them down.
3. Implement it in `scripts/vfx_recipes_sample.py` (Phase 5: `scripts/blender/vfx/`) with a self-test check, run the self-test, and mark the recipe **tested** with the date.
