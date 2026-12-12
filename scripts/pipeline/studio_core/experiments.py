"""Experiment registry: experiments/<EXP-NNNN>-<slug>/experiment.json (schema `experiment`).

One record per controlled test of a change against the current method. Records are written by
Claude Code, Hermes Agent or the user; approvals are recorded only from the user's words in chat.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from . import schemas
from .jsonio import load_json, now_iso, write_json_atomic
from .paths import ROOT, TEMPLATES_DIR, StudioError

EXPERIMENTS_DIR = ROOT / "experiments"
TEMPLATE = TEMPLATES_DIR / "library" / "experiment.json"
ID_RE = re.compile(r"^EXP-(\d{4})$")
OPEN_STATUSES = ("proposed", "running", "measured")
ERROR, WARNING = "error", "warning"


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:48].rstrip("-") or "experiment"


def records(root: Path | None = None) -> list[tuple[Path, Any]]:
    """(path, document) for every experiments/*/experiment.json, sorted by folder name.
    A file that is not valid JSON comes back with its StudioError as the document."""
    base = root or EXPERIMENTS_DIR
    out: list[tuple[Path, Any]] = []
    for path in sorted(base.glob("*/experiment.json")):
        try:
            out.append((path, load_json(path)))
        except StudioError as exc:
            out.append((path, exc))
    return out


def next_id(root: Path | None = None) -> str:
    base = root or EXPERIMENTS_DIR
    numbers = [int(m.group(1)) for p in base.glob("EXP-*") if (m := re.match(r"^EXP-(\d{4})", p.name))]
    return f"EXP-{(max(numbers) + 1) if numbers else 1:04d}"


def find(exp_id: str, root: Path | None = None) -> Path:
    if not ID_RE.match(exp_id):
        raise StudioError(f"'{exp_id}' is not an experiment id (EXP-NNNN)")
    hits = [p for p, _ in records(root) if p.parent.name == exp_id or p.parent.name.startswith(exp_id + "-")]
    if not hits:
        raise StudioError(f"No experiment {exp_id} under {root or EXPERIMENTS_DIR}")
    if len(hits) > 1:
        raise StudioError(f"{exp_id} is used by more than one folder: {', '.join(p.parent.name for p in hits)}")
    return hits[0]


def create(*, title: str, area: str, hypothesis: str, variable: str, existing: str, alternative: str,
           test_project: str = "none", created_by: str = "claude_code", root: Path | None = None) -> Path:
    base = root or EXPERIMENTS_DIR
    exp_id = next_id(base)
    doc = load_json(TEMPLATE)
    stamp = now_iso()
    doc["meta"].update({"created_by": "studio.py experiment new", "created_at": stamp, "updated_at": stamp, "revision": 1})
    doc.update({"id": exp_id, "title": title, "date": date.today().isoformat(), "area": area, "status": "proposed",
                "created_by": created_by, "hypothesis": hypothesis, "variable": variable,
                "existing_workflow": existing, "proposed_alternative": alternative, "test_project": test_project})
    errors = schemas.validate(doc, "experiment")
    if errors:
        raise StudioError("New experiment does not validate: " + "; ".join(errors))
    path = base / f"{exp_id}-{_slug(title)}" / "experiment.json"
    write_json_atomic(path, doc)
    return path


def decide(exp_id: str, decision: str, note: str, root: Path | None = None) -> Path:
    """Record the user's approval or rejection. Call only after an explicit answer from the user in chat."""
    if decision not in ("approved", "rejected"):
        raise StudioError("decision must be approved or rejected")
    if len(note.strip()) < 3:
        raise StudioError("--note must quote the user's words")
    path = find(exp_id, root)
    doc = load_json(path)
    if not doc["approval"].get("required", True):
        raise StudioError(f"{exp_id} does not need approval (approval.required is false)")
    doc["approval"] = {"required": True, "status": decision, "at": now_iso(), "note": note.strip()}
    doc["meta"]["updated_at"] = now_iso()
    doc["meta"]["revision"] = int(doc["meta"].get("revision", 1)) + 1
    errors = schemas.validate(doc, "experiment")
    if errors:
        raise StudioError(f"{exp_id} would not validate: " + "; ".join(errors))
    write_json_atomic(path, doc)
    return path


def check(root: Path | None = None, studio_root: Path = ROOT) -> list[tuple[str, str, str]]:
    """(level, file, message) for schema errors and cross-record checks."""
    problems: list[tuple[str, str, str]] = []
    seen: dict[str, str] = {}
    for path, doc in records(root):
        rel = f"{path.parent.name}/experiment.json"
        if isinstance(doc, StudioError):
            problems.append((ERROR, rel, str(doc)))
            continue
        for err in schemas.validate(doc, "experiment"):
            problems.append((ERROR, rel, err))
        exp_id = doc.get("id", "")
        if not path.parent.name.startswith(f"{exp_id}-") and path.parent.name != exp_id:
            problems.append((ERROR, rel, f"folder name does not start with its id {exp_id}"))
        if exp_id in seen:
            problems.append((ERROR, rel, f"id {exp_id} is also used by {seen[exp_id]}"))
        seen[exp_id] = rel
        for key in ("evidence", "related"):
            for p in doc.get(key, []) or []:
                if not (studio_root / p).exists():
                    problems.append((ERROR, rel, f"{key} path does not exist: {p}"))
        status = doc.get("status")
        rec = (doc.get("recommendation") or {}).get("decision")
        appr = doc.get("approval") or {}
        if status == "concluded":
            if not (doc.get("results") or "").strip():
                problems.append((ERROR, rel, "concluded without results"))
            if rec == "none_yet":
                problems.append((ERROR, rel, "concluded without a recommendation"))
        if status in ("measured", "concluded") and not doc.get("metrics") and all(
                (doc.get(k) or {}).get("basis") == "not_measured" for k in ("production_time", "render_time", "costs")):
            problems.append((WARNING, rel, f"status {status} but nothing is measured (no metrics, every comparison not_measured)"))
        if rec in ("adopt", "adopt_with_changes"):
            if int(doc.get("runs") or 0) < 2:
                problems.append((WARNING, rel, f"recommends {rec} after {doc.get('runs', 0)} run(s): repeat it on a comparable project before replacing a working workflow"))
            if appr.get("required") and appr.get("status") != "approved":
                problems.append((WARNING, rel, f"recommends {rec}: awaiting the user's approval ({appr.get('status')})"))
        if appr.get("status") == "approved" and status == "proposed":
            problems.append((WARNING, rel, "approved but never run (status proposed)"))
    return problems


def summary(root: Path | None = None) -> list[dict[str, Any]]:
    rows = []
    for path, doc in records(root):
        if isinstance(doc, StudioError):
            rows.append({"id": path.parent.name, "status": "unreadable", "title": str(doc), "path": str(path)})
            continue
        rows.append({"id": doc.get("id"), "title": doc.get("title"), "area": doc.get("area"), "status": doc.get("status"),
                     "date": doc.get("date"), "created_by": doc.get("created_by"), "runs": doc.get("runs"),
                     "recommendation": (doc.get("recommendation") or {}).get("decision"),
                     "approval": (doc.get("approval") or {}).get("status"), "updated_at": (doc.get("meta") or {}).get("updated_at"),
                     "open": doc.get("status") in OPEN_STATUSES, "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)})
    return rows
