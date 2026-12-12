# scripts/blender: Blender Python (runs inside Blender's bundled Python 3.13)

Nothing here is implemented yet. All of it is planned for **Phase 5 (Blender automation)** in the 9-phase plan (`docs/architecture/overview.md` §8), except the storyboard blocking renders, which are Phase 4. Modules are owned by the blender-technical-artist skill unless noted.

| Path | Phase | Purpose |
|---|---|---|
| `blocking.py` | 4 | Grey-box blocking renders for storyboard contact sheets (storyboard-director) |
| `build_scene.py` | 5 | Headless entry: `Blender -b --factory-startup --python scripts/blender/build_scene.py -- --project <slug> --scene sNN`. Rebuilds one scene from the JSON plans and writes `scenes/build_report.json` |
| `lib/` | 5 | Build passes: environment, characters, props, animation, vfx, camera, lighting, render_settings, validate |
| `inspect_scene.py` | 5 | Dump a .blend's contents as JSON for review/QC |
| `cameras/` | 5 | Camera rig library: dolly, orbit, crane, follow, push-in, handheld noise (cinematography-director) |
| `environments/<recipe>.py` | 5 | Procedural environment recipes (environment-designer) |
| `characters/` | 5 | Theo procedural build. Optional MPFB / Mixamo FBX import and normalisation (character-designer) |
| `animation/` | 5 | Procedural animation recipes (animation-director) |
| `vfx/` | 5 | Effect recipes: cutaway, ghost trail, measure line, particles, shockwaves (visual-effects-artist) |
| `lighting/presets.py` | 5 | Lighting presets (lighting-rendering) |

Rules: modular passes, idempotent rebuilds, no reliance on UI context, non-zero exit on failure, logging to stdout and the project log. Check the Blender 5.2 API before relying on version-specific features. See `.claude/rules/blender-python.md` and `.claude/skills/blender-technical-artist/references/bpy-conventions.md`.
