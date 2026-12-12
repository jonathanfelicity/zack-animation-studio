"""Diagnose interrupted or broken work in a project and list the exact recovery commands.

Read-only: it never changes stage state, never marks anything done and never deletes files. Render
recovery uses the resumable runner (scripts/rendering/render_scene.py, overwrite off + placeholders on),
which removes zero-byte placeholders itself before resuming.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .jsonio import load_json
from .paths import StudioError
from .project import Project, stage_def, stage_names

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
RENDER_MANIFESTS = (("render/render.json", "final", "render"), ("render/preview.json", "preview", "preview"))


def _compress(nums: list[int]) -> str:
    if not nums:
        return ""
    parts, start, prev = [], nums[0], nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        parts.append(f"{start}" if start == prev else f"{start}–{prev}")
        start = prev = n
    parts.append(f"{start}" if start == prev else f"{start}–{prev}")
    return ", ".join(parts)


def _frame_state(path: Path) -> str:
    size = path.stat().st_size
    if size == 0:
        return "zero_byte"
    with open(path, "rb") as fh:
        if fh.read(8) != PNG_SIGNATURE:
            return "invalid"
        fh.seek(max(0, size - 12))
        return "ok" if b"IEND" in fh.read(12) else "invalid"


def scan_frames(frames_dir: Path, expected: int) -> dict[str, Any]:
    files = {int(p.stem): p for p in frames_dir.glob("*.png") if p.stem.isdigit()} if frames_dir.is_dir() else {}
    states = {n: _frame_state(p) for n, p in files.items()}
    good = sorted(n for n, s in states.items() if s == "ok")
    first = 1
    missing = sorted(set(range(first, first + expected)) - set(good))
    return {"on_disk": len(files), "good": len(good), "zero_byte": sorted(n for n, s in states.items() if s == "zero_byte"),
            "invalid": sorted(n for n, s in states.items() if s == "invalid"), "missing": missing}


def diagnose(project: Project) -> dict[str, Any]:
    slug = project.slug
    studio = "uv run scripts/pipeline/studio.py"
    findings: list[dict[str, Any]] = []

    for name in stage_names():
        st = project.state(name)
        skill = stage_def(name)["skill"]
        if st["status"] == "in_progress":
            findings.append({
                "kind": "stage_running", "stage": name,
                "detail": f"'{name}' is marked running since {st.get('started_at', '?')} ({skill}). If no process is still working on it, it was interrupted.",
                "commands": [f"# finish the {skill} work for '{name}', then:", f"{studio} validate {slug} --stage {name}",
                             f"{studio} stage {slug} {name} done --note \"resumed after interruption\"",
                             f"# or start over: {studio} stage {slug} {name} reset"],
            })
        elif st["status"] == "failed":
            findings.append({
                "kind": "stage_failed", "stage": name, "detail": f"'{name}' failed: {st.get('note', 'no note')} ({skill}).",
                "commands": [f"# fix the cause with {skill}, then:", f"{studio} stage {slug} {name} start"],
            })
        flags = project.stage_flags(name)
        if flags:
            findings.append({
                "kind": "stage_stale", "stage": name, "detail": f"'{name}' is done but " + "; ".join(flags) + ".",
                "commands": [f"# redo '{name}' with {skill} (downstream stages follow), starting with:", f"{studio} stage {slug} {name} start"],
            })

    for rel, kind, stage in RENDER_MANIFESTS:
        path = project.dir / rel
        if not path.is_file():
            continue
        try:
            manifest = load_json(path)
        except StudioError as exc:
            findings.append({"kind": "render_manifest_invalid", "stage": stage, "detail": str(exc), "commands": [f"{studio} validate {slug} --stage {stage}"]})
            continue
        for sc in manifest.get("scenes", []):
            scan = scan_frames(project.dir / sc["frames_dir"], sc["frames_expected"])
            started = scan["on_disk"] > 0 or sc.get("frames_rendered", 0) > 0 or sc.get("status") in ("rendering", "partial", "failed")
            incomplete = sc.get("status") != "done" or scan["missing"] or scan["zero_byte"] or scan["invalid"]
            if not (started and incomplete):
                continue
            parts = [f"{kind} render of {sc['scene_id']}: manifest says {sc.get('status')} {sc.get('frames_rendered', 0)}/{sc['frames_expected']}, "
                     f"{scan['good']} valid frame(s) on disk"]
            if scan["zero_byte"]:
                parts.append(f"zero-byte placeholders {_compress(scan['zero_byte'])} (render killed mid-frame)")
            if scan["invalid"]:
                parts.append(f"truncated/unreadable frames {_compress(scan['invalid'])}")
            if scan["missing"] and len(scan["missing"]) < sc["frames_expected"]:
                parts.append(f"missing frames {_compress(scan['missing'])}")
            if sc.get("status") == "done" and (scan["missing"] or scan["zero_byte"] or scan["invalid"]):
                parts.append("the manifest claims done but the frames on disk disagree")
            findings.append({
                "kind": "render_incomplete", "stage": stage, "scene_id": sc["scene_id"], "detail": "; ".join(parts) + ".",
                "frames": {k: _compress(v) for k, v in scan.items() if isinstance(v, list)} | {"good": scan["good"], "expected": sc["frames_expected"]},
                "commands": [f"uv run scripts/rendering/render_scene.py --project {slug} --scene {sc['scene_id']} --kind {kind}"],
            })

    nar_path = project.dir / "narration/narration.json"
    if nar_path.is_file():
        try:
            nar = load_json(nar_path)
            bad = [s["id"] for s in nar.get("segments", []) if s.get("status") != "ok" or not (project.dir / s["file"]).is_file()]
            if bad:
                findings.append({"kind": "narration_incomplete", "stage": "narration",
                                 "detail": f"Narration segments not ok or missing on disk: {', '.join(bad)}.",
                                 "commands": [f"# elevenlabs-voice-director: regenerate only {', '.join(bad)} (check the cost first), then rebuild plans/timeline.json"]})
        except StudioError:
            pass
    edit_path = project.dir / "edit/edit.json"
    if edit_path.is_file():
        try:
            outs = [o for o in load_json(edit_path).get("outputs", []) if o.get("status") == "failed" or (o.get("status") == "done" and not (project.dir / o["file"]).is_file())]
            if outs:
                findings.append({"kind": "edit_incomplete", "stage": "assembly", "detail": "Export(s) failed or missing: " + ", ".join(o["name"] for o in outs) + ".",
                                 "commands": [f"# video-editor: re-run the assembly for {', '.join(o['name'] for o in outs)}, then re-run QC: {studio} qc {slug}"]})
        except StudioError:
            pass

    runnable, awaiting = project.next_stages()
    return {"slug": slug, "findings": findings, "runnable": runnable, "awaiting_approval": awaiting}


def format_text(diag: dict[str, Any]) -> str:
    lines = [f"Recovery check for {diag['slug']}: {len(diag['findings'])} finding(s). Nothing was changed."]
    for i, f in enumerate(diag["findings"], 1):
        where = f["stage"] + (f" {f['scene_id']}" if f.get("scene_id") else "")
        lines += ["", f"{i}. [{f['kind']}] {where}: {f['detail']}"]
        lines += [f"     {c}" for c in f["commands"]]
    lines.append("")
    if diag["awaiting_approval"]:
        lines.append(f"Awaiting user approval: {', '.join(diag['awaiting_approval'])}")
    lines.append(f"Runnable now: {', '.join(diag['runnable']) if diag['runnable'] else 'nothing'}")
    return "\n".join(lines)
