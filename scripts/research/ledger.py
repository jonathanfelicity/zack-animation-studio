#!/usr/bin/env python3
"""Summarise a project's claim ledger and keep the studio source library.

    uv run scripts/research/ledger.py summary <slug|project dir> [--json] [--strict]
    uv run scripts/research/ledger.py add-sources <slug|project dir> [--link]

summary   counts by kind and confidence, and lists what needs attention: claims that still need
          verification, low-confidence or disputed claims, speculation, claims without sources,
          script claims with no ledger_id or a ledger_id that does not exist, and ledger claims the
          script does not use. --strict exits 1 when anything would block the script gate.
add-sources
          copies every source that has a URL into research/source-library/sources.json (a JSON list,
          one entry per URL, ids src0001…). --link also writes the ids into claims.json
          source_library_ids. Sources without a URL are listed and skipped.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, write_json_atomic  # noqa: E402
from studio_core.paths import ROOT, StudioError, rel_to_root, resolve_project  # noqa: E402

SOURCE_LIBRARY = ROOT / "research" / "source-library" / "sources.json"
CLAIMS_REL = Path("research/claims.json")
SCRIPT_REL = Path("script/script.json")


def _load_valid(path: Path, schema: str) -> dict[str, Any]:
    doc = load_json(path)
    errors = schemas.validate(doc, schema)
    if errors:
        raise StudioError(f"{path} is invalid against '{schema}':\n  " + "\n  ".join(errors[:20]))
    return doc


def summarise(project_dir: Path) -> dict[str, Any]:
    ledger = _load_valid(project_dir / CLAIMS_REL, "claims")
    script_path = project_dir / SCRIPT_REL
    script = _load_valid(script_path, "script") if script_path.is_file() else None
    claims = ledger["claims"]
    by_id = {c["id"]: c for c in claims}

    used: dict[str, list[str]] = {}
    unlinked: list[str] = []
    missing: list[dict[str, str]] = []
    if script:
        for sc in script.get("claims", []):
            lid = sc.get("ledger_id")
            if not lid:
                unlinked.append(sc["id"])
            elif lid not in by_id:
                missing.append({"script_claim": sc["id"], "ledger_id": lid})
            else:
                used.setdefault(lid, []).append(sc["id"])
    hedged = {sc["ledger_id"] for sc in (script or {}).get("claims", []) if sc.get("ledger_id") and sc.get("hedged")}

    def ids(pred) -> list[str]:
        return [c["id"] for c in claims if pred(c)]

    summary: dict[str, Any] = {
        "project": ledger["meta"]["project"],
        "status": ledger["status"],
        "total": len(claims),
        "by_kind": dict(Counter(c["kind"] for c in claims)),
        "by_confidence": dict(Counter(c["confidence"] for c in claims)),
        "needs_verification": ids(lambda c: c["needs_verification"]),
        "low_confidence": ids(lambda c: c["confidence"] == "low"),
        "disputed": ids(lambda c: c["disputed"]),
        "speculative": ids(lambda c: c["kind"] in ("speculation", "model_estimate")),
        "no_sources": ids(lambda c: not c["sources"]),
        "sources_without_url": sum(1 for c in claims for s in c["sources"] if not s.get("url")),
        "script_present": script is not None,
        "script_claims_unlinked": unlinked,
        "script_claims_missing_ledger": missing,
        "unused_by_script": [c["id"] for c in claims if script is not None and c["id"] not in used],
        "unresolved_questions": ledger.get("unresolved_questions", []),
    }
    blocking = []
    for lid in used:
        c = by_id[lid]
        if c["needs_verification"]:
            blocking.append(f"{lid} is used by the script but still needs verification")
        if c["confidence"] == "low" and lid not in hedged:
            blocking.append(f"{lid} is low confidence and used without hedging")
        if c["kind"] in ("speculation", "model_estimate") and lid not in hedged:
            blocking.append(f"{lid} is {c['kind']} and used without hedging")
    blocking += [f"script claim {m['script_claim']} points to missing {m['ledger_id']}" for m in missing]
    summary["blocking"] = blocking
    return summary


def print_summary(s: dict[str, Any]) -> None:
    print(f"{s['project']}: {s['total']} claim(s), ledger status {s['status']}")
    print("  by kind:       " + ", ".join(f"{k} {v}" for k, v in sorted(s["by_kind"].items())))
    print("  by confidence: " + ", ".join(f"{k} {v}" for k, v in sorted(s["by_confidence"].items())))
    rows = [
        ("needs verification", s["needs_verification"]),
        ("low confidence", s["low_confidence"]),
        ("disputed", s["disputed"]),
        ("speculation / model estimate", s["speculative"]),
        ("no sources", s["no_sources"]),
    ]
    if s["script_present"]:
        rows += [
            ("script claims without ledger_id", s["script_claims_unlinked"]),
            ("script claims → missing ledger id", [f"{m['script_claim']}→{m['ledger_id']}" for m in s["script_claims_missing_ledger"]]),
            ("ledger claims not used by the script", s["unused_by_script"]),
        ]
    else:
        print("  (no script/script.json yet: script links not checked)")
    for label, items in rows:
        print(f"  {label + ':':<38} {', '.join(items) if items else 'none'}")
    if s["sources_without_url"]:
        print(f"  sources without a URL: {s['sources_without_url']} (fine for textbooks; add URLs where they exist)")
    for q in s["unresolved_questions"]:
        print(f"  open question: {q}")
    if s["blocking"]:
        print("BLOCKING for the script gate:")
        for b in s["blocking"]:
            print(f"  - {b}")
    else:
        print("Nothing in the ledger blocks the script gate.")


def load_library(path: Path = SOURCE_LIBRARY) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    data = load_json(path)
    if not isinstance(data, list):
        raise StudioError(f"{rel_to_root(path)} must be a JSON list of sources")
    return data


def add_sources(project_dir: Path, library_path: Path = SOURCE_LIBRARY, link: bool = False) -> dict[str, Any]:
    claims_path = project_dir / CLAIMS_REL
    ledger = _load_valid(claims_path, "claims")
    slug = ledger["meta"]["project"]
    library = load_library(library_path)
    by_url = {entry["url"]: entry for entry in library}
    next_n = max([0] + [int(e["id"][3:]) for e in library if str(e.get("id", "")).startswith("src")]) + 1
    added, updated, skipped, linked = [], [], [], []
    for claim in ledger["claims"]:
        for src in claim["sources"]:
            url = src.get("url", "").strip()
            if not url or url.startswith("<"):
                skipped.append(f"{claim['id']}: {src['title']}")
                continue
            entry = by_url.get(url)
            if entry is None:
                entry = {"id": f"src{next_n:04d}", "url": url, "title": src["title"], "type": src["type"], "projects": [], "claims": [], "added_at": date.today().isoformat()}
                for key in ("publisher", "accessed"):
                    if src.get(key):
                        entry[key] = src[key]
                next_n += 1
                library.append(entry)
                by_url[url] = entry
                added.append(entry["id"])
            elif entry["id"] not in updated and entry["id"] not in added:
                updated.append(entry["id"])
            if slug not in entry["projects"]:
                entry["projects"].append(slug)
            ref = f"{slug}:{claim['id']}"
            if ref not in entry["claims"]:
                entry["claims"].append(ref)
            if src.get("accessed") and src["accessed"] > entry.get("accessed", ""):
                entry["accessed"] = src["accessed"]
            if entry["id"] not in linked:
                linked.append(entry["id"])
    if added or updated:
        write_json_atomic(library_path, library)
    if link and linked:
        ledger["source_library_ids"] = sorted(set(ledger.get("source_library_ids", [])) | set(linked))
        ledger["meta"]["updated_at"] = now_iso()
        errors = schemas.validate(ledger, "claims")
        if errors:
            raise StudioError("linking would make claims.json invalid:\n  " + "\n  ".join(errors))
        write_json_atomic(claims_path, ledger)
    return {"added": added, "updated": updated, "skipped_without_url": skipped, "linked": linked if link else []}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ledger.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("summary")
    p.add_argument("project")
    p.add_argument("--json", action="store_true")
    p.add_argument("--strict", action="store_true", help="exit 1 if anything blocks the script gate")
    p = sub.add_parser("add-sources")
    p.add_argument("project")
    p.add_argument("--link", action="store_true", help="write the library ids into claims.json source_library_ids")
    args = parser.parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
        if args.command == "summary":
            s = summarise(project_dir)
            if args.json:
                print(json.dumps(s, indent=2))
            else:
                print_summary(s)
            return 1 if args.strict and s["blocking"] else 0
        result = add_sources(project_dir, link=args.link)
        print(f"source library: added {len(result['added'])}, already known {len(result['updated'])}, "
              f"skipped {len(result['skipped_without_url'])} without URL → {rel_to_root(SOURCE_LIBRARY)}")
        for item in result["skipped_without_url"]:
            print(f"  no URL: {item}")
        return 0
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
