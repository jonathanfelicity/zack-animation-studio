# Atmosphere and Sky

How environments get depth, sky and air, and what each technique costs on this machine (Apple M5, 10-core GPU, 24 GB unified memory, EEVEE on Metal). Identifiers verified on Blender 5.2.2 unless marked **(verify)**.

## 1. World types (`environment.json → world.type`)

| `world.type` | Use for | Build |
|---|---|---|
| `sky_texture` | Earth daylight, sunsets, planet surfaces with air | `ShaderNodeTexSky` → Background |
| `gradient` | Stylised skies, studio looks, alien skies | Generated coords → Separate XYZ (Z) → Map Range → ColorRamp → Background |
| `starfield` | Space, Moon, night sky with no air | procedural stars (§3) |
| `solid` | `studio_void`, abstract explainers | Background colour |
| `hdri` | Only with a registered, licence-cleared HDRI (e.g. Poly Haven, CC0) without recognisable landmarks | Environment Texture → Background |

### Sky Texture in Blender 5.2

The node's `sky_type` values changed. Verified: `SINGLE_SCATTERING`, `MULTIPLE_SCATTERING`, `PREETHAM`, `HOSEK_WILKIE`. (Older docs say `NISHITA`; it no longer exists in 5.2.) Properties: `sun_disc`, `sun_size`, `sun_intensity`, `sun_elevation`, `sun_rotation`, `altitude`, `air_density`, `aerosol_density`, `ozone_density`, `sun_direction`, `turbidity`, `ground_albedo`.

| Look | sky_type | sun_elevation | air / aerosol | Notes |
|---|---|---|---|---|
| Clear midday | `MULTIPLE_SCATTERING` | 45–60° | 1.0 / 1.0 | default daylight |
| Golden hour | `MULTIPLE_SCATTERING` | 3–8° | 1.0 / 1.5 | warm key, long shadows |
| Hazy, polluted | `MULTIPLE_SCATTERING` | 30° | 1.0 / 3–5 | flatter, warmer |
| High altitude | `MULTIPLE_SCATTERING` | any | `altitude` 10–30 km | darker blue zenith |

Pair the sky with a Sun light aligned to `sun_rotation` and `sun_elevation` (the sky texture lights the world but does not cast sharp shadows in EEVEE). Sun light properties verified: `angle`, `energy`, `color`, `volume_factor`, `use_shadow`.

### Camera-only background trick

Use the Light Path `Is Camera Ray` output (verified) to show one colour to the camera and use another for lighting. Example: a Graphite space background seen by the camera, but a dim cool fill for reflections. Mix two Background shaders by `Is Camera Ray`.

## 2. Gradient skies

```
Texture Coordinate.Generated → Separate XYZ.Z (−1 down … +1 up)
→ Map Range (From −0.1…0.7 → To 0…1)
→ ColorRamp (horizon colour → zenith colour) → Background (Strength 1.0)
```

House gradients:

| Name | Horizon | Zenith | Use |
|---|---|---|---|
| `day_soft` | `#D6E6EE` | `#5C9BC2` | stylised daylight |
| `dusk_ember` | `#FFB27A` | `#2C3A5A` | warm drama |
| `alien_teal` | `#9FD9D0` | `#0F6E78` | other worlds |
| `void_bone` | `#F2EDE4` | `#D9D2C7` | studio_void |

## 3. Starfields

Two methods. Choose by camera motion:

| Method | When | Build | Cost |
|---|---|---|---|
| Shader stars | locked-off or slow cameras | world: Generated → Voronoi F1 (3D, Scale 600–1200) → Distance → Map Range (0→1, 0.015→0) → Math Power 3 → × brightness → Emission; multiply by a Noise mask for variety | ~free |
| Geometry stars | moving or rotating cameras (prevents shimmer) | 2–4k icospheres (Subdivisions 1, emissive Bone to pale blue) instanced on a 900 m sphere via Distribute (POISSON). Size so a star is ≥ 1.5 px at final resolution | small |

Rules: the space background is Graphite `#1E2126`, never pure black. Don't make stars visible in shots where the sun-lit surface is in frame and exposed correctly; real cameras can't see them. Allow a handful for the house look, but keep them dim.

## 4. Atmospheric depth: four techniques

`environment.json → atmosphere.type`:

| Type | What | EEVEE cost | Use |
|---|---|---|---|
| `none` | nothing | 0 | space, Moon, vacuum, studio |
| `mist_pass` | compositor fog from the Mist pass | very low | **default** for any wide with air |
| `fog_cards` | alpha-gradient planes between depth layers | low | layered clouds, quick haze, underwater previews |
| `local_volume` | a box with Principled Volume around one area | medium–high | god rays through a window, smoke near the subject |
| `world_volume` | the World's Volume output fills everything | **highest** | thick atmospheres (gas-giant descent), deep underwater |

### 4.1 Mist pass (default)

- Enable: `view_layer.use_pass_mist = True` (verified). World mist settings (`world.mist_settings`): `start`, `depth`, `falloff` (`QUADRATIC`, `LINEAR`, `INVERSE_QUADRATIC`), `height`, `intensity`.
- Typical: start 5 m, depth 80–400 m (scene scale), falloff `QUADRATIC`.
- Composite: Mix(Image, fog colour, Fac = Mist) in the compositor. **Blender 5.x compositor API:** the scene property is `scene.compositing_node_group` (verified to exist on 5.2; the old `scene.node_tree` is gone). Exact node-group setup is a Phase 4 task **(verify on 5.2)**.
- Fog colour = horizon colour of the sky, slightly desaturated.

### 4.2 Fog cards

Large planes facing the camera, Emission + Transparent mixed by a vertical Gradient (soft top and bottom edges), `surface_render_method = 'BLENDED'` (verified values: `DITHERED`, `BLENDED`). Place 3–5 cards at increasing depth. Animate a slow X drift (0.05–0.2 m/s) so the air "lives". Cards must never intersect the ground in frame.

### 4.3 Volumes (local or world)

Principled Volume inputs verified: Color, Density, Anisotropy, Absorption Color, Emission Strength, Emission Color (plus attribute inputs).

| Medium | Density | Anisotropy | Colour |
|---|---|---|---|
| Light haze (world) | 0.002–0.01 | 0.3 | sky horizon colour |
| God-ray room (local) | 0.05–0.15 | 0.6–0.8 | warm white |
| Underwater (local) | ≈ 3 / visibility_m | 0.6 | Deep Teal |
| Gas-giant cloud deck | 0.05–0.4, animated by Noise | 0.2 | band palette |

Lights contribute to volumes through `light.volume_factor` (verified). Set it to 0 on fill lights you don't want scattering.

## 5. EEVEE volumetric cost on the M5

EEVEE renders volumes in froxels: screen tiles × depth samples. Verified settings and defaults on 5.2: `scene.eevee.volumetric_tile_size` (`1`, `2`, `4`, `8`, `16`; default `8`), `volumetric_samples` (default 64), `volumetric_start`, `volumetric_end` (default 100 m), `use_volumetric_shadows`, `volumetric_shadow_samples`, `volumetric_ray_depth`.

Froxel counts at 1080×1920:

| tile_size | Screen tiles | × 64 samples | Relative cost |
|---|---|---|---|
| 16 | 68 × 120 = 8,160 | 522k | 1× (preview preset) |
| 8 | 135 × 240 = 32,400 | 2.07M | ~4× (final preset) |
| 4 | 270 × 480 = 129,600 | 8.3M | ~16×: avoid |

Rules:
- Set `volumetric_end` to the real depth of the scene (e.g. 60 m indoors). Wasted depth spreads samples thin and causes banding.
- `use_volumetric_shadows` (god rays) roughly doubles the cost. Enable it only in shots that show rays.
- Volumes are where the scene's render time goes. Measure one frame at `eevee_final` before approving a volume-heavy environment, and record the frame time in `performance.notes`. Phase 4 adds measured numbers here.
- 4K renders: prefer mist or fog cards; budget volumes per shot.

## 6. Physical honesty

- **No air → no atmosphere:** Moon, space and vacuum scenes use `atmosphere.type: "none"`. No mist, no light shafts, hard shadow edges, and dust moves in clean ballistic arcs (no billowing).
- Underwater: colour shifts toward teal and loses red with depth. Visibility under 30 m reads correctly.
- Gas giants have no surface. Descent sequences show deepening cloud decks and increasing density/darkness, never a "ground".
- If the storyboard requests something physically wrong for drama, keep it only if the script flags it as dramatic licence.
