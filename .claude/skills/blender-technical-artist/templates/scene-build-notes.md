# Scene build notes — <slug> / <sNN>

Save as `projects/<slug>/scenes/notes/<sNN>.md`. One file per scene. Append a dated entry for each rebuild or interactive session.

## Scene summary

| Field | Value |
|---|---|
| Scene | <sNN> — <storyboard title> |
| Local frames | 1–<N> (<duration_s> s @ <fps> fps) |
| Environment | <env ref> (<library_id or inline>), variant <variant> |
| Characters | <ref> (<wardrobe>), … |
| Props | <name>, … |
| Shots | <sNN_sh01> <start–end s>, … |
| Lighting preset | <preset> |
| Render preset | <preset> |
| Feasibility tier | <A_procedural / B_library_asset / C_custom_build> |

## Build log

### <YYYY-MM-DD HH:MM> — build #<n>

- Command: `Blender -b --factory-startup --python-exit-code 1 --python scripts/blender/build_scene.py -- --project <slug> --scene <sNN>`
- Exit code: <0/1/2>, duration <s>
- Plan hashes: storyboard <8 chars>, shots <…>, animation <…>, lighting <…>, cast <…>, environments <…>
- Passes: render_settings <ok> · environment <ok> · characters <ok> · props <ok> · animation <ok> · camera <ok> · lighting <ok> · validate <ok/warnings/failed>
- Missing: <none / list>
- Warnings: <list>
- Errors: <list>
- Preview: `scenes/previews/<sNN>.png`

## Deviations from the storyboard

| Storyboard said | Built instead | Why | Approved by |
|---|---|---|---|
| <e.g. feather tumbles> | <feather flutter with rotation noise> | <readability at 1080p> | <user / production-manager> |

## Interactive (MCP/GUI) sessions

| When | Tool(s) | Change made in the live scene | Written back to (plan/script) | Rebuilt and verified? |
|---|---|---|---|---|
| <date> | <capture_viewport, execute_blender_python> | <s03__cam__sh02 moved to (1.2, -3.4, 1.6)> | <plans/shots.json s03_sh02.start.position> | <yes, build #4> |

## Known issues / TODO

- [ ] <issue> — owner skill: <skill>
