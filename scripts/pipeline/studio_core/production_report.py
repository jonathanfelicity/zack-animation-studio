"""Production report: measured stage time, gate waits, render times, billed costs and QC result.

Sources: project.json (stage start/finish, approvals), logs/costs.jsonl (one JSON object per billed call,
format in docs/architecture/media-contracts.md), render/render.json, qc/qc_report.json, edit/edit.json.
Only measured numbers are reported; anything not recorded says "not recorded".
Layout: .claude/skills/production-manager/templates/production-report.md.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from .jsonio import load_json, now_iso
from .paths import OUTPUT_DIR, StudioError
from .project import Project, gate_defs

COSTS_REL = "logs/costs.jsonl"


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def read_costs(project_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Entries of logs/costs.jsonl and the problems found (bad lines are reported, never guessed)."""
    path = project_dir / COSTS_REL
    entries: list[dict[str, Any]] = []
    problems: list[str] = []
    if not path.is_file():
        return entries, problems
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"line {n}: invalid JSON ({exc.msg})")
            continue
        if not isinstance(obj, dict) or "service" not in obj:
            problems.append(f"line {n}: not a cost record (needs at least 'service')")
            continue
        entries.append(obj)
    return entries, problems


def summarize_costs(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for e in entries:
        key = (str(e.get("service")), str(e.get("unit") or "units"))
        g = groups.setdefault(key, {"service": key[0], "unit": key[1], "calls": 0, "ok_calls": 0, "failed_calls": 0,
                                    "units_ok": 0.0, "units_all": 0.0, "estimated_credits": 0.0, "credits_recorded": 0, "operations": set()})
        g["calls"] += 1
        units = float(e.get("units") or 0)
        g["units_all"] += units
        if e.get("status", "ok") == "ok":
            g["ok_calls"] += 1
            g["units_ok"] += units
        else:
            g["failed_calls"] += 1
        if isinstance(e.get("estimated_credits"), (int, float)):
            g["estimated_credits"] += float(e["estimated_credits"])
            g["credits_recorded"] += 1
        if e.get("operation"):
            g["operations"].add(str(e["operation"]))
    out = []
    for g in groups.values():
        g["operations"] = sorted(g["operations"])
        if not g["credits_recorded"]:
            g["estimated_credits"] = None
        out.append(g)
    return sorted(out, key=lambda g: (g["service"], g["unit"]))


def build(project: Project) -> dict[str, Any]:
    d = project.dir
    rows = project.timing()
    gates = []
    for gate, gdef in gate_defs().items():
        appr = project.data["approvals"].get(gate, {"status": "pending"})
        producer = project.state(gdef["produced_by"])
        requested = producer.get("finished_at") if producer.get("status") == "done" else None
        waited = None
        if appr.get("status") == "approved" and _parse(requested) and _parse(appr.get("at")):
            waited = max(0.0, (_parse(appr["at"]) - _parse(requested)).total_seconds())
        gates.append({"gate": gate, "status": project.gate_status(gate), "requested_at": requested, "approved_at": appr.get("at"), "waited_s": waited})
    render = []
    if (d / "render/render.json").is_file():
        try:
            rd = load_json(d / "render/render.json")
            for sc in rd.get("scenes", []):
                render.append({k: sc.get(k) for k in ("scene_id", "status", "frames_rendered", "frames_expected", "render_time_s", "avg_frame_s", "peak_memory_mb", "attempts")} | {"preset": rd.get("preset")})
        except StudioError:
            pass
    entries, cost_problems = read_costs(d)
    qc = None
    if (d / "qc/qc_report.json").is_file():
        try:
            q = load_json(d / "qc/qc_report.json")
            qc = {"verdict": q.get("verdict"), "deliverable": q.get("deliverable"), "updated_at": q.get("meta", {}).get("updated_at")}
        except StudioError:
            pass
    deliverables = []
    if (d / "edit/edit.json").is_file():
        try:
            for o in load_json(d / "edit/edit.json").get("outputs", []):
                deliverables.append({"name": o["name"], "file": o["file"], "status": o["status"], "exists": (d / o["file"]).is_file(), "measured": o.get("measured")})
        except StudioError:
            pass
    retakes = [{"stage": r["stage"], "attempts": r["attempts"], "status": r["status"], "note": project.state(r["stage"]).get("note", "")}
               for r in rows if r["attempts"] > 1 or r["status"] == "failed"]
    return {
        "slug": project.slug, "title": project.data["title"], "brief": project.data["brief"], "generated_at": now_iso(),
        "stages": rows, "stage_seconds_total": sum(r.get("seconds") or 0 for r in rows),
        "gates": gates, "render": render, "costs": summarize_costs(entries), "cost_calls": len(entries), "cost_log_problems": cost_problems,
        "qc": qc, "deliverables": deliverables, "retakes": retakes,
    }


def _mins(secs: float | None) -> str:
    return f"{secs / 60:.1f} min" if secs is not None else "not recorded"


def render_markdown(data: dict[str, Any]) -> str:
    b = data["brief"]
    qc = data["qc"] or {}
    L = [
        f"# {data['title']} (`{data['slug']}`): production report",
        "",
        f"**Generated:** {data['generated_at']} · **Target:** {b['duration_target_s']} s · **Format:** {b['resolution']['width']}×{b['resolution']['height']} @ {b['fps']} fps · "
        f"**QC:** {qc.get('verdict', 'not run')}",
        "",
        "## Time",
        "",
        "| Stage | Status | Attempts | Measured time |",
        "|---|---|---|---|",
    ]
    L += [f"| {r['stage']} | {r['label']} | {r['attempts']} | {_mins(r.get('seconds'))} |" for r in data["stages"]]
    L += ["", f"Measured stage time: {data['stage_seconds_total'] / 60:.1f} min. This is wall time between the last start and done of each stage, so it includes idle time.", "",
          "| Gate | Status | Requested (producer done) | Approved | Waited |", "|---|---|---|---|---|"]
    L += [f"| {g['gate']} | {g['status']} | {g['requested_at'] or '–'} | {g['approved_at'] or '–'} | {_mins(g['waited_s']) if g['waited_s'] is not None else '–'} |" for g in data["gates"]]
    L += ["", "## Render", ""]
    if data["render"]:
        L += ["| Scene | Preset | Status | Frames | Avg s/frame | Render time | Peak memory | Attempts |", "|---|---|---|---|---|---|---|---|"]
        for r in data["render"]:
            L.append(f"| {r['scene_id']} | {r['preset']} | {r['status']} | {r['frames_rendered']}/{r['frames_expected']} | {r['avg_frame_s'] if r['avg_frame_s'] is not None else 'not recorded'} | "
                     f"{_mins(r['render_time_s']) if r['render_time_s'] is not None else 'not recorded'} | {r['peak_memory_mb'] if r['peak_memory_mb'] is not None else 'not recorded'} | {r['attempts']} |")
    else:
        L.append("No render manifest (render/render.json) yet.")
    L += ["", "## Costs", ""]
    if data["costs"]:
        L += ["| Service | Unit | Calls (ok / failed) | Units billed (ok calls) | Estimated credits | Operations |", "|---|---|---|---|---|---|"]
        for c in data["costs"]:
            credits = f"{c['estimated_credits']:g}" if c["estimated_credits"] is not None else "not recorded"
            L.append(f"| {c['service']} | {c['unit']} | {c['calls']} ({c['ok_calls']} / {c['failed_calls']}) | {c['units_ok']:g} | {credits} | {', '.join(c['operations'])} |")
        L.append("")
        L.append("Source: `logs/costs.jsonl` (one line per billed call). Credits are the estimate recorded at call time, not an invoice.")
    else:
        L.append("No billed calls recorded in `logs/costs.jsonl`.")
    if data["cost_log_problems"]:
        L += ["", "Cost log problems (lines skipped): " + "; ".join(data["cost_log_problems"])]
    L += ["", "Free/local tools: Blender, FFmpeg, Python (no cost).", "", "## Deliverables", ""]
    if data["deliverables"]:
        L += ["| Output | File | Status | Exists | Measured |", "|---|---|---|---|---|"]
        L += [f"| {o['name']} | `{o['file']}` | {o['status']} | {'yes' if o['exists'] else 'no'} | {json.dumps(o['measured']) if o['measured'] else 'not recorded'} |" for o in data["deliverables"]]
    else:
        L.append("No edit manifest yet.")
    L += ["", "## Retakes and issues", ""]
    L += [f"- {r['stage']}: {r['status']}, {r['attempts']} attempt(s)" + (f": {r['note']}" if r["note"] else "") for r in data["retakes"]] or ["- None recorded."]
    L += ["", "## Lessons for the next production", "", "- (filled in by the production manager with the user)", ""]
    return "\n".join(L)


def write(project: Project, output_root: Path | None = None) -> list[Path]:
    """Write projects/<slug>/production_report.md and <output_root>/reports/<slug>.md. Returns both paths."""
    text = render_markdown(build(project))
    root = output_root or OUTPUT_DIR
    targets = [project.dir / "production_report.md", root / "reports" / f"{project.slug}.md"]
    for t in targets:
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_text(text, encoding="utf-8")
    return targets


def cost_totals_by_service(data: dict[str, Any]) -> dict[str, Any]:
    totals: dict[str, Any] = defaultdict(dict)
    for c in data["costs"]:
        totals[c["service"]][c["unit"]] = {"units_ok": c["units_ok"], "estimated_credits": c["estimated_credits"], "calls": c["calls"]}
    return dict(totals)
