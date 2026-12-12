#!/usr/bin/env python3
"""One-command automated QC (quality-control-director): measures the assembled video (or the preview)
and audits the production data, then merges the results into qc/qc_report.json + qc_report.md
(or qc/preview_review.json with --preview).

    uv run scripts/qc/check_video.py --project <slug|path>                  # final QC of edit.json's first output
    uv run scripts/qc/check_video.py --project <slug> --file edit/<slug>_horizontal_1080.mp4
    uv run scripts/qc/check_video.py --project <slug> --preview             # preview review (automated part)
    uv run scripts/pipeline/studio.py qc <slug> [--preview]                  # same, via the studio CLI

Merging keeps the manual checks (automated: false: visual-qc-reviewer, Claude's watch, the listening
review) when the deliverable's sha256 is unchanged; automated checks are recomputed every run. A changed
deliverable voids every earlier check. Manual checks still missing are listed in `manual_review_pending`
(major warn), so an automated-only run is at best pass_with_warnings. Human review is never filled in here.

Exit codes: 0 verdict pass / pass_with_warnings, 2 verdict fail (report written), 1 error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "pipeline"))
sys.path.insert(0, str(HERE.parent / "editing"))

import media_probe  # noqa: E402
import project_checks as pc  # noqa: E402
from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
from studio_core.log import event, get_logger  # noqa: E402
from studio_core.paths import StudioError, resolve_project  # noqa: E402
from studio_core.project import Project  # noqa: E402
from video_checks import missing_deliverable_checks, run_media_checks  # noqa: E402

SEV_ORDER = {"blocker": 0, "major": 1, "minor": 2, "info": 3}
HUMAN_REVIEW_LINE = "Human review required: the user watches the full video before the final gate."


def compute_verdict(checks: list[dict[str, Any]]) -> str:
    if any(c["severity"] == "blocker" and c["status"] in ("fail", "skipped") for c in checks):
        return "fail"
    if any(c["severity"] == "major" and c["status"] == "fail" for c in checks):
        return "fail"
    if any(c["severity"] != "info" and (c["status"] == "warn" or (c["status"] == "fail") or (c["severity"] == "major" and c["status"] == "skipped")) for c in checks):
        return "pass_with_warnings"
    return "pass"


def default_deliverable(project: Project, edit: dict | None, preview: bool) -> str:
    if preview:
        return f"render/preview/{project.slug}_preview.mp4"
    if edit and edit.get("outputs"):
        return edit["outputs"][0]["file"]
    return f"edit/{project.slug}_vertical_1080.mp4"


def _rel(project_dir: Path, arg: str) -> str:
    p = Path(arg)
    if p.is_absolute():
        try:
            return str(p.resolve().relative_to(project_dir.resolve()))
        except ValueError as exc:
            raise StudioError(f"--file must be inside the project folder ({project_dir})") from exc
    return arg


def make_evidence(video: Path, spec, evidence_dir: Path, project_dir: Path, raw: dict[str, Any], final: bool) -> dict[str, list[str]]:
    """Contact sheet, scene grabs, waveform and detector logs. Returns evidence paths by topic."""
    from contact_sheet import make_contact_sheet  # editing/contact_sheet.py

    evidence_dir.mkdir(parents=True, exist_ok=True)
    rel = lambda p: str(p.relative_to(project_dir))  # noqa: E731
    out: dict[str, list[str]] = {"sheet": [], "grabs": [], "audio": [], "logs": []}
    sheet = evidence_dir / "contact_sheet.png"
    make_contact_sheet(video, sheet, cols=9, every_s=1.0 if final else 0.5, max_tiles=120)
    out["sheet"].append(rel(sheet))
    frame = 1 / spec.fps
    for sc in spec.scenes:
        for label, t in (("first", sc.start_s + frame / 2), ("mid", (sc.start_s + sc.end_s) / 2), ("last", sc.end_s - 1.5 * frame)):
            target = evidence_dir / f"{sc.id}_{label}.png"
            if media_probe.grab_frame(video, t, target):
                out["grabs"].append(rel(target))
    if final and media_probe.streams(raw["probe"], "audio"):
        wave = evidence_dir / "waveform.png"
        if media_probe.waveform(video, wave):
            out["audio"].append(rel(wave))
    pattern = re.compile(r"black_start|freezedetect|silence_|mean_volume|max_volume|input_|output_|target_offset")
    for name in ("video_log", "audio_log"):
        if raw.get(name):
            log = evidence_dir / f"{name.replace('_log', '')}_detectors.txt"
            log.write_text("\n".join(ln for ln in raw[name].splitlines() if pattern.search(ln)) + "\n", encoding="utf-8")
            out["logs"].append(rel(log))
    measurements = {k: v for k, v in raw.items() if not k.endswith("_log")}
    (evidence_dir / "measurements.json").write_text(json.dumps(measurements, indent=2, default=str), encoding="utf-8")
    out["logs"].append(rel(evidence_dir / "measurements.json"))
    return out


def attach(checks: list[dict[str, Any]], ids: tuple[str, ...], paths: list[str]) -> None:
    for c in checks:
        if c["id"] in ids and paths:
            c["evidence"] = sorted(set(c.get("evidence", []) + paths))


def summarise(checks: list[dict[str, Any]], verdict: str) -> str:
    blockers = [c["id"] for c in checks if c["severity"] == "blocker" and c["status"] in ("fail", "skipped")]
    majors = [c["id"] for c in checks if c["severity"] == "major" and c["status"] == "fail"]
    warns = [c["id"] for c in checks if c["severity"] != "info" and c["status"] in ("warn", "skipped") and c["id"] not in blockers]
    if verdict == "fail":
        parts = ["NOT COMPLETE."]
        if blockers:
            parts.append(f"{len(blockers)} blocker(s) failed: {', '.join(blockers)}.")
        if majors:
            parts.append(f"{len(majors)} major failure(s): {', '.join(majors)}.")
        return " ".join(parts)
    if verdict == "pass_with_warnings":
        return f"No blocker or major failure. Warnings: {', '.join(warns)}. The user's review at the final gate is still required."
    return "Every check passed. The user's review at the final gate is still required."


def recommendations(checks: list[dict[str, Any]]) -> list[str]:
    recs: list[str] = []
    for c in sorted(checks, key=lambda c: SEV_ORDER[c["severity"]]):
        if c["status"] in ("fail", "warn", "skipped") and c.get("fix") and c["severity"] != "info":
            line = f"{c['id']}: {c['fix']}"
            if line not in recs:
                recs.append(line)
    return recs + [HUMAN_REVIEW_LINE]


def run(args: argparse.Namespace) -> int:
    project_dir = resolve_project(args.project)
    project = Project(project_dir)
    ctx = pc.load_context(project)
    preview = bool(args.preview)
    kind = "preview_review" if preview else "final"
    report_rel = "qc/preview_review.json" if preview else "qc/qc_report.json"
    report_path = project_dir / report_rel
    deliverable = _rel(project_dir, args.file) if args.file else default_deliverable(project, ctx.doc("edit"), preview)
    video = project_dir / deliverable
    spec = pc.build_spec(ctx, aspect_only=preview)
    log = get_logger(project_dir)

    checks: list[dict[str, Any]] = pc.data_checks(ctx, "final" if not preview else "preview")
    sha = sha256_file(video) if video.is_file() else None
    raw: dict[str, Any] = {}
    duration = None
    if video.is_file():
        media, raw = run_media_checks(video, spec, "final" if not preview else "preview", project_dir / "sound/stems/narration.wav")
        duration = float(raw["probe"].get("format", {}).get("duration") or 0) or None
    else:
        media = missing_deliverable_checks(deliverable, kind)
    if preview:
        prev = pc.render_checks(ctx, "preview", raw.get("decoded_frames"))
        if not video.is_file():
            for c in prev:
                c.update(status="fail", detail=c["detail"] + f" Preview video {deliverable} does not exist.",
                         fix="lighting-rendering: render the preview and join it with narration into the preview video.")
        checks += prev
    else:
        checks += pc.facts_checks(ctx) + pc.render_checks(ctx, "final") + pc.narration_checks(ctx)
        checks += pc.captions_checks(ctx, duration) + pc.licensing_checks(ctx)
    checks += [m for m in media if m["id"] not in {c["id"] for c in checks}]

    existing = load_json(report_path) if report_path.is_file() else None
    kept: list[dict[str, Any]] = []
    if existing and sha and existing.get("deliverable_sha256") == sha and existing.get("deliverable") == deliverable:
        auto_ids = {c["id"] for c in checks}
        kept = [c for c in existing.get("checks", []) if not c.get("automated", False) and c["id"] not in auto_ids]
    checks += pc.review_checks(ctx, {c["id"] for c in kept}, "final" if not preview else "preview")
    checks += kept

    if video.is_file() and not args.no_evidence:
        ev_dir = project_dir / ("qc/evidence/preview" if preview else "qc/evidence")
        ev = make_evidence(video, spec, ev_dir, project_dir, raw, not preview)
        attach(checks, ("manual_review_pending",), ev["sheet"] + ev["grabs"])
        attach(checks, ("render_black_frames", "render_frozen", "transitions_flash_frames"), [p for p in ev["logs"] if "video" in p])
        attach(checks, ("audio_loudness", "audio_unexpected_silence", "audio_clipping"), ev["audio"] + [p for p in ev["logs"] if "audio" in p])

    verdict = compute_verdict(checks)
    now = now_iso()
    meta = {
        "schema": "qc", "version": 1, "project": project.slug, "created_by": "quality-control-director (scripts/qc/check_video.py)",
        "created_at": (existing or {}).get("meta", {}).get("created_at", now), "updated_at": now,
        "revision": int((existing or {}).get("meta", {}).get("revision", 0)) + 1,
        "notes": "Automated checks recomputed by check_video.py; manual checks merged when the deliverable hash is unchanged.",
    }
    report: dict[str, Any] = {"meta": meta, "kind": kind, "verdict": verdict, "deliverable": deliverable}
    if sha:
        report["deliverable_sha256"] = sha
    report.update({"checks": checks, "summary": summarise(checks, verdict), "recommendations": recommendations(checks)})
    errors = schemas.validate(report, "qc")
    if errors:
        raise StudioError("generated QC report is invalid:\n  " + "\n  ".join(errors[:10]))
    if args.dry_run:
        print(json.dumps(report, indent=2))
        return 0 if verdict != "fail" else 2
    write_json_atomic(report_path, report)
    if not preview:
        import qc_markdown

        old_md = (project_dir / "qc/qc_report.md").read_text(encoding="utf-8") if (project_dir / "qc/qc_report.md").is_file() else None
        same = bool(existing and sha and existing.get("deliverable_sha256") == sha)
        (project_dir / "qc/qc_report.md").write_text(qc_markdown.render(project, report, ctx, old_md if same else None), encoding="utf-8")
    n = {s: sum(1 for c in checks if c["severity"] == s and c["status"] in ("fail", "skipped" if s == "blocker" else "fail")) for s in ("blocker", "major")}
    log.info(f"QC {kind}: verdict {verdict} ({n['blocker']} blocker, {n['major']} major failures) on {deliverable}")
    event(project_dir, "qc_run", report=kind, verdict=verdict, deliverable=deliverable)
    print(f"{report_rel}: verdict {verdict.upper()} on {deliverable}")
    for c in sorted(checks, key=lambda c: SEV_ORDER[c["severity"]]):
        if c["status"] in ("fail", "warn") or (c["status"] == "skipped" and c["severity"] != "info"):
            print(f"  [{c['severity']:<7} {c['status']:<7}] {c['id']}: {c['detail'][:160]}")
    return 0 if verdict != "fail" else 2


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True, help="slug or project folder")
    ap.add_argument("--file", help="deliverable to check (project-relative); default: edit.json's first output")
    ap.add_argument("--preview", action="store_true", help="preview review: writes qc/preview_review.json")
    ap.add_argument("--no-evidence", action="store_true", help="skip contact sheet, grabs and waveform")
    ap.add_argument("--dry-run", action="store_true", help="print the report, write nothing")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
