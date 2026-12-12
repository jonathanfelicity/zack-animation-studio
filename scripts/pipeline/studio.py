#!/usr/bin/env python3
"""Studio CLI: project creation, validation, stage state, approvals and environment checks.

Run through the project venv:  uv run scripts/pipeline/studio.py <command> ...
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio_core import schemas  # noqa: E402
from studio_core.crosscheck import ERROR, WARNING  # noqa: E402
from studio_core.doctor import FAIL, WARN, as_dicts, run_doctor  # noqa: E402
from studio_core.log import event, get_logger  # noqa: E402
from studio_core.paths import StudioError, resolve_project  # noqa: E402
from studio_core.project import DURATION_RANGE, Project, create_project, gate_defs, gate_names, stage_def, stage_doc_keys, stage_names  # noqa: E402

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
STATUS_ICON = {"Pending": "·", "Running": "▶", "Completed": "✓", "Requires approval": "?", "Failed": "✗", "Skipped": "–"}


def cmd_doctor(args: argparse.Namespace) -> int:
    checks = run_doctor()
    if args.json:
        print(json.dumps(as_dicts(checks), indent=2))
    else:
        width = max(len(c.name) for c in checks)
        for c in checks:
            mark = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}[c.status]
            print(f"{mark}  {c.name:<{width}}  {c.detail}   [{c.required_for}]")
    return 1 if any(c.status == FAIL for c in checks) else 0


def cmd_new(args: argparse.Namespace) -> int:
    if not SLUG_RE.match(args.slug):
        raise StudioError("slug must be kebab-case: lowercase letters, digits and single hyphens")
    platforms = args.platforms.split(",") if args.platforms else None
    project_dir = create_project(
        slug=args.slug,
        title=args.title,
        request=args.request or args.title,
        duration=args.duration,
        aspect=args.aspect,
        topic=args.topic,
        fps=args.fps,
        platforms=platforms,
        monetized=args.monetized,
        voice_profile=args.voice_profile,
        render_preset=args.render_preset,
    )
    log = get_logger(project_dir)
    log.info(f"created project {args.slug} at {project_dir}")
    event(project_dir, "project_created", slug=args.slug, duration=args.duration, aspect=args.aspect)
    print(f"Next: topic stage → uv run scripts/pipeline/studio.py stage {args.slug} topic start")
    return 0


def _print_issues(schema_errors: dict[str, list[str]], issues: list, show_warnings: bool = True) -> tuple[int, int]:
    n_err = sum(len(v) for v in schema_errors.values()) + sum(1 for i in issues if i.level == ERROR)
    n_warn = sum(1 for i in issues if i.level == WARNING)
    for name, errs in schema_errors.items():
        for e in errs:
            print(f"[ERROR schema] ({name}) {e}")
    for issue in issues:
        if issue.level == ERROR or show_warnings:
            print(issue)
    return n_err, n_warn


def cmd_validate(args: argparse.Namespace) -> int:
    project = Project(resolve_project(args.project))
    schema_errors, issues = project.validate()
    if args.stage:
        own = stage_doc_keys(args.stage)
        schema_errors = {k: v for k, v in schema_errors.items() if k in own}
        issues = [i for i in issues if own.intersection(i.docs)]
    docs, _ = project.load_docs()
    present = sorted(docs.data)
    n_err, n_warn = _print_issues(schema_errors, issues, not args.quiet)
    print(f"{project.slug}: {len(present)} valid documents ({', '.join(present) or 'none'}); {n_err} error(s), {n_warn} warning(s)")
    return 1 if n_err else 0


def cmd_validate_file(args: argparse.Namespace) -> int:
    path = Path(args.path)
    errors = schemas.validate_file(path, args.schema)
    for e in errors:
        print(f"[ERROR] {e}")
    print(f"{path}: {'valid' if not errors else f'{len(errors)} error(s)'} against '{args.schema}'")
    return 1 if errors else 0


def cmd_status(args: argparse.Namespace) -> int:
    project = Project(resolve_project(args.project))
    brief = project.data["brief"]
    print(f"{project.data['title']}  [{project.slug}]  {brief['duration_target_s']}s {brief['aspect']} {brief['resolution']['width']}x{brief['resolution']['height']} @{brief['fps']}fps")
    print()
    for view in project.views():
        flags = f"  ⚠ {'; '.join(view.flags)}" if view.flags else ""
        note = f"  — {view.note}" if view.note and view.status == "failed" else ""
        print(f"  {STATUS_ICON[view.label]} {view.name:<15} {view.label:<18} {view.skill}{flags}{note}")
    print()
    for gate in gate_names():
        status = project.gate_status(gate)
        problems = project.gate_problems(gate) if status not in ("approved", "not_required") else []
        detail = f"  (not ready: {'; '.join(problems)})" if problems and project.is_clean_done(gate_defs()[gate]["produced_by"]) else ""
        print(f"  gate {gate:<11} {status}{detail}")
    runnable, awaiting = project.next_stages()
    print()
    if awaiting:
        print(f"Awaiting user approval: {', '.join(awaiting)}")
    print(f"Runnable now: {', '.join(runnable) if runnable else 'nothing'}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from studio_core import production_report

    project = Project(resolve_project(args.project))
    rows = project.timing()
    if args.full:
        paths = production_report.write(project, Path(args.output_root) if args.output_root else None)
        print(f"Production report written: {', '.join(str(p) for p in paths)}")
    if args.json:
        data = production_report.build(project)
        print(json.dumps({"slug": project.slug, "stages": rows, "costs": data["costs"], "cost_log_problems": data["cost_log_problems"],
                          "gates": data["gates"], "render": data["render"], "qc": data["qc"]}, indent=2))
        return 0
    if args.full:
        return 0
    total = 0.0
    for row in rows:
        secs = row.get("seconds")
        total += secs or 0.0
        shown = f"{secs / 60:7.1f} min" if secs is not None else "      –    "
        print(f"  {row['stage']:<15} {row['label']:<18} attempts {row['attempts']:<3} {shown}")
    print(f"Measured stage time: {total / 60:.1f} min (wall time between last start and done; idle time included)")
    data = production_report.build(project)
    if data["costs"]:
        for c in data["costs"]:
            credits = f", ~{c['estimated_credits']:g} credits (estimate)" if c["estimated_credits"] is not None else ""
            print(f"  cost: {c['service']}: {c['units_ok']:g} {c['unit']} in {c['ok_calls']} ok call(s), {c['failed_calls']} failed{credits}")
    else:
        print("  cost: no billed calls recorded (logs/costs.jsonl)")
    for problem in data["cost_log_problems"]:
        print(f"  cost log problem: {problem}")
    return 0


def cmd_qc(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qc"))
    import check_video

    argv = ["--project", args.project] + (["--preview"] if args.preview else []) + (["--file", args.file] if args.file else [])
    argv += ["--no-evidence"] if args.no_evidence else []
    return check_video.main(argv)


def cmd_script_stats(args: argparse.Namespace) -> int:
    """Read-only script numbers (words, per-segment spoken estimate, readability) without writing a report."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qc"))
    import check_script
    from studio_core.jsonio import load_json

    project_dir = resolve_project(args.project)
    script_path = Path(args.script) if args.script else project_dir / "script" / "script.json"
    if not script_path.is_absolute() and not script_path.exists():
        script_path = project_dir / script_path
    if not script_path.is_file():
        raise StudioError(f"No script at {script_path}")
    script = load_json(script_path)
    errors = schemas.validate(script, "script")
    if errors:
        raise StudioError(f"{script_path} is not a valid script: " + "; ".join(errors[:5]))
    ledger_path = project_dir / "research" / "claims.json"
    ledger = load_json(ledger_path) if ledger_path.is_file() else None
    defaults = load_json(check_script.CONFIG_DIR / "studio.json").get("defaults", {})
    checker = check_script.Checker(script, ledger, load_json(check_script.RULES_PATH), defaults)
    checker.run()  # in-memory checks only; metrics() needs them. Nothing is written.
    metrics = checker.metrics()
    wpm = script["words_per_minute"]
    roll = defaults.get("pre_roll_s", 0.25) + defaults.get("post_roll_s", 0.35)
    segments = []
    for seg in script["segments"]:
        n = sum(check_script.words(x["text"]) for x in seg["sentences"])
        spoken = n / wpm * 60 + sum(x.get("pause_after_s", 0) for x in seg["sentences"])
        segments.append({"id": seg["id"], "sentences": len(seg["sentences"]), "words": n,
                         "spoken_s": round(spoken, 2), "with_roll_s": round(spoken + roll, 2)})
    target = None
    try:
        target = Project(project_dir).data.get("brief", {}).get("duration_target_s")
    except Exception:  # a bare script folder without project.json still gets numbers
        target = None
    out = {"script": str(script_path), "words_per_minute": wpm, "target_duration_s": target,
           "metrics": metrics, "segments": segments, "notes": checker.notes, "flag_count": len(checker.flags),
           "basis": "estimated from words_per_minute; narration timing is measured only after the narration stage"}
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    print(f"{script_path}  ({wpm} wpm; estimates, not measured audio)")
    for key in ("words", "sentences", "avg_sentence_words", "max_sentence_words", "first_sentence_s", "estimated_duration_s", "readability_grade"):
        print(f"  {key:22} {metrics[key]}")
    if target:
        print(f"  {'target_duration_s':22} {target}")
    for seg in segments:
        print(f"  {seg['id']}: {seg['sentences']} sentences, {seg['words']} words, ~{seg['spoken_s']} s spoken, ~{seg['with_roll_s']} s with pre/post roll")
    for note in checker.notes:
        print(f"  note: {note}")
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    from studio_core import recovery

    project = Project(resolve_project(args.project))
    diag = recovery.diagnose(project)
    print(json.dumps(diag, indent=2) if args.json else recovery.format_text(diag))
    return 0


def cmd_deliver(args: argparse.Namespace) -> int:
    from studio_core import delivery

    project_dir = resolve_project(args.project)
    project = Project(project_dir)
    manifest = delivery.deliver(project, Path(args.output_root) if args.output_root else None, replace=args.replace)
    log = get_logger(project_dir)
    log.info(f"delivered to {manifest['_dest']} ({len(manifest['files'])} files); nothing uploaded")
    event(project_dir, "delivered", dest=manifest["_dest"], files=len(manifest["files"]))
    if project.state("final")["status"] != "done":
        project.start("final")
        project.done("final", f"delivered to {manifest['_dest']}")
        project.save()
    print(f"Delivered {len(manifest['files'])} files to {manifest['_dest']} (manifest.json lists sha256 per file).")
    print(f"Production report: {manifest['_report']}")
    if manifest["attribution_lines"]:
        print("Paste these attribution lines into the upload description:")
        for line in manifest["attribution_lines"]:
            print(f"  {line}")
    print("Nothing was uploaded or published. That step is yours.")
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    project = Project(resolve_project(args.project))
    runnable, awaiting = project.next_stages()
    for gate in awaiting:
        print(f"approve:{gate}")
    for stage in runnable:
        print(f"run:{stage}\t{stage_def(stage)['skill']}")
    if not runnable and not awaiting:
        blocked = {s: project.blockers(s) for s in stage_names() if not project.is_clean_done(s)}
        for stage, reasons in blocked.items():
            print(f"blocked:{stage}\t{'; '.join(reasons) or project.state(stage)['status']}")
    return 0


def cmd_stage(args: argparse.Namespace) -> int:
    project_dir = resolve_project(args.project)
    project = Project(project_dir)
    log = get_logger(project_dir)
    stage_def(args.stage)
    if args.action == "start":
        scaffolded = project.start(args.stage, force=args.force)
        project.save()
        log.info(f"stage {args.stage} started" + (f"; scaffolded {', '.join(scaffolded)}" if scaffolded else ""))
        event(project_dir, "stage_started", stage=args.stage, scaffolded=scaffolded)
    elif args.action == "done":
        issues = project.done(args.stage, args.note)
        project.save()
        for issue in issues:
            if issue.level == WARNING:
                log.warning(str(issue))
        log.info(f"stage {args.stage} done")
        event(project_dir, "stage_done", stage=args.stage, warnings=sum(1 for i in issues if i.level == WARNING))
    elif args.action == "fail":
        if not args.note:
            raise StudioError("stage fail needs --note explaining what failed")
        project.fail(args.stage, args.note)
        project.save()
        log.error(f"stage {args.stage} failed: {args.note}")
        event(project_dir, "stage_failed", stage=args.stage, note=args.note)
    elif args.action == "reset":
        project.reset(args.stage)
        project.save()
        log.info(f"stage {args.stage} reset to pending")
        event(project_dir, "stage_reset", stage=args.stage)
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    project_dir = resolve_project(args.project)
    project = Project(project_dir)
    project.approve(args.gate, args.note)
    project.save()
    get_logger(project_dir).info(f"gate {args.gate} approved by user" + (f": {args.note}" if args.note else ""))
    event(project_dir, "approved", gate=args.gate, note=args.note or "")
    return 0


def cmd_request_changes(args: argparse.Namespace) -> int:
    project_dir = resolve_project(args.project)
    project = Project(project_dir)
    project.request_changes(args.gate, args.note)
    project.save()
    get_logger(project_dir).info(f"gate {args.gate}: changes requested: {args.note}")
    event(project_dir, "changes_requested", gate=args.gate, note=args.note)
    return 0


def cmd_log(args: argparse.Namespace) -> int:
    project_dir = resolve_project(args.project)
    Project(project_dir)
    get_logger(project_dir).info(args.message)
    event(project_dir, "note", message=args.message)
    return 0


def cmd_experiment(args: argparse.Namespace) -> int:
    from studio_core import experiments

    if args.action == "new":
        path = experiments.create(title=args.title, area=args.area, hypothesis=args.hypothesis, variable=args.variable,
                                  existing=args.existing, alternative=args.alternative, test_project=args.project or "none",
                                  created_by=args.by)
        print(f"Created {path.relative_to(experiments.ROOT)}: fill tools, measurements, results and evidence as the test runs")
        return 0
    if args.action in ("approve", "reject"):
        path = experiments.decide(args.id, "approved" if args.action == "approve" else "rejected", args.note)
        print(f"{args.id}: {args.action}d ({path.relative_to(experiments.ROOT)})")
        return 0
    problems = experiments.check()
    if args.action == "check":
        for level, rel, msg in problems:
            print(f"{level.upper():7} {rel}: {msg}")
        errors = sum(1 for p in problems if p[0] == experiments.ERROR)
        print(f"{len(experiments.records())} experiment(s), {errors} error(s), {len(problems) - errors} warning(s)")
        return 1 if errors else 0
    rows = [r for r in experiments.summary() if r.get("open") or not args.open]
    if args.json:
        print(json.dumps({"experiments": rows, "problems": [{"level": lv, "file": f, "message": m} for lv, f, m in problems]}, indent=2))
        return 0
    if not rows:
        print("No experiments" + (" open." if args.open else " registered (experiments/)."))
    for r in rows:
        print(f"  {r['id']}  {r['status']:<10} runs {r.get('runs', '–')!s:<3} {str(r.get('recommendation') or '–'):<18} "
              f"approval {str(r.get('approval') or '–'):<12} {r['title']}")
    for level, rel, msg in problems:
        print(f"  {level}: {rel}: {msg}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    from studio_core import review

    data = review.build(args.period, args.since)
    if args.write:
        paths = review.write(data, Path(args.output_root) if args.output_root else None)
        print(f"Review written: {', '.join(str(p) for p in paths)}", file=sys.stderr)
    print(json.dumps(data, indent=2) if args.json else review.render_markdown(data))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="studio.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="inspect the machine and tools (read-only)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("new", help="create projects/<slug>/")
    p.add_argument("slug")
    p.add_argument("--title", required=True)
    p.add_argument("--request", help="the user's request, verbatim")
    p.add_argument("--topic")
    p.add_argument("--duration", type=int, required=True, help=f"target seconds, {DURATION_RANGE[0]}–{DURATION_RANGE[1]} (Shorts: 20–60)")
    p.add_argument("--aspect", choices=["vertical", "horizontal"], default="vertical")
    p.add_argument("--fps", type=int, choices=[24, 25, 30, 50, 60])
    p.add_argument("--platforms", help="comma list: youtube_shorts,youtube,tiktok,instagram_reels,other")
    p.add_argument("--monetized", action="store_true")
    p.add_argument("--voice-profile")
    p.add_argument("--render-preset")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("validate", help="schema + cross-document checks for a project (slug or path)")
    p.add_argument("project")
    p.add_argument("--stage", help="only report issues touching this stage's documents")
    p.add_argument("-q", "--quiet", action="store_true", help="hide warnings")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("validate-file", help="validate one JSON file against a schema")
    p.add_argument("path")
    p.add_argument("--schema", required=True, choices=schemas.schema_names())
    p.set_defaults(func=cmd_validate_file)

    p = sub.add_parser("status", help="stage table, gates, stale outputs, runnable stages")
    p.add_argument("project")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("report", help="per-stage attempts, measured time and billed costs")
    p.add_argument("project")
    p.add_argument("--json", action="store_true")
    p.add_argument("--full", action="store_true", help="write the production report (projects/<slug>/production_report.md + output/reports/<slug>.md)")
    p.add_argument("--output-root", help="output folder (default: output/)")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("qc", help="automated video QC → qc/qc_report.json + .md (or qc/preview_review.json)")
    p.add_argument("project")
    p.add_argument("--preview", action="store_true")
    p.add_argument("--file", help="deliverable to check (project-relative)")
    p.add_argument("--no-evidence", action="store_true")
    p.set_defaults(func=cmd_qc)

    p = sub.add_parser("script-stats", help="read-only script numbers: words, per-segment spoken estimate, readability")
    p.add_argument("project")
    p.add_argument("--script", help="a variant path (default script/script.json)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_script_stats)

    p = sub.add_parser("resume", help="diagnose interrupted work and print recovery commands (changes nothing)")
    p.add_argument("project")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("deliver", help="copy approved deliverables to output/final/<slug>/ (never uploads)")
    p.add_argument("project")
    p.add_argument("--output-root", help="output folder (default: output/)")
    p.add_argument("--replace", action="store_true", help="replace an existing delivery (the old folder is kept, renamed)")
    p.set_defaults(func=cmd_deliver)

    p = sub.add_parser("next", help="machine-readable list of runnable stages and pending approvals")
    p.add_argument("project")
    p.set_defaults(func=cmd_next)

    p = sub.add_parser("stage", help="change a stage's state")
    p.add_argument("project")
    p.add_argument("stage", choices=stage_names())
    p.add_argument("action", choices=["start", "done", "fail", "reset"])
    p.add_argument("--note")
    p.add_argument("--force", action="store_true", help="start even if dependencies or gates are not satisfied")
    p.set_defaults(func=cmd_stage)

    p = sub.add_parser("approve", help="record the user's explicit approval of a gate")
    p.add_argument("project")
    p.add_argument("gate", choices=gate_names())
    p.add_argument("--note")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("request-changes", help="record that the user asked for changes at a gate")
    p.add_argument("project")
    p.add_argument("gate", choices=gate_names())
    p.add_argument("--note", required=True)
    p.set_defaults(func=cmd_request_changes)

    p = sub.add_parser("log", help="append a note to the production log")
    p.add_argument("project")
    p.add_argument("message")
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("experiment", help="experiment registry: experiments/<EXP-NNNN>-<slug>/experiment.json")
    esub = p.add_subparsers(dest="action", required=True)
    e = esub.add_parser("new", help="open a new experiment record (status proposed)")
    e.add_argument("--title", required=True)
    e.add_argument("--area", required=True, choices=["storytelling", "visual", "animation_tools", "audio", "efficiency",
                                                     "youtube_performance", "tooling", "other"])
    e.add_argument("--hypothesis", required=True, help="measurable expectation")
    e.add_argument("--variable", required=True, help="the one major variable changed")
    e.add_argument("--existing", required=True, help="the current workflow")
    e.add_argument("--alternative", required=True, help="what is tried instead")
    e.add_argument("--project", help="test project slug or sample")
    e.add_argument("--by", choices=["claude_code", "hermes", "user"], default="claude_code")
    e = esub.add_parser("list", help="registry table (add --open for unfinished ones)")
    e.add_argument("--open", action="store_true")
    e.add_argument("--json", action="store_true")
    esub.add_parser("check", help="schema + cross-record checks; exit 1 on errors")
    for verb in ("approve", "reject"):
        e = esub.add_parser(verb, help=f"record the user's explicit {verb} (only after their answer in chat)")
        e.add_argument("id")
        e.add_argument("--note", required=True, help="the user's words")
    p.set_defaults(func=cmd_experiment)

    p = sub.add_parser("review", help="studio-wide activity, failures, bottlenecks, costs and open experiments (read-only)")
    p.add_argument("--period", choices=["day", "week", "month", "all"], default="day")
    p.add_argument("--since", help="ISO date or date-time (overrides --period)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--write", action="store_true", help="also save output/reports/reviews/<date>_<period>.json + .md")
    p.add_argument("--output-root", help="output folder (default: output/)")
    p.set_defaults(func=cmd_review)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    get_logger(verbose=args.verbose)
    try:
        return args.func(args)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
