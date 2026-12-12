#!/usr/bin/env python3
"""First-listen packet and recorder (first-listen-reviewer skill).

The listener must judge the narration the way a viewer hears it: once, in order, with no story notes,
research, storyboard, claims, visual hints or delivery directions. This tool extracts exactly that and
records the listener's answers into script/first_listen.json.

    uv run scripts/qc/first_listen_packet.py <slug>                       # print the packet (id<TAB>sentence)
    uv run scripts/qc/first_listen_packet.py <slug> --out PATH            # write the packet to a file
    uv run scripts/qc/first_listen_packet.py <slug> --write-template [--force]
    uv run scripts/qc/first_listen_packet.py <slug> --record listener.json --summary-matches yes|no [--listener human]

--record verdict rules (references/listening-protocol.md):
  rewrite_required = any sentence not understood
  fail               if rewrite_required, or the summary does not match story.central_concept
  pass_with_warnings if any sentence is hard to picture, has an unclear subject, does not connect,
                     adds unnecessary complexity, or the listener left open questions
  pass               otherwise
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
from studio_core.paths import StudioError, rel_to_root, resolve_project  # noqa: E402

SCRIPT_REL = "script/script.json"
REVIEW_REL = "script/first_listen.json"
BOOL_FIELDS = ("understood", "can_picture", "subject_clear", "connects", "unnecessary_complexity")
LISTENERS = ("first_listen_subagent", "human", "audio_playback_human")


def load_script(project_dir: Path) -> tuple[dict[str, Any], Path]:
    path = project_dir / SCRIPT_REL
    script = load_json(path)
    errors = schemas.validate(script, "script")
    if errors:
        raise StudioError(f"{rel_to_root(path)} is not a valid script:\n  " + "\n  ".join(errors[:20]))
    return script, path


def sentences(script: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for seg in script["segments"] for s in seg["sentences"]]


def packet_text(script: dict[str, Any]) -> str:
    """Narration only: one 'id<TAB>text' line per sentence, in spoken order."""
    return "".join(f"{s['id']}\t{s['text'].strip()}\n" for s in sentences(script))


def slug_for(project_dir: Path, script: dict[str, Any]) -> str:
    if (project_dir / "project.json").is_file():
        return load_json(project_dir / "project.json")["slug"]
    return script.get("meta", {}).get("project") or project_dir.name


def meta_for(existing: dict[str, Any] | None, slug: str) -> dict[str, Any]:
    now = now_iso()
    if existing and isinstance(existing.get("meta"), dict):
        meta = dict(existing["meta"])
        meta.update({"schema": "first_listen", "project": slug, "created_by": "first-listen-reviewer", "updated_at": now,
                     "revision": int(meta.get("revision", 1)) + 1})
        return meta
    return {"schema": "first_listen", "version": 1, "project": slug, "created_by": "first-listen-reviewer", "created_at": now, "updated_at": now, "revision": 1}


def write_checked(path: Path, doc: dict[str, Any]) -> None:
    errors = schemas.validate(doc, "first_listen")
    if errors:
        raise StudioError("Refusing to write an invalid first_listen.json:\n  " + "\n  ".join(errors[:20]))
    write_json_atomic(path, doc)


def template(project_dir: Path, script: dict[str, Any], script_path: Path) -> dict[str, Any]:
    return {
        "meta": meta_for(None, slug_for(project_dir, script)),
        "script_hash": sha256_file(script_path),
        "listener": "first_listen_subagent",
        "sentences": [
            {"id": s["id"], "understood": False, "can_picture": False, "subject_clear": False, "connects": False,
             "unnecessary_complexity": False, "pictured": "<not reviewed yet>"}
            for s in sentences(script)
        ],
        "understood_summary": "<not reviewed yet>",
        "summary_matches_concept": False,
        "open_questions": [],
        "rewrite_required": True,
        "verdict": "fail",
    }


def record(project_dir: Path, script: dict[str, Any], script_path: Path, answers: dict[str, Any], summary_matches: bool, listener: str) -> dict[str, Any]:
    want = [s["id"] for s in sentences(script)]
    got = answers.get("sentences")
    if not isinstance(got, list):
        raise StudioError("listener output needs a 'sentences' list")
    ids = [a.get("id") for a in got if isinstance(a, dict)]
    if ids != want:
        raise StudioError(f"listener must answer every sentence once, in order: expected {want}, got {ids}")
    rows = []
    for a in got:
        missing = [f for f in BOOL_FIELDS if not isinstance(a.get(f), bool)]
        if missing or not str(a.get("pictured", "")).strip():
            raise StudioError(f"{a['id']}: listener answer lacks {', '.join(missing) or 'pictured'}")
        row = {"id": a["id"], **{f: a[f] for f in BOOL_FIELDS}, "pictured": str(a["pictured"]).strip()}
        for opt in ("confusion", "suggested_rewrite"):
            if str(a.get(opt, "")).strip():
                row[opt] = str(a[opt]).strip()
        rows.append(row)
    summary = str(answers.get("understood_summary", "")).strip()
    if not summary:
        raise StudioError("listener output needs 'understood_summary'")
    questions = [str(q).strip() for q in answers.get("open_questions", []) if str(q).strip()]
    rewrite = any(not r["understood"] for r in rows)
    warnings = any(not r["can_picture"] or not r["subject_clear"] or not r["connects"] or r["unnecessary_complexity"] for r in rows) or bool(questions)
    verdict = "fail" if rewrite or not summary_matches else ("pass_with_warnings" if warnings else "pass")
    review_path = project_dir / REVIEW_REL
    existing = load_json(review_path) if review_path.is_file() else None
    return {
        "meta": meta_for(existing, slug_for(project_dir, script)),
        "script_hash": sha256_file(script_path),
        "listener": listener,
        "sentences": rows,
        "understood_summary": summary,
        "summary_matches_concept": summary_matches,
        "open_questions": questions,
        "rewrite_required": rewrite,
        "verdict": verdict,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="first_listen_packet.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", help="project slug or path to a project folder")
    parser.add_argument("--out", help="write the packet to this file instead of stdout")
    parser.add_argument("--write-template", action="store_true", help=f"write a {REVIEW_REL} skeleton for the current script")
    parser.add_argument("--force", action="store_true", help="overwrite an existing first_listen.json with --write-template")
    parser.add_argument("--record", metavar="LISTENER_JSON", help="record the listener's answers into first_listen.json")
    parser.add_argument("--summary-matches", choices=["yes", "no"], help="with --record: does the listener's summary match story.central_concept?")
    parser.add_argument("--listener", choices=LISTENERS, default="first_listen_subagent")
    args = parser.parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
        script, script_path = load_script(project_dir)
        review_path = project_dir / REVIEW_REL
        if args.record:
            if not args.summary_matches:
                raise StudioError("--record needs --summary-matches yes|no (compare the summary with story.central_concept)")
            doc = record(project_dir, script, script_path, load_json(Path(args.record)), args.summary_matches == "yes", args.listener)
            write_checked(review_path, doc)
            print(f"{rel_to_root(review_path)}: verdict {doc['verdict']}, rewrite_required {str(doc['rewrite_required']).lower()}")
            return 0
        if args.write_template:
            if review_path.exists() and not args.force:
                raise StudioError(f"{rel_to_root(review_path)} exists; use --force to replace it")
            write_checked(review_path, template(project_dir, script, script_path))
            print(f"wrote {rel_to_root(review_path)}")
            return 0
        text = packet_text(script)
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            print(f"wrote {out}")
        else:
            sys.stdout.write(text)
        return 0
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
