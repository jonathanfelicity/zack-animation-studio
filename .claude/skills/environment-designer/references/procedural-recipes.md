# Procedural Environment Recipes

Named recipes for `environment.json → build.recipe`. Each recipe is a deterministic function of its params plus `build.seed`: the same JSON always rebuilds the same world. Phase 4 implements each as `scripts/blender/environments/<recipe>.py` exposing `build(params: dict, seed: int) -> bpy.types.Collection`, returning the `ENV` collection. **None are implemented yet.**

All node and modifier identifiers below were verified on Blender 5.2.2 (headless, 2026-12-12) unless marked **(verify)**.

## Conventions for every recipe

- Units are metres. Ground at z = 0. The hero area is around the origin, and the camera usually looks along +Y (front = −Y).
- Objects are named `<scene>__env__<part>` (e.g. `s03__env__ground`) and placed in the `ENV` collection. Props go in `PROP`.
- Randomness only via `seed`: Python `random.Random(seed)`, the Noise or Voronoi `W` input, or the Distribute node `Seed` input.
- **Detail budget:** full detail within the hero radius, ¼ density at 2× radius, silhouette-only beyond. Background geometry is never subdivided at render.
- Instances stay instances. Never realise scatter for rendering.
- Materials are Principled BSDF with house colours from `config/house-style.md` (Diorama Realism: matte to satin, roughness 0.5–0.9).

## Verified building blocks

| Purpose | Identifier |
|---|---|
| Geometry nodes modifier | modifier type `NODES`; node tree type `GeometryNodeTree`; `node_group.interface` for sockets |
| Grid / sphere primitives | `GeometryNodeMeshGrid` (Size X, Size Y, Vertices X, Vertices Y), `GeometryNodeMeshIcoSphere` (Radius, Subdivisions), `GeometryNodeMeshUVSphere`, `GeometryNodeMeshCylinder` |
| Displace by noise | `GeometryNodeSetPosition` + `GeometryNodeInputPosition`/`GeometryNodeInputNormal` + `ShaderNodeTexNoise` + `ShaderNodeVectorMath` / `ShaderNodeMath` |
| Scatter | `GeometryNodeDistributePointsOnFaces` (inputs Distance Min, Density Max, Density, Density Factor, Seed; methods `RANDOM`, `POISSON`) → `GeometryNodeInstanceOnPoints` (Instance, Pick Instance, Rotation, Scale) + `FunctionNodeRandomValue` + `GeometryNodeCollectionInfo` |
| Noise texture | `ShaderNodeTexNoise`, `noise_type` ∈ `MULTIFRACTAL`, `RIDGED_MULTIFRACTAL`, `HYBRID_MULTIFRACTAL`, `FBM`, `HETERO_TERRAIN`; inputs Scale, Detail, Roughness, Lacunarity, Offset, Gain, Distortion. **No Musgrave node**: it was merged into Noise |
| Voronoi | `ShaderNodeTexVoronoi`, features `F1`, `F2`, `SMOOTH_F1`, `DISTANCE_TO_EDGE`, `N_SPHERE_RADIUS`; outputs Distance, Color, Position, W, Radius |
| Classic modifiers | `DISPLACE` (texture, strength, mid_level, texture_coords, direction), `SUBSURF`, `ARRAY`, `BOOLEAN`, `SOLIDIFY`, `BEVEL`, `WAVE`, `OCEAN`, `DECIMATE` |
| Legacy textures (Displace modifier) | `bpy.data.textures.new(name, type)` with `CLOUDS`, `VORONOI`, `MUSGRAVE`, `DISTORTED_NOISE`, `STUCCI` |

## Recipes

### 1. `studio_void`
Infinite seamless backdrop for abstract explainers, comparisons and Scale Ladder shots.
- Params: `color_floor` (#F2EDE4), `color_horizon` (#D9D2C7), `cyclorama_radius` 3.0, `size_m` 40.
- Build: a plane extruded up at the back with a large bevel (radius = `cyclorama_radius`) for a curved cyc, `SUBSURF` level 2, plus a matching gradient world. Shadow catcher not needed (the floor *is* the backdrop).
- Budget: < 20k tris.

### 2. `backyard_lawn`
Suburban garden lawn for everyday-scale experiments.
- Params: `lawn_size_m` 24, `grass_density` 400/m² hero, `grass_height_m` 0.06, `fence` true, `shrub_count` 8, `palette` (lawn #5E8C3A, fence #C9B79C), `seed`.
- Build: grid 24×24 m (Vertices 96×96) with gentle FBM displacement (Scale 0.15, amplitude 0.08 m). Grass = 3 low-poly blade-clump meshes instanced with Distribute (POISSON, Distance Min 0.03) **only within a 3 m hero radius**; beyond that, a grass-coloured noise shader with a bump. Fence = an `ARRAY` of picket meshes along a curve. Shrubs = displaced icospheres (Subdivisions 3) scattered at the edge.
- Budget: ≤ 150k instanced clumps; realised tris < 300k. Hero patch: where objects land (the impact spot gets a small divot shape).

### 3. `lunar_surface`
Airless rocky ground: regolith, craters, scattered rocks.
- Params: `size_m` 200, `crater_count` 25, `crater_radius_range` [0.5, 12], `rock_count` 400, `regolith_color` #8C8A86, `roughness` 0.95, `seed`.
- Build: grid 200×200 m (Vertices 256×256) → Set Position: z += FBM noise (Scale 0.02, Detail 6) × 0.6 m + crater field. Craters: for each of N random centres, add a bowl `-(1 - (d/r)²)·depth` inside r plus a raised rim `+rim·exp(-((d-r)/0.15r)²)`, computed in Python as a vertex-height pass on the grid, or in nodes with Voronoi `F1` distance → Map Range. Rocks = 4 rock meshes (displaced icospheres, Subdivisions 2, `CLOUDS` displace) instanced via Distribute (Density decays with distance from the hero area).
- Look: single hard sun (see lighting preset `space_hard_sun`), no atmosphere, sharp shadows, opposition-surge feel (high roughness, low specular).
- Budget: ground 130k tris; rocks instanced ≤ 2k; hero radius 6 m at full displacement.

### 4. `planet_sphere`
A planet or moon seen from space or in the sky (e.g. Earth over the lunar horizon).
- Params: `radius_m` (scale-faked; 50–500 for sky use), `kind` (earth, rocky, ice, lava), `atmosphere` true/false, `atmosphere_color` #6FB7FF, `rotation_deg_per_s` (dramatic licence; say so in notes), `seed`.
- Build: `GeometryNodeMeshUVSphere` (or a UV sphere primitive) with `SUBSURF` 2. Surface via a procedural shader: continents from Noise `HETERO_TERRAIN` thresholded by a ColorRamp, cloud layer on a 1.01× shell with Noise FBM alpha. Atmosphere: a 1.03× shell with a Layer Weight (Facing) → emission rim, alpha-blended (`surface_render_method = 'BLENDED'`).
- Never use photographic Earth textures with mission or agency credits unless registered with a licence. Procedural is the default.

### 5. `gas_giant_bands`
Jupiter-like banded planet: exterior views and "falling into" sequences.
- Params: `band_count` 14, `palette` [#D9B38C, #B5835A, #F0E3C8, #8E5B3E], `turbulence` 0.6, `storm` {lat: −22°, size: 0.12, color #B5523B}, `seed`.
- Build: sphere; shader uses Object-space Z → a Wave texture (Bands, along Z) distorted by Noise (Distortion = turbulence) → ColorRamp with the palette. Storm = elliptical Voronoi `SMOOTH_F1` mask with a swirl (rotate the vector by distance). For descent shots, swap to the `atmosphere` world volume (see `atmosphere-and-sky.md`) plus layered fog cards for cloud decks.
- Science note: the band colours and storm placement are stylised. Do not claim specific cloud chemistry on screen without the script's sourced claims.

### 6. `starfield_world`
Stable star background for any space scene.
- Params: `star_density` (Voronoi scale 600–1200), `brightness` 2.0, `milky_band` true, `band_tilt_deg` 30, `base_color` #1E2126 (Graphite, never pure black).
- Build: world shader. Texture Coordinate `Generated` → Voronoi F1 (3D) → Distance → Map Range (0→1, 0.015→0) → Power 3 → Emission. Add a Noise-masked brightness variation and a Gradient-masked Milky Way band. **Moving cameras:** stars < ~1.5 px shimmer. Use geometry stars instead: ~3k emissive icospheres (Subdivisions 1) instanced on a 900 m sphere.
- See `atmosphere-and-sky.md` §3.

### 7. `ocean_surface`
Open sea, from calm to stormy.
- Params: `size` 1, `spatial_size` 50, `resolution` 12, `wave_scale` 1.0, `choppiness` 1.0, `wind_velocity` 20 m/s, `use_foam` true, `time_speed` 1.0, `random_seed`.
- Build: plane + `OCEAN` modifier (verified properties: resolution, spatial_size, wave_scale, choppiness, wind_velocity, time, use_foam, random_seed, wave_alignment, depth, geometry_mode, size). Animate `time` linearly (driver `frame/fps*time_speed`). Water material: Principled with Transmission off in EEVEE for speed, dark teal base, roughness 0.05, plus a foam mask from the modifier's foam attribute **(verify the attribute name on 5.2)**.
- Budget: resolution 12 for preview, 15–18 for hero; watch memory at high resolution.

### 8. `desert_dunes`
Sand dunes for heat, survival and scale stories.
- Params: `size_m` 300, `dune_scale` 0.012, `ridge_sharpness` 0.7, `ripple` true, `sand_color` #D9B98A, `seed`.
- Build: grid → Set Position with Noise `RIDGED_MULTIFRACTAL` (Scale = dune_scale, Detail 3) × 12 m. Wind ripples as a shader bump: Wave texture, Bands, scale 40, distorted by Noise 2. A heat-haze option is done in the edit (not in Blender).
- Budget: 200×200 grid verts; hero radius 10 m gets a second, finer grid patch.

### 9. `city_block_simple`
Generic, brand-free city block for falls, scale and urban "what ifs".
- Params: `blocks_x` 3, `blocks_y` 3, `block_size_m` 60, `height_range_m` [12, 120], `window_style` (grid emission), `street_width_m` 14, `palette` (concrete #A7A39C, glass #3E5C6E), `seed`.
- Build: Python loop of boxes (no booleans) with a bevel width of 0.1 m. Window grid in the shader: Object coords → `fract` via Math → step mask → emission at night. Sidewalks and road as planes, cars as 2–3 box-proxy meshes instanced. **No real logos, signs or recognisable skylines.**
- Budget: < 100k tris total; window detail only in the shader.

### 10. `interior_room`
Generic room: kitchen, lab, classroom, bedroom.
- Params: `width_m` 5, `depth_m` 6, `height_m` 2.7, `wall_color` #E9E2D6, `floor` (wood, tile, concrete), `windows` 1–3, `furniture_set` (kitchen, lab, living), `seed`.
- Build: box with flipped normals and a `SOLIDIFY` modifier (thickness 0.15). Windows as boolean cut-outs (`BOOLEAN`) with an emissive or sky-lit outside. Furniture from simple parametric meshes (tables = box + 4 cylinders). Use the lighting preset `interior_soft` with an area light at each window.
- Budget: < 80k tris. Detail on the one surface the action happens on.

### 11. `body_interior_tunnel`
Inside the body: vessels, airways, gut (stylised, never gory).
- Params: `radius_m` 1.5, `length_m` 40, `wall_color` #E8735A (Coral), `vein_pattern` true, `flow_particles` (cells) 300, `curve_seed`.
- Build: a Bezier path → curve-to-mesh with a circle profile (`GeometryNodeCurvePrimitiveLine`/curve objects + `GeometryNodeCurveToMesh`), Noise-displaced walls (Scale 0.8, 0.08 m), a Voronoi `DISTANCE_TO_EDGE` vein pattern on emission (soft glow), and subsurface-like softness via Layer Weight. Cells = flattened discs instanced along the curve with `path_follow` motion (see the animation recipes).
- Lighting preset `body_interior_glow`. Mild volume fog only if the tunnel is short.

### 12. `underwater_volume`
Underwater scenes: shallow reef to deep sea.
- Params: `depth_m` (affects colour), `visibility_m` 25, `water_color` #0F6E78 (Deep Teal), `caustics` (fake), `particles` (marine snow) 2000, `seed`.
- Build: a local volume cube over the play area with Principled Volume (Density ≈ 3/visibility_m → 0.12, Color = water colour, Anisotropy 0.6) **or**, cheaper, a mist pass plus coloured fog cards. Fake caustics: a spot light with a Voronoi-textured gobo, animated by the `W` input. Sea floor: `desert_dunes` with a small scale. Surface seen from below: an `ocean_surface` plane with refraction off and an emission gradient.
- Budget: volume = the main render cost. Prefer `fog_cards` for previews.

## Choosing a recipe

1. Match the storyboard `environment.description` to a recipe. Extend params rather than inventing a new recipe.
2. If no recipe fits, add one here (name, params, build, budget) **before** writing the Phase 4 script, and list it in the environment brief.
3. If the environment needs a real-world landmark, refuse the landmark. Build a generic equivalent and say so in the storyboard notes.
