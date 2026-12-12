# Environment Library

Reusable environments maintained by the **environment-designer** skill. Productions reference them from `projects/<slug>/design/environments.json` by `library_id`, or define project-specific environments inline.

## Layout

```
assets/environments/<id>/
├── environment.json   # validates against schemas/environment.schema.json (include meta)
├── brief.md           # from .claude/skills/environment-designer/templates/environment-brief.md
├── <id>.blend         # only for library_blend / mixed builds
└── previews/          # wide + hero preview renders
```

Recipes (the code that builds an environment from params) live in `scripts/blender/environments/<recipe>.py` (planned for Phase 4) and are documented in `.claude/skills/environment-designer/references/procedural-recipes.md`.

## Rules

1. Validate on every edit: `uv run scripts/pipeline/studio.py validate-file assets/environments/<id>/environment.json --schema environment`.
2. Status lifecycle: `concept` → `recipe_ready` (builds headless from JSON) → `production_ready` (previews rendered, frame time and memory measured).
3. Any third-party file (HDRI, texture, model) is registered in `assets/registry.json` with its licence before use.
4. No real brands, signage, logos or recognisable landmarks.
5. Promote an inline project environment to the library when it's used twice or is clearly general (see `environment-library.md` §3).

## Current library

| Id | Recipe | Status | Notes |
|---|---|---|---|
| — | — | — | Library is empty. The example fixture defines `backyard-lawn` and `moon-surface` inline in `templates/examples/demo-hammer-feather/design/environments.json`; promote them once the recipes exist (Phase 4). |
