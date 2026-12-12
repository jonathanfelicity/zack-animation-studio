# Lighting Recipes — one rig per `lighting.schema` preset

Every preset name below is a valid `plans/lighting.json → scenes[].preset` value. The lighting build pass (`scripts/blender/lighting/presets.py`, Phase 5) creates the rig, then applies the scene's `lights[]` overrides by `role`.

**Status of the numbers:** starting values chosen from experience with Blender's physical light units and the AgX view transform. They are **not yet tuned on this machine**. Phase 5 renders a test still per preset and updates this file with measured adjustments. EEVEE (4.2+) and Cycles use the same light units, so start both engines with the same values. Cycles adds real bounce light, so interiors usually need fill reduced by ~30% (noted per recipe).

Units: SUN `energy` = irradiance (W/m²), `angle` = apparent disc size (degrees; softness). AREA / SPOT / POINT `energy` = watts; AREA `size` (m) and POINT/SPOT `shadow_soft_size` (radius, m) control softness. All identifiers verified on Blender 5.2.2: `energy`, `color`, `angle` (sun), `size`/`size_y`/`shape` (area), `spot_size`/`spot_blend` (spot), `shadow_soft_size`, `use_shadow`, `temperature`/`use_temperature`, `volume_factor`.

Placement is relative to the camera → subject axis: "camera-left 45°, up 35°" means rotate 45° left of the camera direction around the subject and raise 35° above the horizon. Distances are from the subject's centre.

## House light colours (tints derived from the palette in `config/house-style.md`)

| Tint | Hex | Use |
|---|---|---|
| Warm Key | `#FFD8B0` | key light: the house is always warm key / cool fill |
| Cool Fill | `#9FCFD4` | fill, bounce, earthshine (desaturated Deep Teal) |
| Rim White | `#FFF3E6` | rims and kickers |
| Space Sun | `#FFF6EA` | unfiltered sunlight in space |
| Moonlight | `#9FB8D9` | night key |
| Sodium Practical | `#FFB46B` | street lamps, warm practicals |
| Ember accent | `#FF6A2B` | danger shifts, alarms (accent only, never the main key) |
| Teal accent | `#0F6E78` | Cutaway Plane glow, science overlays |
| Coral | `#E8735A` | body-interior translucency |

Global rules:
- Key-to-fill ratio 3:1 to 4:1 (house). Danger beats go to 8:1 or no fill.
- Every hero subject gets a rim (house style §5). If the rim is invisible in preview, raise it, because a phone screen eats subtle rims.
- No pure black shadows: there is always a faint fill or world light (space included).
- Colour management: AgX with look `AgX - Punchy` (verified valid look name on 5.2), exposure 0. Fix brightness with lights, not exposure, except night scenes.

---

## 1. `house_three_point` — default clarity

**Mood:** friendly, clear, "let me show you". Theo explaining, objects being presented, neutral daylight.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| key | AREA | camera-left 45°, up 35°, 3 m | 500 W | Warm Key | size 1.5 m |
| fill | AREA | camera-right 30°, up 10°, 3.5 m | 120 W (Cycles 85 W) | Cool Fill | size 2 m |
| rim | AREA | behind subject, opposite the key, up 30°, 2.5 m | 350 W | Rim White | size 1 m |

World strength 0.3–0.5 (gradient or sky). **Outdoor variant** (backyard, street by day): replace the key with SUN `energy` 3.5, `angle` 3°, Warm Key, elevation 40°. Keep fill and rim as areas, and set world from a `MULTIPLE_SCATTERING` sky at 0.4–0.6.

## 2. `space_hard_sun` — vacuum, stark

**Mood:** hostile, awe, clinical truth. Moon surface, orbit, spacewalks. No air means hard shadows with knife edges.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| sun | SUN | camera-left 60–90°, low (10–25°) for long shadows | 7 W/m² | Space Sun | `angle` 0.53° (the real solar disc) |
| fill | AREA | opposite side, very large and weak (earthshine / regolith bounce) | 15–25 W | Cool Fill | size 6 m |
| rim | — | none needed when the sun is side or back; add AREA 200 W Rim White only if the subject merges with black space | | | |

World strength 0.02–0.05 (Graphite tint; stars are camera-visible emission handled by the environment world, and must not light the scene). Volumetrics off. Low sun elevations sell the lunar look; high noon flattens everything.

## 3. `planet_atmosphere` — skies, clouds, descents

**Mood:** scale and wonder, or dread when the light fades during a fall into an atmosphere.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| sun | SUN | backlight or 3/4 back, 15–40° up | 3–5 W/m² (distant planets: 1–2) | Space Sun → warmer at low elevation | `angle` 1–2° |
| fill | world | sky texture `MULTIPLE_SCATTERING` (5.2 enum) or gradient | world 0.6–1.2 | — | — |
| rim | AREA | behind subject toward the sun | 300 W | Rim White | 1.5 m |

Atmosphere: mist pass for distance (cheap) or a world/local volume when the camera flies through cloud (expensive; see render-presets.md volumetric settings). For "deeper = darker" descents, animate the sun energy and world strength down and shift fill toward the planet's palette over the scene (`animated_lighting`).

## 4. `interior_soft` — rooms, labs, kitchens

**Mood:** safe, domestic, intimate. Good for "you're at home and then…" setups.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| key | AREA (window) | at the window plane, camera-left or behind, 2 × 1.5 m (`shape` RECTANGLE) | 600 W (Cycles 450 W) | `#FFE7CC` | large |
| fill | AREA (bounce) | opposite wall, low | 80 W (Cycles 50 W) | Cool Fill | 3 m |
| practical | POINT | in lamps or fixtures | 20–60 W | Sodium Practical | `shadow_soft_size` 0.05 m |
| rim | AREA | behind subject | 200 W | Rim White | 1 m |

World 0.15–0.25. Cycles: enable the light tree (`cycles.use_light_tree`, verified) when there are many practicals.

## 5. `night_exterior` — streets, campsites, night sky

**Mood:** suspense, loneliness, danger lurking.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| key (moon) | SUN | high back-left, 45° | 0.4 W/m² | Moonlight | `angle` 0.5° |
| practical | SPOT / POINT | street lamps, torches; frame the subject in a pool of light | 400–800 W spot (`spot_size` 60°, `spot_blend` 0.4) | Sodium Practical | `shadow_soft_size` 0.1 m |
| rim | AREA | behind subject | 120 W | Cool Fill | 1 m |

World 0.03–0.06, dark blue-graphite gradient. Exposure +0.3 to +0.7 is allowed here. Night is the one place exposure is the right tool. Mist pass for depth layers.

## 6. `underwater` — oceans, pools, flooded rooms

**Mood:** calm and beautiful near the surface, ominous in the depths.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| sun | SUN | straight down, ±15° | 3 W/m² near the surface; animate down with depth | `#BFEFF0` | `angle` 5° (diffused by water) |
| fill | world / volume | world volume absorption tinted teal; scatter low | — | Teal accent `#0F6E78` tint | — |
| rim | AREA | from above-behind | 150 W | `#BFEFF0` | 2 m |

Caustics: fake them in materials (animated Voronoi multiplied into floor or subject emission) rather than relying on render caustics. Light node textures may not be supported by EEVEE; verify on 5.2 in Phase 5 before planning gobo caustics. Volumetrics are expensive: start with a mist-pass fake, and use a real volume only for god-ray hero shots.

## 7. `body_interior_glow` — inside the body, cells, organs

**Mood:** wonder, organic, slightly eerie. Pairs with the Cutaway Plane (teal emission) and macro lenses.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| key | POINT | near the camera ("headlamp"), slightly above | 60–150 W | `#FFE2D0` | `shadow_soft_size` 0.2 m |
| back glow | AREA | behind tissue walls, facing the camera, so translucency reads | 200–400 W | Coral | 2 m |
| accent | POINT/AREA | at the Cutaway Plane | 50 W | Teal accent | small |

World strength 0. Materials carry the look: subsurface on tissue, light haze (local volume, low density). Keep the frame warm, and let the teal accent be the only cool element.

## 8. `studio_void` — infinite graphite cyclorama

**Mood:** clean explainer: comparisons, Scale Ladder line-ups, diagrams, object turnarounds.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| key | AREA | camera-left 40°, up 45°, 3 m | 600 W | Warm Key | 2 m (softbox) |
| fill | AREA | camera-right, low | 150 W | Cool Fill | 2 m |
| rim | AREA | behind, both sides (×2) | 300 W each | Rim White | 1 m strip (`shape` RECTANGLE, size_y 0.2) |

World solid Graphite `#1E2126` at 0.2. A curved backdrop (cyclorama mesh) in Graphite with roughness 0.6 gives a soft horizon falloff. The background must never clip to white or crush to black.

## 9. `dramatic_silhouette` — climax, dread, awe

**Mood:** the moment before impact, the reveal of something huge, the final beat.

| Role | Type | Placement | Energy | Colour | Softness |
|---|---|---|---|---|---|
| back | SUN or AREA | directly behind the subject, toward the camera, slightly above | SUN 6 W/m² or AREA 1500 W | Rim White, or Ember accent for danger | small (hard edge) |
| rim kick | AREA | behind-side, both sides | 400 W | Rim White | 0.5 m |
| fill | none, or AREA 10–20 W | | | Cool Fill | |

World behind the subject is bright (gradient 1.2–2.0) **or** volumetric haze is lit from behind (god rays: expensive, so use a hero shot only). The subject must read as a clean shape. Check the silhouette in Workbench first.

---

## Animated lighting patterns (`animated_lighting`)

| Pattern | Keys | When |
|---|---|---|
| Danger shift | key colour Warm Key → Ember accent over 1–2 s; fill energy −50% | "and then it goes wrong" |
| Alarm pulse | accent energy sine 0 → 300 W at 1.5 Hz (NOISE or keyed cycle) | countdowns, warnings (Time Ticker beats) |
| Fade to dark | sun and world down 80% across the scene | sinking, falling into a planet, losing consciousness |
| Reveal flash | rim spike ×3 for 4 frames on the reveal word | Scale Ladder arrival, Cutaway Plane pass |
| Sunrise | sun elevation −5° → 15°, colour warmer → whiter | hopeful resolution |

## Picking a preset from the storyboard

| Storyboard `lighting.mood` keywords | Preset |
|---|---|
| friendly, clear, daylight, explaining | `house_three_point` |
| space, vacuum, moon, orbit, stark | `space_hard_sun` |
| sky, clouds, atmosphere, descent | `planet_atmosphere` |
| home, room, lab, cosy | `interior_soft` |
| night, dark street, campfire | `night_exterior` |
| ocean, underwater, deep | `underwater` |
| inside the body, cells, organ, microscopic | `body_interior_glow` |
| comparison, diagram, clean, product | `studio_void` |
| climax, dread, huge reveal, silhouette | `dramatic_silhouette` |
