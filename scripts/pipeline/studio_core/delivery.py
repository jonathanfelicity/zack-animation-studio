"""Final delivery: copy the approved deliverables into output/final/<slug>/ with a sha256 manifest.

Refuses unless the final gate is approved (hash-bound to qc/qc_report.json), the qc stage is cleanly done
with a passing report and no failed blocker, and the QC'd video still has the hash QC measured. Copies the
video(s), SRT, CREDITS.md, research pack, QC report, production report and the production JSON.
Never uploads, schedules or publishes anything (.claude/rules/secrets-and-costs.md).
"""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import asset_usage, production_report, schemas
from .jsonio import load_json, now_iso, sha256_file, write_json_atomic
from .paths import OUTPUT_DIR, StudioError
from .project import PASSING_VERDICTS, Project, doc_outputs

CREDIT_GROUPS = (
    ("Characters and animation", ("character", "animation")),
    ("Environments, textures, HDRIs", ("environment", "texture", "hdri", "prop")),
    ("Sound effects and music", ("sfx", "ambience", "music")),
    ("Fonts", ("font",)),
)


def readiness_problems(project: Project) -> list[str]:
    """Every reason delivery must not happen now (empty list = ready)."""
    problems: list[str] = []
    gate = project.gate_status("final")
    if gate != "approved":
        problems.append(f"final gate is '{gate}': the user must watch the video and approve it (studio.py approve {project.slug} final --note \"<their words>\")")
    if not project.is_clean_done("qc"):
        flags = project.stage_flags("qc")
        problems.append(f"qc stage is not cleanly done (status {project.state('qc')['status']}{'; ' + '; '.join(flags) if flags else ''})")
    qc_path = project.dir / "qc/qc_report.json"
    if not qc_path.is_file():
        problems.append("qc/qc_report.json does not exist")
        return problems
    qc = load_json(qc_path)
    if qc.get("kind", "final") != "final":
        problems.append(f"qc/qc_report.json has kind '{qc.get('kind')}', expected 'final'")
    if qc.get("verdict") not in PASSING_VERDICTS:
        problems.append(f"QC verdict is '{qc.get('verdict')}'")
    blockers = [c["id"] for c in qc.get("checks", []) if c.get("severity") == "blocker" and c.get("status") in ("fail", "skipped")]
    if blockers:
        problems.append(f"QC blockers not passed: {', '.join(blockers)}")
    video = project.dir / qc.get("deliverable", "")
    if not video.is_file():
        problems.append(f"QC deliverable {qc.get('deliverable')} does not exist")
    elif not qc.get("deliverable_sha256"):
        problems.append("QC report has no deliverable_sha256, so the approved file cannot be verified")
    elif sha256_file(video) != qc["deliverable_sha256"]:
        problems.append(f"{qc['deliverable']} changed after QC (sha256 mismatch): re-run QC and ask for approval again")
    edit_path = project.dir / "edit/edit.json"
    if not edit_path.is_file():
        problems.append("edit/edit.json does not exist")
    else:
        outs = load_json(edit_path).get("outputs", [])
        done = [o for o in outs if o.get("status") == "done"]
        if not done:
            problems.append("edit.json has no output with status done")
        for o in done:
            if not (project.dir / o["file"]).is_file():
                problems.append(f"edit output {o['name']} ({o['file']}) does not exist")
        if qc.get("deliverable") not in {o["file"] for o in outs}:
            problems.append(f"QC deliverable {qc.get('deliverable')} is not an edit.json output")
    return problems


def build_credits(project: Project) -> tuple[str, list[str]]:
    """CREDITS.md text and the description-ready attribution lines."""
    docs, _ = project.load_docs()
    reg = asset_usage.registry()
    rows: dict[str, list[str]] = {title: [] for title, _ in CREDIT_GROUPS}
    attribution: list[str] = []
    for asset in asset_usage.used_assets(docs.data):
        origin, lic, entry = asset_usage.asset_licence(asset, reg)
        kind = (entry or {}).get("type", asset["kind"]) if origin == "registry" else asset["kind"]
        group = next((t for t, kinds in CREDIT_GROUPS if kind in kinds), "Sound effects and music")
        source = (entry or {}).get("source", {}) if entry else {}
        if lic is None:
            rows[group].append(f"| {asset['id']} | not registered | | | |")
            continue
        attr = lic.get("attribution_text") or ("not required" if not lic.get("attribution_required") else "MISSING attribution text")
        name = source.get("name") or ("studio-generated" if origin == "generated" else origin)
        rows[group].append(f"| {asset['id']} | {name} | {source.get('author', '')} | {lic.get('name')} | {attr} |")
        if lic.get("attribution_required") and lic.get("attribution_text"):
            attribution.append(lic["attribution_text"])
    nar = docs.data.get("narration") or {}
    voice = nar.get("voice") or {}
    lc = nar.get("license_check") or {}
    lines = [
        f"# Credits: {project.data['title']}",
        "",
        "Produced with an AI-assisted 3D pipeline (Blender, ElevenLabs, FFmpeg). Original story, script, characters and environments unless listed below.",
        "",
        "## Narration",
    ]
    if nar:
        when = (nar.get("meta") or {}).get("updated_at", "")[:10]
        lines.append(f"- Voice: {voice.get('voice_name') or voice.get('profile') or voice.get('voice_id', 'unknown')} "
                     f"({nar.get('provider')}, model {voice.get('model_id', 'unknown')}, plan {lc.get('plan', 'unknown')}, generated {when}). "
                     + ("Attribution required by the plan: credit ElevenLabs in the description." if lc.get("attribution_required") else "No attribution required by the plan."))
        if lc.get("attribution_required"):
            attribution.append("Voice generated with ElevenLabs (elevenlabs.io).")
    else:
        lines.append("- No narration document.")
    for title, _ in CREDIT_GROUPS:
        lines += ["", f"## {title}"]
        if rows[title]:
            lines += ["| Asset | Source | Author | Licence | Attribution |", "|---|---|---|---|---|"] + rows[title]
        else:
            lines.append("None used.")
    claims = (docs.data.get("claims") or {}).get("claims", [])
    lines += ["", "## Facts and sources"]
    for c in claims:
        srcs = "; ".join(" ".join(x for x in (s.get("publisher"), s.get("title"), s.get("url")) if x) for s in c.get("sources", []))
        lines.append(f"- {c['id']}: {c['claim']} Source: {srcs or 'none recorded'}")
    if not claims:
        lines.append("- No claim ledger.")
    lines += ["", "---", "Description-ready attribution lines (paste into the upload description):", "```"]
    lines += attribution or ["(none required)"]
    lines += ["```", ""]
    return "\n".join(lines), attribution


def _copy(src: Path, dest: Path, role: str, dest_root: Path, project_dir: Path, files: list[dict[str, Any]]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    entry = {"path": str(dest.relative_to(dest_root)), "role": role, "sha256": sha256_file(dest), "bytes": dest.stat().st_size}
    try:
        entry["source"] = str(src.resolve().relative_to(project_dir.resolve()))
    except ValueError:
        pass
    files.append(entry)


def deliver(project: Project, output_root: Path | None = None, replace: bool = False) -> dict[str, Any]:
    problems = readiness_problems(project)
    if problems:
        raise StudioError("Refusing to deliver:\n  - " + "\n  - ".join(problems))
    root = output_root or OUTPUT_DIR
    dest_root = root / "final" / project.slug
    if dest_root.exists() and any(dest_root.iterdir()):
        if not replace:
            raise StudioError(f"{dest_root} already holds a delivery. Ask the user, then re-run with --replace (the old folder is kept, renamed).")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest_root.rename(dest_root.with_name(f"{project.slug}.previous-{stamp}"))
    dest_root.mkdir(parents=True, exist_ok=True)
    pdir = project.dir
    qc = load_json(pdir / "qc/qc_report.json")
    edit = load_json(pdir / "edit/edit.json")
    files: list[dict[str, Any]] = []
    for o in edit["outputs"]:
        if o.get("status") == "done":
            _copy(pdir / o["file"], dest_root / Path(o["file"]).name, "video", dest_root, pdir, files)
    qc_video = next(f for f in files if f.get("source") == qc["deliverable"])
    if qc_video["sha256"] != qc["deliverable_sha256"]:
        raise StudioError("copied video does not match the QC'd hash; delivery folder left for inspection")
    srt_rel = (edit.get("captions") or {}).get("srt_file")
    if not srt_rel and (pdir / "edit/captions.json").is_file():
        srt_rel = load_json(pdir / "edit/captions.json").get("srt_file")
    if srt_rel and (pdir / srt_rel).is_file():
        _copy(pdir / srt_rel, dest_root / f"{project.slug}.srt", "captions", dest_root, pdir, files)
    for rel in ("qc/qc_report.md", "qc/qc_report.json"):
        if (pdir / rel).is_file():
            _copy(pdir / rel, dest_root / Path(rel).name, "qc_report", dest_root, pdir, files)
    for rel in ("research/claims.json", "research/report.md", "research/topic.json"):
        if (pdir / rel).is_file():
            _copy(pdir / rel, dest_root / rel, "research", dest_root, pdir, files)
    credits, attribution = build_credits(project)
    (dest_root / "CREDITS.md").write_text(credits, encoding="utf-8")
    files.append({"path": "CREDITS.md", "role": "credits", "sha256": sha256_file(dest_root / "CREDITS.md"), "bytes": (dest_root / "CREDITS.md").stat().st_size})
    report_paths = production_report.write(project, root)
    _copy(report_paths[0], dest_root / "production_report.md", "production_report", dest_root, pdir, files)
    for key, out in doc_outputs().items():
        src = pdir / out["path"]
        if src.is_file():
            _copy(src, dest_root / "production_data" / out["path"], "production_data", dest_root, pdir, files)
    approval = project.data["approvals"]["final"]
    manifest: dict[str, Any] = {
        "meta": {"schema": "delivery", "version": 1, "project": project.slug, "created_by": "studio.py deliver", "created_at": now_iso(), "updated_at": now_iso()},
        "slug": project.slug, "title": project.data["title"], "delivered_at": now_iso(),
        "final_approval": {k: approval[k] for k in ("at", "note", "artifact_hash") if k in approval},
        "qc": {"verdict": qc["verdict"], "deliverable": qc["deliverable"], "deliverable_sha256": qc["deliverable_sha256"]},
        "files": files, "attribution_lines": attribution, "published": False,
        "notes": "Local delivery only. Upload and publishing are the user's own actions.",
    }
    errors = schemas.validate(manifest, "delivery")
    if errors:
        raise StudioError("delivery manifest is invalid:\n  " + "\n  ".join(errors[:10]))
    write_json_atomic(dest_root / "manifest.json", manifest)
    manifest["_dest"] = str(dest_root)
    manifest["_report"] = str(report_paths[1])
    return manifest
