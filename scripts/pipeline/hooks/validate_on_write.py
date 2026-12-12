#!/usr/bin/env python3
"""Claude Code PostToolUse hook (Write|Edit): validate the JSON file that was just written.

Reads the hook payload on stdin. For a .json file inside the studio it parses the file and,
when the path maps to a schema, validates it. Problems are returned to Claude as
{"decision": "block", "reason": ...}, which surfaces the errors so they get fixed at once.
Anything else (non-JSON, files outside the studio, unmapped paths that parse) passes silently.
Cross-document checks are not run here: they need the whole project and belong to
`studio.py validate <slug>`.
"""
from __future__ import annotations

import fnmatch
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))

MAX_ERRORS = 15

# Studio-level files: glob (relative to ROOT) -> schema
STATIC_MAP = [
    ("assets/registry.json", "asset_registry"),
    ("assets/characters/*/character.json", "character"),
    ("assets/environments/*/environment.json", "environment"),
    ("research/topic-backlog/backlog.json", "topic_backlog"),
    ("research/analyses/*.json", "reference_analysis"),
    ("analytics/videos/*.json", "analytics"),
    ("experiments/*/experiment.json", "experiment"),
    ("templates/stages/*.json", "<stem>"),
    ("templates/library/*.json", "<stem>"),
]


def schema_for(rel: str) -> str | None:
    from studio_core.project import doc_outputs

    for pattern, schema in STATIC_MAP:
        if fnmatch.fnmatch(rel, pattern):
            return Path(rel).stem if schema == "<stem>" else schema
    parts = Path(rel).parts
    # projects/<slug>/<doc> and templates/examples/<slug>/<doc>
    if len(parts) >= 3 and parts[0] == "projects":
        inner = Path(*parts[2:]).as_posix()
    elif len(parts) >= 4 and parts[:2] == ("templates", "examples"):
        inner = Path(*parts[3:]).as_posix()
    else:
        return None
    if inner == "project.json":
        return "project"
    if fnmatch.fnmatch(inner, "script/variants/*.json"):
        return "script"
    for out in doc_outputs().values():
        if out["path"] == inner:
            return out["schema"]
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    tool_input = payload.get("tool_input") or {}
    file_path = tool_input.get("file_path") or (payload.get("tool_response") or {}).get("filePath")
    if not file_path or not str(file_path).endswith(".json"):
        return 0
    path = Path(file_path).resolve()
    try:
        rel = path.relative_to(ROOT).as_posix()
    except ValueError:
        return 0
    if rel.startswith((".venv/", ".claude/", "node_modules/")) or not path.is_file():
        return 0

    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return block(f"{rel} is not valid JSON: {exc}")

    schema = schema_for(rel)
    if schema is None:
        return 0
    from studio_core import schemas

    if schema not in schemas.schema_names():
        return 0
    errors = schemas.validate(doc, schema)
    if not errors:
        return 0
    shown = "\n".join(f"  - {e}" for e in errors[:MAX_ERRORS])
    more = f"\n  ... and {len(errors) - MAX_ERRORS} more" if len(errors) > MAX_ERRORS else ""
    return block(f"{rel} fails schema '{schema}' ({len(errors)} error(s)):\n{shown}{more}\nFix the document, then run `uv run scripts/pipeline/studio.py validate <slug>` for cross-document checks.")


def block(reason: str) -> int:
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
