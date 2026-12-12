# Environment Library

Conventions for reusable environments in `assets/environments/`, and how projects use them in `design/environments.json`.

## 1. Library entry layout

```
assets/environments/<id>/
├── environment.json        # definition; validates against schemas/environment.schema.json (with meta)
├── brief.md                # filled templates/environment-brief.md
├── <id>.blend              # optional: only for build.method = library_blend or mixed
└── previews/               # <id>_wide.png, <id>_hero.png (EEVEE preview renders)
```

The `<id>` is lowercase kebab case and equals `environment.json → id`. Recipes live in code (`scripts/blender/environments/<recipe>.py`, Phase 4); the library entry stores the **params and seed** that make it look a particular way.

## 2. Status lifecycle

| Status | Meaning | Exit criteria |
|---|---|---|
| `concept` | Brief and JSON definition only | Recipe exists and builds without errors from the JSON → `recipe_ready` |
| `recipe_ready` | Builds headless deterministically | Wide and hero previews rendered at `eevee_preview`; one frame measured at `eevee_final`; memory noted in `performance` → `production_ready` |
| `production_ready` | Safe for any production | — |

## 3. Project usage (`design/environments.json`)

Each storyboard `environment.ref` must appear once in `environments[]` with either:

- `library_id`: reuse `assets/environments/<library_id>/environment.json` as-is, optionally with `variants[]`, **or**
- `definition`: an inline, project-specific environment (same schema as library entries; `meta` optional).

Exactly one of the two (the schema enforces it). List every scene that uses it in `scenes[]`.

### Variants

A variant changes params without forking the environment:

```json
"variants": [
  { "name": "dusk", "changes": { "world.params.sun_elevation_deg": 6, "palette": ["#FFB27A", "#2C3A5A"] } },
  { "name": "after_impact", "changes": { "build.params.crater_count": 26, "props.add": ["impact_crater"] } }
]
```

Keys in `changes` use dotted paths into the definition (`build.params.*`, `world.params.*`, `atmosphere.*`). Storyboard scenes pick a variant via `environment.variant`. The Phase 3/4 build script applies changes as overrides. **(The override mechanism is planned, not implemented.)**

### When to promote an inline environment to the library

- It has been used in two productions, **or**
- it's a general setting likely to recur (backyard, lab, lunar surface, city block, ocean), **and**
- its recipe builds from params alone (no hand-placed one-offs).

Promote by copying the definition to `assets/environments/<id>/environment.json`, adding `meta`, rendering previews and updating the table in `assets/environments/README.md`.

## 4. Reuse before you build

Before creating anything, check:
1. The library table in `assets/environments/README.md`.
2. The recipe list in `procedural-recipes.md`. A new environment is usually an existing recipe with new params.
3. Previous projects' `design/environments.json` for inline definitions worth reusing.

## 5. Performance budget (24 GB unified memory)

Memory is shared by the CPU, the GPU, macOS and other apps. Plan for **≤ 12 GB for Blender during a render**, which leaves headroom for the OS, ffmpeg and the editor.

| Item | Budget per environment | Notes |
|---|---|---|
| Realised geometry | ≤ 1.5M tris (render-time, after modifiers) | Rough estimate: ~100–200 MB per 1M tris with normals and UVs |
| Instances | unlimited count, ≤ 20 unique instance meshes | keep scatter as instances |
| Textures | ≤ 6 × 4K or ≤ 20 × 2K image maps | 4K RGBA 8-bit ≈ 64 MB (+ mips ≈ 85 MB); 4K float ≈ 256 MB: avoid float textures except HDRIs |
| HDRI | ≤ 4K equirect | an 8K HDRI is ~0.5–1 GB in memory |
| Volumes | one local volume or one world volume per shot | see `atmosphere-and-sky.md` §5 for cost |
| Subdivision | render level ≤ 2 on hero meshes only | background objects 0 |
| Estimated memory | ≤ 4 GB for the environment | characters + FX + render buffers get the rest |

These figures are planning estimates. Phase 4 replaces them with measured values (peak memory per preset from the render runner) recorded in each library entry's `performance.est_memory_gb` and `performance.notes`.

Use `scene.render.use_simplify` with `simplify_subdivision_render` (verified) to cap subdivision globally for preview renders.

## 6. Art-direction consistency

- Palettes come from `config/house-style.md` §2 with environment-specific supporting colours listed in `palette`. A single saturated environment colour at most; the characters own the accents.
- Diorama Realism: real scale, simplified detail. Lose texture noise before losing shape clarity.
- Every wide shot has atmospheric depth (mist pass or fog cards) unless the place has no air.
- No real brands, readable signage, logos or recognisable landmarks. Generic equivalents only.
- Ground contact matters: objects that touch the ground get a contact shadow (the lighting artist checks) and, where it suits the story, a small interaction (dust, divot, ripple).

## 7. Licences for third-party environment assets

Allowed sources and how to register them in `assets/registry.json` (verify current terms when registering):

| Source | Typical licence | Notes |
|---|---|---|
| Poly Haven (HDRIs, textures, models) | CC0 | No attribution required; still register |
| ambientCG (textures, HDRIs) | CC0 | Register |
| Kenney (low-poly models) | CC0 | Register |
| Sketchfab | per model (CC-BY, CC-BY-NC, editorial, …) | Only commercially usable licences for monetized projects; attribution text into the registry |
| Blender demo files | varied (often CC-BY or CC0) | Check each file's licence |

Third-party assets are the exception; procedural is the default.
