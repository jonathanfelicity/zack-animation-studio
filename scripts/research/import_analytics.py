#!/usr/bin/env python3
"""Import a YouTube Studio CSV export into analytics/videos/<slug>.json as a dated snapshot.

STATUS: UNTESTED against a real YouTube Studio export. Tested only with the synthetic CSVs in
tests/fixtures/. Column names come from config/analytics_columns.json: check them against your
export's header row first. Any metric whose column is missing or unparseable is left out of the
snapshot and reported, never estimated or filled from public counts.

    uv run scripts/research/import_analytics.py <table.csv> --slug <slug> [--video-id <id> | --row-title "<title>"]
        [--captured-at YYYY-MM-DD] [--retention-csv <chart.csv>] [--project <dir>] [--title "<published title>"]
        [--video-url <url>] [--platform youtube_shorts] [--dry-run]

A new record takes its production attributes (topic category, hook, duration, word count…) from
projects/<slug>/; if those are incomplete the import stops and says which are missing.
The CSV is copied to analytics/imports/ so the snapshot's source_file stays reproducible.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, write_json_atomic  # noqa: E402
from studio_core.paths import CONFIG_DIR, PROJECTS_DIR, ROOT, StudioError, rel_to_root  # noqa: E402

VIDEOS_DIR = ROOT / "analytics" / "videos"
IMPORTS_DIR = ROOT / "analytics" / "imports"
COLUMN_MAP = CONFIG_DIR / "analytics_columns.json"
DATE_FORMATS = ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y", "%m/%d/%Y", "%Y/%m/%d")


# ----- parsing ---------------------------------------------------------------
def _clean(value: str | None) -> str:
    return (value or "").strip().replace(" ", " ")


def parse_int(value: str) -> int | None:
    text = _clean(value).replace(",", "").replace(" ", "")
    if not text or text in ("-", "—"):
        return None
    try:
        return int(round(float(text)))
    except ValueError:
        return None


def parse_percent(value: str) -> float | None:
    text = _clean(value).replace("%", "").replace(",", "").strip()
    if not text or text in ("-", "—"):
        return None
    try:
        return round(float(text), 4)
    except ValueError:
        return None


def parse_duration(value: str) -> float | None:
    """'0:00:23', '0:23', '23', '23.5' → seconds."""
    text = _clean(value)
    if not text or text in ("-", "—"):
        return None
    try:
        if ":" in text:
            secs = 0.0
            for part in text.split(":"):
                secs = secs * 60 + float(part)
            return round(secs, 3)
        return round(float(text), 3)
    except ValueError:
        return None


def parse_date(value: str) -> str | None:
    text = _clean(value)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


PARSERS = {"int": parse_int, "percent": parse_percent, "duration": parse_duration, "date": parse_date}


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise StudioError(f"No CSV at {path}")
    with path.open(newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise StudioError(f"{path} has a header but no data rows")
    return rows


def _find_column(headers: list[str], candidates: list[str]) -> str | None:
    lookup = {h.strip().lower(): h for h in headers if h}
    for cand in candidates:
        if cand.strip().lower() in lookup:
            return lookup[cand.strip().lower()]
    return None


def select_row(rows: list[dict[str, str]], selector: dict[str, Any], video_id: str | None = None, title: str | None = None) -> dict[str, str]:
    headers = list(rows[0].keys())
    id_col = _find_column(headers, selector.get("video_id_columns", []))
    title_col = _find_column(headers, selector.get("title_columns", []))
    markers = {m.lower() for m in selector.get("total_row_markers", [])}
    data = [r for r in rows if not ({_clean(r.get(id_col)).lower() if id_col else "", _clean(r.get(title_col)).lower() if title_col else ""} & markers)]
    if video_id:
        if not id_col:
            raise StudioError("--video-id given but no video id column found (see row_selector.video_id_columns)")
        data = [r for r in data if _clean(r.get(id_col)) == video_id]
    elif title:
        if not title_col:
            raise StudioError("--row-title given but no title column found (see row_selector.title_columns)")
        data = [r for r in data if _clean(r.get(title_col)) == title]
    if len(data) != 1:
        raise StudioError(f"expected exactly one matching video row, found {len(data)}: pass --video-id or --row-title")
    return data[0]


def map_metrics(row: dict[str, str], metrics: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str]]:
    """(values found, metrics whose column is absent, metrics whose cell could not be parsed)."""
    headers = list(row.keys())
    values: dict[str, Any] = {}
    absent: list[str] = []
    unparsed: list[str] = []
    for field, spec in metrics.items():
        col = _find_column(headers, spec["columns"])
        if col is None:
            absent.append(field)
            continue
        raw = row.get(col)
        if not _clean(raw):
            absent.append(field)
            continue
        parsed = PARSERS[spec["type"]](raw)
        if parsed is None:
            unparsed.append(f"{field} ({col}={raw!r})")
        else:
            values[field] = parsed
    return values, absent, unparsed


def read_retention(path: Path, spec: dict[str, Any], duration_s: float | None) -> list[dict[str, float]]:
    rows = read_rows(path)
    headers = list(rows[0].keys())
    pos_col = _find_column(headers, spec["position_columns"])
    ret_col = _find_column(headers, spec["retention_columns"])
    if not pos_col or not ret_col:
        raise StudioError(f"retention CSV lacks the position/retention columns named in {rel_to_root(COLUMN_MAP)}")
    percent_positions = spec.get("position_unit", "percent") == "percent"
    if percent_positions and not duration_s:
        raise StudioError("retention positions are percentages but the video duration is unknown")
    curve = []
    for r in rows:
        pos = parse_percent(r.get(pos_col, ""))
        ret = parse_percent(r.get(ret_col, ""))
        if pos is None or ret is None:
            continue
        t_s = pos / 100.0 * duration_s if percent_positions else pos
        curve.append({"t_s": round(t_s, 3), "pct": ret})
    if not curve:
        raise StudioError("no readable points in the retention CSV")
    return curve


# ----- production attributes ---------------------------------------------------
def _maybe(path: Path) -> dict[str, Any] | None:
    return load_json(path) if path.is_file() else None


def build_attributes(project_dir: Path) -> dict[str, Any]:
    """Production attributes from the project's own documents. Raises if a required one is missing."""
    topic = _maybe(project_dir / "research/topic.json")
    story = _maybe(project_dir / "story/story.json")
    hooks = _maybe(project_dir / "story/hooks.json")
    script = _maybe(project_dir / "script/script.json")
    timeline = _maybe(project_dir / "plans/timeline.json")
    music = _maybe(project_dir / "sound/music.json")
    style = _maybe(project_dir / "design/style.json")
    attrs: dict[str, Any] = {}
    if topic:
        chosen = next((c for c in topic["candidates"] if c["id"] == topic["selected_id"]), None)
        if chosen:
            attrs["topic_category"] = chosen["category"]
    if story:
        hook = story["hook"]
        attrs["hook_device"] = hook["type"]
        attrs["hook_text"] = hook["text"]
        attrs["opening_visual"] = hook["visual"]
        if hook.get("category"):
            attrs["hook_category"] = hook["category"]
    if "hook_category" not in attrs and hooks:
        sel = next((c for c in hooks["candidates"] if c["id"] == hooks["selected_id"]), None)
        if sel:
            attrs["hook_category"] = sel["category"]
    if timeline:
        attrs["duration_s"] = timeline["total_duration_s"]
    if script:
        attrs["script_words"] = script["word_count"]
        attrs["scene_count"] = len(script["segments"])
    if music:
        attrs["music_approach"] = music["approach"]
    if style and style.get("signature_devices"):
        attrs["signature_devices"] = style["signature_devices"]
    required = ["topic_category", "hook_category", "hook_device", "duration_s", "script_words"]
    missing = [k for k in required if k not in attrs]
    if missing:
        raise StudioError(f"cannot build production attributes from {project_dir}: missing {', '.join(missing)}. "
                          "Create analytics/videos/<slug>.json by hand from templates/library/analytics.json, then import again.")
    return attrs


# ----- import --------------------------------------------------------------------
def import_export(
    csv_path: Path,
    slug: str,
    captured_at: str | None = None,
    video_id: str | None = None,
    row_title: str | None = None,
    retention_csv: Path | None = None,
    project_dir: Path | None = None,
    title: str | None = None,
    video_url: str | None = None,
    platform: str = "youtube_shorts",
    videos_dir: Path = VIDEOS_DIR,
    imports_dir: Path = IMPORTS_DIR,
    column_map: Path = COLUMN_MAP,
    dry_run: bool = False,
) -> dict[str, Any]:
    cmap = load_json(column_map)
    captured = captured_at or date.today().isoformat()
    if parse_date(captured) != captured:
        raise StudioError("--captured-at must be YYYY-MM-DD")
    row = select_row(read_rows(csv_path), cmap["row_selector"], video_id, row_title)
    values, absent, unparsed = map_metrics(row, cmap["metrics"])

    record_path = videos_dir / f"{slug}.json"
    if record_path.is_file():
        record = load_json(record_path)
        errors = schemas.validate(record, "analytics")
        if errors:
            raise StudioError(f"{record_path} is invalid:\n  " + "\n  ".join(errors))
    else:
        headers = list(row.keys())
        title_col = _find_column(headers, cmap["row_selector"]["title_columns"])
        record_title = title or (_clean(row.get(title_col)) if title_col else "")
        if not record_title:
            raise StudioError("new record needs --title (no title column in the export)")
        now = now_iso()
        record = {
            "meta": {"schema": "analytics", "version": 1, "created_by": "import_analytics.py", "created_at": now, "updated_at": now, "revision": 1},
            "slug": slug,
            "title": record_title,
            "platform": platform,
            "attributes": build_attributes(project_dir or PROJECTS_DIR / slug),
            "snapshots": [],
        }
    if video_url:
        record["video_url"] = video_url

    pub_spec = cmap.get("published_at")
    if pub_spec and "published_at" not in record:
        col = _find_column(list(row.keys()), pub_spec["columns"])
        published = parse_date(row.get(col, "")) if col else None
        if published:
            record["published_at"] = published
        elif col:
            unparsed.append(f"published_at ({col}={row.get(col)!r})")

    snapshot: dict[str, Any] = {"captured_at": captured, "source": "youtube_studio_export"}
    if record.get("published_at"):
        days = (date.fromisoformat(captured) - date.fromisoformat(record["published_at"])).days
        if days >= 0:
            snapshot["days_since_publish"] = days
    copied = imports_dir / f"{slug}_{captured}{csv_path.suffix or '.csv'}"
    snapshot["source_file"] = str(copied.relative_to(ROOT)) if copied.is_relative_to(ROOT) else copied.name
    snapshot.update(values)
    if retention_csv:
        snapshot["retention_curve"] = read_retention(retention_csv, cmap["retention"], record["attributes"].get("duration_s"))

    record["snapshots"] = [s for s in record["snapshots"] if not (s["captured_at"] == captured and s["source"] == "youtube_studio_export")]
    record["snapshots"].append(snapshot)
    record["snapshots"].sort(key=lambda s: s["captured_at"])
    record["meta"]["updated_at"] = now_iso()
    errors = schemas.validate(record, "analytics")
    if errors:
        raise StudioError("import would produce an invalid record:\n  " + "\n  ".join(errors))
    if not dry_run:
        imports_dir.mkdir(parents=True, exist_ok=True)
        if csv_path.resolve() != copied.resolve():
            shutil.copyfile(csv_path, copied)
        if retention_csv:
            shutil.copyfile(retention_csv, imports_dir / f"{slug}_{captured}_retention{retention_csv.suffix or '.csv'}")
        write_json_atomic(record_path, record)
    return {"record": record, "path": record_path, "imported": sorted(values), "absent": absent, "unparsed": unparsed}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="import_analytics.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--video-id")
    parser.add_argument("--row-title")
    parser.add_argument("--captured-at", help="date the export was downloaded (default today)")
    parser.add_argument("--retention-csv", type=Path)
    parser.add_argument("--project", type=Path, help="project folder for attributes (default projects/<slug>)")
    parser.add_argument("--title")
    parser.add_argument("--video-url")
    parser.add_argument("--platform", default="youtube_shorts", choices=["youtube_shorts", "youtube", "tiktok", "instagram_reels"])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = import_export(args.csv, args.slug, args.captured_at, args.video_id, args.row_title, args.retention_csv,
                               args.project, args.title, args.video_url, args.platform, dry_run=args.dry_run)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    snap = result["record"]["snapshots"][-1]
    print(("DRY RUN: would write " if args.dry_run else "wrote ") + rel_to_root(result["path"]) + f" (snapshot {snap['captured_at']})")
    print(f"  imported: {', '.join(result['imported']) or 'nothing'}" + (" + retention curve" if "retention_curve" in snap else ""))
    if result["absent"]:
        print(f"  not in the export (left empty): {', '.join(result['absent'])}")
    if result["unparsed"]:
        print(f"  present but unreadable (left empty, check the column map): {'; '.join(result['unparsed'])}")
    print(json.dumps({k: v for k, v in snap.items() if k != "retention_curve"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
