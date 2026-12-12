"""Studio review: what happened across all projects and experiments in a period (read-only).

The shared data feed for the scheduled reviews (daily, weekly, monthly, after a video). It reports
only what the logs, project state, render records, QC reports and the experiment registry say.
Judgements (what to improve, which tool to try) are left to whoever reads it.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import experiments
from .jsonio import load_json, now_iso, write_json_atomic
from .paths import OUTPUT_DIR, PROJECTS_DIR, StudioError
from .production_report import _parse, read_costs, summarize_costs
from .project import Project, gate_defs

PERIOD_DAYS = {"day": 1, "week": 7, "month": 30}
GATE_WAIT_FLAG_DAYS = 2


def window(period: str, since: str | None = None, now: datetime | None = None) -> tuple[datetime, datetime]:
    until = now or datetime.now(timezone.utc)
    if since:
        start = _parse(since if "T" in since else since + "T00:00:00Z")
        if start is None:
            raise StudioError(f"--since '{since}' is not an ISO date or date-time")
        return start, until
    if period == "all":
        return datetime(1970, 1, 1, tzinfo=timezone.utc), until
    return until - timedelta(days=PERIOD_DAYS[period]), until


def _events(project_dir: Path, start: datetime, end: datetime) -> tuple[list[dict[str, Any]], list[str]]:
    path = project_dir / "logs" / "events.jsonl"
    out, problems = [], []
    if not path.is_file():
        return out, problems
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            problems.append(f"logs/events.jsonl line {n}: invalid JSON")
            continue
        at = _parse(ev.get("at"))
        if at and start <= at <= end:
            out.append(ev)
    return out, problems


def _project_review(project_dir: Path, start: datetime, end: datetime, now: datetime) -> dict[str, Any]:
    project = Project(project_dir)
    evs, problems = _events(project_dir, start, end)
    counts: dict[str, int] = {}
    for ev in evs:
        counts[ev["event"]] = counts.get(ev["event"], 0) + 1
    renders = []
    for ev in evs:
        if ev["event"] != "render_scene":
            continue
        n = ev.get("frames_this_run") or 0
        renders.append({"at": ev["at"], "scene": ev.get("scene"), "kind": ev.get("render_kind"), "status": ev.get("status"),
                        "frames_this_run": n, "wall_s": ev.get("wall_s"),
                        "s_per_frame": round(ev["wall_s"] / n, 3) if n and isinstance(ev.get("wall_s"), (int, float)) else None})
    entries, cost_problems = read_costs(project_dir)
    in_window = [e for e in entries if (t := _parse(e.get("ts"))) and start <= t <= end]
    rows = project.timing()
    gates_waiting = []
    for gate, gdef in gate_defs().items():
        status = project.gate_status(gate)
        producer = project.state(gdef["produced_by"])
        if status in ("pending", "void", "changes_requested") and producer.get("status") == "done":
            asked = _parse(producer.get("finished_at"))
            days = round((now - asked).total_seconds() / 86400, 1) if asked else None
            gates_waiting.append({"gate": gate, "status": status, "since": producer.get("finished_at"), "days": days})
    qc = None
    if (project_dir / "qc/qc_report.json").is_file():
        try:
            q = load_json(project_dir / "qc/qc_report.json")
            qc = {"verdict": q.get("verdict"), "deliverable": q.get("deliverable"), "updated_at": (q.get("meta") or {}).get("updated_at"),
                  "failed_blockers": [c["id"] for c in q.get("checks", []) if c.get("severity") == "blocker" and c.get("status") == "fail"],
                  "failed_majors": [c["id"] for c in q.get("checks", []) if c.get("severity") == "major" and c.get("status") == "fail"]}
        except StudioError as exc:
            problems.append(f"qc/qc_report.json: {exc}")
    return {
        "slug": project.slug, "title": project.data.get("title"),
        "active": bool(evs),
        "events": counts,
        "stages": {"failed": [r["stage"] for r in rows if r["status"] == "failed"],
                   "in_progress": [r["stage"] for r in rows if r["status"] == "in_progress"],
                   "retakes": [{"stage": r["stage"], "attempts": r["attempts"]} for r in rows if r["attempts"] > 1],
                   "done": sum(1 for r in rows if r["status"] == "done"), "total": len(rows)},
        "stage_failures_in_period": [{"at": e["at"], "stage": e.get("stage"), "note": e.get("note")} for e in evs if e["event"] == "stage_failed"],
        "renders": renders,
        "costs": summarize_costs(in_window),
        "gates_waiting": gates_waiting,
        "qc": qc,
        "notes": [{"at": e["at"], "message": e.get("message")} for e in evs if e["event"] == "note"],
        "problems": problems + cost_problems,
    }


def build(period: str = "day", since: str | None = None, projects_dir: Path = PROJECTS_DIR,
          experiments_root: Path | None = None, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    start, end = window(period, since, now)
    projects = []
    problems = []
    for pj in sorted(p.parent for p in projects_dir.glob("*/project.json")):
        try:
            projects.append(_project_review(pj, start, end, now))
        except StudioError as exc:
            problems.append(f"{pj.name}: {exc}")
    exp_rows = experiments.summary(experiments_root)
    exp_checks = experiments.check(experiments_root)
    findings: list[dict[str, str]] = []
    for p in projects:
        for st in p["stages"]["failed"]:
            findings.append({"kind": "failure", "project": p["slug"], "text": f"stage {st} is failed"})
        for r in p["renders"]:
            if r["status"] != "done":
                findings.append({"kind": "failure", "project": p["slug"], "text": f"{r['kind']} render of {r['scene']} ended {r['status']}"})
        if p["qc"] and p["qc"]["verdict"] == "fail":
            findings.append({"kind": "failure", "project": p["slug"],
                             "text": f"QC fails: blockers {', '.join(p['qc']['failed_blockers']) or 'none'}; majors {', '.join(p['qc']['failed_majors']) or 'none'}"})
        for rt in p["stages"]["retakes"]:
            findings.append({"kind": "bottleneck", "project": p["slug"], "text": f"stage {rt['stage']} took {rt['attempts']} attempts"})
        timed = [r for r in p["renders"] if r["s_per_frame"] is not None]
        if timed:
            slow = max(timed, key=lambda r: r["s_per_frame"])
            findings.append({"kind": "bottleneck", "project": p["slug"],
                             "text": f"slowest render in period: {slow['kind']} {slow['scene']} at {slow['s_per_frame']} s/frame"})
        for g in p["gates_waiting"]:
            if g["days"] is not None and g["days"] >= GATE_WAIT_FLAG_DAYS:
                findings.append({"kind": "waiting_on_user", "project": p["slug"], "text": f"gate {g['gate']} {g['status']} for {g['days']} days"})
        for c in p["costs"]:
            credits = f" (~{c['estimated_credits']:g} credits)" if c["estimated_credits"] is not None else ""
            findings.append({"kind": "cost", "project": p["slug"], "text": f"{c['service']}: {c['units_ok']:g} {c['unit']} in {c['ok_calls']} ok call(s){credits}"})
    for row in exp_rows:
        if row.get("open"):
            findings.append({"kind": "experiment", "project": "-", "text": f"{row['id']} open ({row['status']}): {row['title']}"})
    for level, rel, msg in exp_checks:
        findings.append({"kind": "experiment", "project": "-", "text": f"{level}: {rel}: {msg}"})
    return {
        "schema": "studio_review", "generated_at": now_iso(), "period": period if not since else "since",
        "from": start.isoformat().replace("+00:00", "Z"), "to": end.isoformat().replace("+00:00", "Z"),
        "projects": projects, "active_projects": [p["slug"] for p in projects if p["active"]],
        "experiments": exp_rows, "experiment_problems": [{"level": lv, "file": f, "message": m} for lv, f, m in exp_checks],
        "findings": findings, "problems": problems,
        "not_covered": ["YouTube performance: only analytics/videos/*.json imports count; nothing here reads the channel",
                        "Quality judgements: see each project's QC report and the human review"],
    }


def render_markdown(data: dict[str, Any]) -> str:
    lines = [f"# Studio review ({data['period']}): {data['from'][:16]} → {data['to'][:16]} UTC", "",
             f"Generated {data['generated_at']} by `studio.py review`. Facts from logs and project files only.", ""]
    lines += ["## Findings", ""]
    if data["findings"]:
        for kind in ("failure", "bottleneck", "waiting_on_user", "cost", "experiment"):
            items = [f for f in data["findings"] if f["kind"] == kind]
            if items:
                lines.append(f"**{kind.replace('_', ' ')}**")
                lines += [f"- {f['project']}: {f['text']}" if f["project"] != "-" else f"- {f['text']}" for f in items]
                lines.append("")
    else:
        lines += ["Nothing to report in this period.", ""]
    lines += ["## Projects", "", "| Project | Active | Stages done | Failed | Retakes | QC | Gates waiting |", "|---|---|---|---|---|---|---|"]
    for p in data["projects"]:
        qc = p["qc"]["verdict"] if p["qc"] else "–"
        gates = ", ".join(g["gate"] for g in p["gates_waiting"]) or "–"
        retakes = ", ".join(f"{r['stage']}×{r['attempts']}" for r in p["stages"]["retakes"]) or "–"
        lines.append(f"| {p['slug']} | {'yes' if p['active'] else 'no'} | {p['stages']['done']}/{p['stages']['total']} | "
                     f"{', '.join(p['stages']['failed']) or '–'} | {retakes} | {qc} | {gates} |")
    lines += ["", "## Experiments", ""]
    if data["experiments"]:
        lines += ["| Id | Status | Runs | Recommendation | Approval | Title |", "|---|---|---|---|---|---|"]
        lines += [f"| {e['id']} | {e['status']} | {e.get('runs', '–')} | {e.get('recommendation') or '–'} | {e.get('approval') or '–'} | {e['title']} |"
                  for e in data["experiments"]]
    else:
        lines.append("No experiments registered.")
    if data["problems"]:
        lines += ["", "## Problems reading the studio", ""] + [f"- {p}" for p in data["problems"]]
    lines += ["", "## Not covered", ""] + [f"- {n}" for n in data["not_covered"]]
    return "\n".join(lines) + "\n"


def write(data: dict[str, Any], output_root: Path | None = None) -> list[Path]:
    folder = (output_root or OUTPUT_DIR) / "reports" / "reviews"
    stem = f"{data['to'][:10]}_{data['period']}"
    jpath, mpath = folder / f"{stem}.json", folder / f"{stem}.md"
    write_json_atomic(jpath, data)
    mpath.write_text(render_markdown(data), encoding="utf-8")
    return [jpath, mpath]
