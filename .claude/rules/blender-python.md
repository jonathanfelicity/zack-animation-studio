---
paths:
  - "scripts/blender/**"
  - "scripts/rendering/**"
  - ".claude/skills/blender-technical-artist/**"
  - ".claude/skills/lighting-rendering/**"
  - ".claude/skills/animation-director/**"
  - ".claude/skills/character-designer/**"
  - ".claude/skills/environment-designer/**"
  - ".claude/skills/visual-effects-artist/**"
  - ".claude/skills/cinematography-director/**"
---

# Blender Python rules (Blender 5.2.2 LTS, Python 3.13)

- Run builds headless and reproducibly: `/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python <script> -- <args>`. Use the Blender MCP for inspection and previews only. Never treat an MCP session as the build.
- Check the installed version's API before relying on version-specific features (`mcp__blender__search_api_docs` or the bundled RST docs). Known 5.x changes:
  - `Action.fcurves` is gone, use `bpy_extras.anim_utils.action_get_channelbag_for_slot`.
  - The Musgrave texture node is gone, use Noise with `noise_type`.
  - Sky Texture has no `NISHITA`.
  - EEVEE bloom, AO and motion-blur scene settings are removed (bloom is a compositor node).
  - The compositor tree lives at `scene.compositing_node_group`.
  - Engine ids are `BLENDER_EEVEE`, `CYCLES` and `BLENDER_WORKBENCH`.
  - AgX looks are named "AgX - Punchy" etc.
- `--factory-startup` resets preferences: set the fps (factory default 24, the studio uses 30), the Cycles device (`METAL`) and the colour management in the script every time.
- Naming: objects `<scene>__<role>__<name>`. Collections: ENV, CHAR, PROP, FX, CAM, LIGHT.
- Scripts read JSON plans and write `scenes/build_report.json`. They never invent timing: all timing comes from `plans/timeline.json` and scene-local plan seconds.
- Renders: PNG sequences with `use_overwrite = False` and `use_placeholder = True` so they can resume. After a crash, delete zero-byte placeholder frames before resuming.
- Mind 24 GB unified memory: instance repeated geometry, keep texture sizes modest, render per scene, and prefer EEVEE for previews.
- Exit codes: 0 = ok, 1 = recoverable failure (report written), 2 = bad arguments or missing input.
