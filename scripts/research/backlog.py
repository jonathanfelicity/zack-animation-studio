#!/usr/bin/env python3
"""Studio topic backlog: every evaluated idea with its status, so ideas are reused and never repeated by accident.

File: research/topic-backlog/backlog.json (schema topic_backlog).

    uv run scripts/research/backlog.py init
    uv run scripts/research/backlog.py next-id [--count 3]
    uv run scripts/research/backlog.py check-duplicate --text "What if you fell into Jupiter?"
    uv run scripts/research/backlog.py check-duplicate --topic projects/<slug>/research/topic.json [--candidate t0003]
    uv run scripts/research/backlog.py add --topic projects/<slug>/research/topic.json [--candidate all|tNNNN] [--project <slug>] [--force]
    uv run scripts/research/backlog.py list [--status shortlisted]
    uv run scripts/research/backlog.py set-status t0003 rejected --reason "too close to an existing video"

Duplicate detection is keyword overlap, not meaning: it catches re-worded titles of the same idea,
but a human still judges near-misses it reports.
"""
from __future__ import annotations

import argparse
import copy
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, write_json_atomic  # noqa: E402
from studio_core.paths import ROOT, TEMPLATES_DIR, StudioError, rel_to_root  # noqa: E402

BACKLOG_PATH = ROOT / "research" / "topic-backlog" / "backlog.json"
TEMPLATE_PATH = TEMPLATES_DIR / "library" / "topic_backlog.json"
STATUSES = ("proposed", "shortlisted", "selected", "in_production", "published", "rejected", "parked")
DUPLICATE_THRESHOLD = 0.5
TITLE_OVERLAP_THRESHOLD = 0.8

STOPWORDS = frozenset(
    """a an the and or but if of to in on at by for from with without into onto over under up down out off
    is are was were be been being am do does did doing have has had having can could would should will shall may might must
    you your yours we our us i me my it its they them their he she his her this that these those there here
    what when where why how which who whom whose happen happens happened happening really actually just
    if then than so very too more most less least about around inside outside through""".split()
)


def normalise_keywords(*texts: str) -> list[str]:
    """Lower-case content words with a light plural strip, sorted and unique."""
    words: set[str] = set()
    for text in texts:
        for raw in re.findall(r"[a-z0-9]+", text.lower()):
            if raw in STOPWORDS or len(raw) < 3:
                continue
            word = raw[:-1] if len(raw) > 4 and raw.endswith("s") and not raw.endswith("ss") else raw
            words.add(word)
    return sorted(words)


def idea_keywords(idea: dict[str, Any]) -> list[str]:
    return normalise_keywords(idea.get("working_title", ""), idea.get("premise", ""), idea.get("curiosity_question", ""))


def similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def overlap(a: set[str], b: set[str]) -> float:
    """Share of the smaller set found in the larger one (catches a short title contained in a longer one)."""
    if len(a) < 2 or len(b) < 2:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def find_duplicates(backlog: dict[str, Any], title: str, text: str = "", exclude_id: str | None = None) -> list[dict[str, Any]]:
    """Backlog entries whose keywords overlap the given title/text. Sorted by score, highest first."""
    want_all = set(normalise_keywords(title, text))
    want_title = set(normalise_keywords(title))
    matches = []
    for entry in backlog["ideas"]:
        idea = entry["idea"]
        if idea["id"] == exclude_id:
            continue
        have_all = set(entry.get("keywords") or idea_keywords(idea))
        have_title = set(normalise_keywords(idea["working_title"]))
        score = similarity(want_all, have_all)
        title_score = overlap(want_title, have_title)
        if score >= DUPLICATE_THRESHOLD or title_score >= TITLE_OVERLAP_THRESHOLD:
            matches.append({
                "id": idea["id"],
                "working_title": idea["working_title"],
                "status": entry["status"],
                "project": entry.get("project"),
                "score": round(score, 2),
                "title_overlap": round(title_score, 2),
                "shared": sorted((want_all & have_all) | (want_title & have_title)),
            })
    return sorted(matches, key=lambda m: (m["score"], m["title_overlap"]), reverse=True)


def init_backlog(path: Path = BACKLOG_PATH, force: bool = False) -> dict[str, Any]:
    if path.exists() and not force:
        raise StudioError(f"{rel_to_root(path)} already exists (use --force to replace it)")
    doc = load_json(TEMPLATE_PATH)
    now = now_iso()
    doc["meta"].update({"created_at": now, "updated_at": now, "notes": "Studio-wide topic backlog. Written by scripts/research/backlog.py."})
    save_backlog(doc, path)
    return doc


def load_backlog(path: Path = BACKLOG_PATH) -> dict[str, Any]:
    if not path.is_file():
        raise StudioError(f"No backlog at {rel_to_root(path)}: run `uv run scripts/research/backlog.py init`")
    doc = load_json(path)
    errors = schemas.validate(doc, "topic_backlog")
    if errors:
        raise StudioError(f"{rel_to_root(path)} is invalid:\n  " + "\n  ".join(errors))
    return doc


def save_backlog(doc: dict[str, Any], path: Path = BACKLOG_PATH) -> None:
    doc["meta"]["updated_at"] = now_iso()
    errors = schemas.validate(doc, "topic_backlog")
    if errors:
        raise StudioError("Refusing to write an invalid backlog:\n  " + "\n  ".join(errors))
    write_json_atomic(path, doc)


def _id_number(idea_id: str) -> int:
    return int(idea_id[1:])


def next_ids(backlog: dict[str, Any], count: int = 1) -> list[str]:
    used = {e["idea"]["id"] for e in backlog["ideas"]}
    start = max([backlog["next_id"]] + [_id_number(i) + 1 for i in used])
    return [f"t{n:04d}" for n in range(start, start + count)]


def add_idea(
    backlog: dict[str, Any],
    idea: dict[str, Any],
    status: str,
    project: str | None = None,
    force: bool = False,
    today: str | None = None,
) -> tuple[str | None, list[dict[str, Any]]]:
    """Add one idea. Returns (backlog id or None if skipped as a duplicate, duplicate matches).

    The idea keeps its id when that id is free in the backlog; otherwise it gets the next free id.
    """
    if status not in STATUSES:
        raise StudioError(f"status must be one of {', '.join(STATUSES)}")
    dupes = find_duplicates(backlog, idea["working_title"], f"{idea.get('premise', '')} {idea.get('curiosity_question', '')}")
    if dupes and not force:
        return None, dupes
    used = {e["idea"]["id"] for e in backlog["ideas"]}
    entry_idea = copy.deepcopy(idea)
    if entry_idea["id"] in used:
        entry_idea["id"] = next_ids(backlog)[0]
    entry: dict[str, Any] = {
        "idea": entry_idea,
        "status": status,
        "added_at": today or date.today().isoformat(),
        "keywords": idea_keywords(entry_idea),
    }
    if project:
        entry["project"] = project
    backlog["ideas"].append(entry)
    backlog["next_id"] = max(backlog["next_id"], _id_number(entry_idea["id"]) + 1)
    return entry_idea["id"], dupes


def set_status(backlog: dict[str, Any], idea_id: str, status: str, reason: str | None = None, project: str | None = None) -> dict[str, Any]:
    if status not in STATUSES:
        raise StudioError(f"status must be one of {', '.join(STATUSES)}")
    for entry in backlog["ideas"]:
        if entry["idea"]["id"] == idea_id:
            if status == "rejected" and not (reason or entry.get("rejection_reason")):
                raise StudioError("a rejected idea needs --reason")
            entry["status"] = status
            if reason:
                entry["rejection_reason"] = reason
            if project:
                entry["project"] = project
            return entry
    raise StudioError(f"No idea {idea_id} in the backlog")


def _load_topic(path: Path) -> dict[str, Any]:
    doc = load_json(path)
    errors = schemas.validate(doc, "topic")
    if errors:
        raise StudioError(f"{path} is not a valid topic document:\n  " + "\n  ".join(errors))
    return doc


def _candidates(topic: dict[str, Any], which: str) -> list[dict[str, Any]]:
    if which == "all":
        return topic["candidates"]
    found = [c for c in topic["candidates"] if c["id"] == which]
    if not found:
        raise StudioError(f"No candidate {which} in the topic document")
    return found


def _print_matches(label: str, matches: list[dict[str, Any]]) -> None:
    if not matches:
        print(f"{label}: no similar ideas in the backlog")
        return
    print(f"{label}: {len(matches)} similar idea(s):")
    for m in matches:
        proj = f", project {m['project']}" if m.get("project") else ""
        print(f"  {m['id']}  {m['working_title']!r}  [{m['status']}{proj}]  score {m['score']}, title overlap {m['title_overlap']}, shared: {', '.join(m['shared'])}")


def cmd_init(args: argparse.Namespace) -> int:
    init_backlog(args.backlog, force=args.force)
    print(f"created {rel_to_root(args.backlog)}")
    return 0


def cmd_next_id(args: argparse.Namespace) -> int:
    print("\n".join(next_ids(load_backlog(args.backlog), args.count)))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    backlog = load_backlog(args.backlog)
    found = False
    if args.text:
        matches = find_duplicates(backlog, args.text)
        _print_matches(repr(args.text), matches)
        found |= bool(matches)
    if args.topic:
        for cand in _candidates(_load_topic(args.topic), args.candidate):
            matches = find_duplicates(backlog, cand["working_title"], f"{cand['premise']} {cand['curiosity_question']}")
            _print_matches(f"{cand['id']} {cand['working_title']!r}", matches)
            found |= bool(matches)
    if not args.text and not args.topic:
        raise StudioError("give --text or --topic")
    return 1 if found else 0


def cmd_add(args: argparse.Namespace) -> int:
    backlog = load_backlog(args.backlog)
    topic = _load_topic(args.topic)
    skipped = 0
    for cand in _candidates(topic, args.candidate):
        status = args.status or ("selected" if cand["id"] == topic["selected_id"] else "shortlisted")
        new_id, dupes = add_idea(backlog, cand, status, project=args.project, force=args.force)
        if new_id is None:
            skipped += 1
            _print_matches(f"skipped {cand['id']} {cand['working_title']!r} (use --force to add anyway)", dupes)
            continue
        renamed = f" (was {cand['id']}: id already used)" if new_id != cand["id"] else ""
        print(f"added {new_id}{renamed} {cand['working_title']!r} as {status}")
        if dupes:
            _print_matches("  note", dupes)
    save_backlog(backlog, args.backlog)
    return 1 if skipped else 0


def cmd_list(args: argparse.Namespace) -> int:
    backlog = load_backlog(args.backlog)
    rows = [e for e in backlog["ideas"] if not args.status or e["status"] == args.status]
    for e in rows:
        idea = e["idea"]
        total = idea.get("total", sum(idea["scores"].values()))
        proj = f"  project {e['project']}" if e.get("project") else ""
        print(f"{idea['id']}  {e['status']:<13} {total:>4}  {idea['category']:<22} {idea['working_title']}{proj}")
    print(f"{len(rows)} idea(s); next id t{backlog['next_id']:04d}")
    return 0


def cmd_set_status(args: argparse.Namespace) -> int:
    backlog = load_backlog(args.backlog)
    set_status(backlog, args.idea_id, args.status, args.reason, args.project)
    save_backlog(backlog, args.backlog)
    print(f"{args.idea_id} → {args.status}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="backlog.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--backlog", type=Path, default=BACKLOG_PATH, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create an empty backlog from templates/library/topic_backlog.json")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("next-id", help="print the next free idea id(s), to number new candidates studio-wide")
    p.add_argument("--count", type=int, default=1)
    p.set_defaults(func=cmd_next_id)

    p = sub.add_parser("check-duplicate", help="report backlog ideas similar to a text or topic candidates (exit 1 if any)")
    p.add_argument("--text")
    p.add_argument("--topic", type=Path, help="a research/topic.json")
    p.add_argument("--candidate", default="all")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("add", help="add candidates from a topic.json (duplicates are skipped unless --force)")
    p.add_argument("--topic", type=Path, required=True)
    p.add_argument("--candidate", default="all")
    p.add_argument("--status", choices=STATUSES, help="default: selected for topic.selected_id, shortlisted otherwise")
    p.add_argument("--project")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("list", help="list ideas")
    p.add_argument("--status", choices=STATUSES)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("set-status", help="change an idea's status")
    p.add_argument("idea_id")
    p.add_argument("status", choices=STATUSES)
    p.add_argument("--reason")
    p.add_argument("--project")
    p.set_defaults(func=cmd_set_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
