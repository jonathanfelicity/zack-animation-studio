# 0003 — JSON config and the folder layout

**Status:** accepted (2026-12-12)

**Context.** The brief suggests YAML config (`studio.yaml`, `blender.yaml`, …) and a `studio/` package separate from `scripts/`. Inspection found **no PyYAML** in the project venv or in Blender 5.2's bundled Python. Blender scripts must read the same config as the CLI.

**Decision.**
- Config is JSON (`config/*.json`), readable by the stdlib in both Pythons with zero added dependencies. Human-facing prose config (house style) is Markdown.
- Domain code lives in `scripts/<domain>/` (pipeline, research, blender, audio, rendering, editing, captions, qc), with entry points and their library modules side by side. Blender imports its modules by path without installing a package into Blender's Python.
- Added top-level folders from the brief: `docs/`, `research/`, `analytics/`, `output/{previews,final,reports}`, `.claude/{agents,rules}`.

**Consequences.** JSON has no comments, so explanations go in `description` fields and in docs. If PyYAML is ever needed it must be installed into both Pythons, which this decision avoids.
