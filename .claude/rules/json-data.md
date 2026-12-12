---
paths:
  - "projects/**"
  - "templates/**"
  - "schemas/**"
  - "config/**"
  - "research/**"
  - "analytics/**"
  - "assets/**/*.json"
---

# JSON data rules

- JSON documents are the source of truth. `.blend` files, renders, mixes and videos are build artefacts that can be regenerated from them.
- Every stage document validates against `schemas/<name>.schema.json` (JSON Schema 2020-12). The output→schema map is `config/pipeline.json`. A PostToolUse hook validates each JSON write. After a stage's documents are written, also run `uv run scripts/pipeline/studio.py validate <slug> [--stage NAME]` for the cross-document checks, and fix errors before handoff.
- Never hand-edit `project.json`. Use `studio.py new|stage|approve|request-changes|log`.
- Every document has a `meta` header: `schema`, `version`, `project` (slug), `created_by` (skill), `updated_at` (ISO 8601 with Z). Increment `meta.revision` on substantive edits.
- **Scene-local time:** plans (shots, animation, vfx, sound, music) use seconds from the start of their scene. Only `plans/timeline.json` holds global frames, and `edit/captions.json` holds global seconds.
- **IDs:** scenes `s01`, sentences `s01.1`, beats `s01.b1`, shots `s01_sh01`, tracks `s01_t01`, effects `s01_fx01`, cues `sfx01/amb01/mus01`, captions `c001`, ledger claims `lc01`, hooks `h1`, topics `t0001`.
- **One script segment = one storyboard scene = one narration file = one render clip**, sharing the scene id. Every sentence gets a visual beat, and every beat moves something.
- Paths inside documents are relative (to the project folder, or to the studio root for `assets/`). No absolute paths, `~`, or `..`.
- Schema changes need: the schema edit, updated skeleton in `templates/stages/`, updated example in `templates/examples/demo-hammer-feather/`, cross-checks if relevant, and a passing `uv run python -m unittest discover -s tests`.
