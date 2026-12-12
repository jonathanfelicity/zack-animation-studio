# Blender MCP — interactive inspection, not the build system

Status: **untested in Phase 1.** Blender was not running during inspection, so no MCP tool has been called yet. Phase 3 confirms each claim below and updates this file.

## What is installed

- **Blender Lab MCP extension** `mcp` v1.0.3 at `~/Library/Application Support/Blender/5.2/extensions/user_default/mcp` (manifest: "MCP server add-on for LLM interaction", min Blender 5.1, website blender.org/lab/mcp-server). It runs inside a **running, GUI Blender** with the extension enabled. How the server is started (auto on load, or a button in the add-on preferences or sidebar) is not verified yet. Check the extension's preferences panel in Phase 3 and document the exact steps here.
- Two MCP servers are configured in this Claude Code environment. Their tools are deferred: load schemas with `ToolSearch` (`select:<tool names>`) before calling.

## Tool families available in this session

### `mcp__blender__*` (Blender Lab server)

| Tool | Use it for |
|---|---|
| `get_objects_summary`, `get_object_detail_summary` | First look at a scene: what exists, transforms, modifiers, materials |
| `get_blendfile_summary_datablocks`, `…_missing_files`, `…_of_linked_libraries`, `…_path_info`, `…_usage_guess` | File health: missing textures, broken library paths, absolute paths |
| `…_for_cli` variants (e.g. `get_blendfile_summary_missing_files_for_cli`, `execute_blender_code_for_cli`) | Appear to operate on a `.blend` through a command-line Blender without the GUI. Unverified: test in Phase 3. If they work, they are the preferred way to inspect build artefacts. |
| `render_viewport_to_path`, `render_thumbnail_to_path` | Quick previews for review (`scenes/previews/sNN.png`) |
| `get_screenshot_of_window_as_image`, `get_screenshot_of_area_as_image`, `get_screenshot_of_window_as_json` | See exactly what the GUI shows when debugging |
| `jump_to_view3d_object_by_name`, `jump_to_tab_by_name`, `jump_to_tab_by_space_type`, `jump_to_view3d_object_data_by_name` | Point the GUI at something for the user |
| `search_api_docs`, `get_python_api_docs`, `search_manual_docs` | Confirm an identifier before writing it into a script (bundled RST docs) |
| `execute_blender_code` | **Last resort** (per the server's own instructions). Only for things no other tool covers. |

### `mcp__blendrelay__*` (BlendRelay server)

| Tool | Use it for |
|---|---|
| `inspect_scene`, `get_scene_info`, `get_object_info`, `inspect_blender_data` | Inspection |
| `capture_viewport`, `capture_focused_view` | Visual checks of framing, lighting and composition |
| `create_scene_checkpoint`, `list_scene_versions`, `restore_scene_version` | Safety net before any interactive change |
| `build_scene_batch`, `execute_blender_python`, `mesh_edit`, `validate_mesh_selection` | Interactive creation and fixes (prototype here, then port to scripts) |
| `search_assets`, `import_asset`, `list_cached_assets`, `get_asset_policy`, `asset_job` | Asset search and import. **Licence gate:** nothing imported may be used in a production until it is registered in `assets/registry.json` with a verified licence. Check `get_asset_policy` first. |
| `blendrelay_blender_sessions`, `blendrelay_get_capabilities` | Discover which Blender instance is connected |

The BlendRelay server's own guidance: preserve unrelated content, use stable operation IDs, and do not poll terminal work.

## MCP vs headless: decision rule

| Situation | Use |
|---|---|
| Building a scene that will be rendered | **Headless** `scripts/blender/build_scene.py` (reproducible, logged, validated) |
| Rendering frames for delivery | **Headless** `scripts/rendering/render_scene.py` |
| "Why does s03 look wrong?" | MCP: open `scenes/s03.blend`, inspect, screenshot |
| Lining up a camera or light by eye | MCP: adjust interactively, read back the final numbers, **write them into `plans/shots.json` / `plans/lighting.json`**, rebuild headless |
| Prototyping a new procedural recipe | MCP `execute_blender_python` / `build_scene_batch` to iterate, then move the code into `scripts/blender/environments/<recipe>.py` |
| Checking an identifier exists | MCP doc search, or a one-line headless `--python-expr` probe |
| Showing the user a preview | MCP viewport render or capture into `scenes/previews/` |

## Write-back rule (non-negotiable)

MCP sessions change the live scene and not the plans. Before a session ends:

1. List every change made (object, property, old → new).
2. Put each change where the build will reproduce it: a JSON plan value, a recipe parameter or a script edit.
3. Rebuild the scene headless and confirm the change survived (compare previews).
4. Note the session in `scenes/notes/sNN.md` (template: `templates/scene-build-notes.md`).

A render made from an interactively edited `.blend` that the plans cannot reproduce is a QC failure (`data` category).

## Safety

- Create a checkpoint (`create_scene_checkpoint`) before destructive changes.
- Never delete objects you did not create without asking the user.
- Respect existing naming (`<scene>__<role>__<name>`) and the collection layout.
- `execute_blender_code` runs arbitrary Python in the user's Blender. Keep it to the scene and never touch files outside the studio folder.

## Phase 3 verification checklist

- [ ] How to start the Blender Lab MCP server (exact UI steps), and whether it auto-starts.
- [ ] `get_objects_summary` on a built scene returns names in the house convention.
- [ ] `render_viewport_to_path` writes a PNG we can attach to the build report.
- [ ] Whether the `…_for_cli` tools work with Blender closed.
- [ ] BlendRelay `blendrelay_blender_sessions` sees the same instance.
- [ ] Update this file and the blender-technical-artist Tooling status table.
