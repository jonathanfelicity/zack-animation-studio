"""Project state: creation, stage transitions, approvals, staleness and scheduling."""
from __future__ import annotations

import copy
import shutil
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import schemas
from .crosscheck import ERROR, Docs, Issue, run_all
from .jsonio import load_json, now_iso, sha256_file, sha256_json, write_json_atomic
from .paths import CONFIG_DIR, PROJECT_SUBDIRS, PROJECTS_DIR, STAGE_TEMPLATES_DIR, StudioError

PROJECT_FILE = "project.json"
DURATION_RANGE = (15, 900)
PASSING_VERDICTS = ("pass", "pass_with_warnings")
GATE_SATISFIED = ("approved", "not_required")
STATUS_LABEL = {
    "pending": "Pending",
    "in_progress": "Running",
    "done": "Completed",
    "failed": "Failed",
    "skipped": "Skipped",
}


@lru_cache(maxsize=1)
def pipeline() -> dict[str, Any]:
    return load_json(CONFIG_DIR / "pipeline.json")


@lru_cache(maxsize=1)
def studio_config() -> dict[str, Any]:
    return load_json(CONFIG_DIR / "studio.json")


def stage_names() -> list[str]:
    return list(pipeline()["display_order"])


def gate_defs() -> dict[str, dict[str, Any]]:
    return pipeline()["gates"]


def gate_names() -> list[str]:
    return list(gate_defs())


def stage_def(stage: str) -> dict[str, Any]:
    stages = pipeline()["stages"]
    if stage not in stages:
        raise StudioError(f"Unknown stage '{stage}'. Stages: {', '.join(stage_names())}")
    return stages[stage]


def output_hash(project_dir: Path, project: dict[str, Any], rel: str) -> str | None:
    """Hash of a stage output. project.json is represented by its brief only, so state updates don't look like content changes."""
    if rel == PROJECT_FILE:
        return sha256_json(project["brief"])
    path = project_dir / rel
    return sha256_file(path) if path.is_file() else None


def doc_key(out: dict[str, Any]) -> str | None:
    """Document key of a stage output: explicit 'key', else its schema name (None for non-JSON outputs)."""
    return out.get("key") or out["schema"]


def doc_outputs() -> dict[str, dict[str, str]]:
    """document key -> {"schema", "path"} for every schema-backed stage output."""
    mapping: dict[str, dict[str, str]] = {}
    for stage in pipeline()["stages"].values():
        for out in stage["outputs"]:
            if out["schema"]:
                mapping[doc_key(out)] = {"schema": out["schema"], "path": out["path"]}
    return mapping


def stage_doc_keys(stage: str) -> set[str]:
    return {doc_key(o) for o in stage_def(stage)["outputs"] if o["schema"]}


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass
class StageView:
    name: str
    skill: str
    status: str
    label: str
    flags: list[str]
    note: str


class Project:
    def __init__(self, project_dir: Path) -> None:
        self.dir = project_dir
        self.path = project_dir / PROJECT_FILE
        if not self.path.is_file():
            raise StudioError(f"{project_dir} has no {PROJECT_FILE}")
        self.data: dict[str, Any] = load_json(self.path)
        errors = schemas.validate(self.data, "project")
        if errors:
            raise StudioError(f"{self.path} is invalid:\n  " + "\n  ".join(errors))

    @property
    def slug(self) -> str:
        return self.data["slug"]

    def save(self) -> None:
        self.data["meta"]["updated_at"] = now_iso()
        errors = schemas.validate(self.data, "project")
        if errors:
            raise StudioError("Refusing to save an invalid project.json:\n  " + "\n  ".join(errors))
        write_json_atomic(self.path, self.data)

    def state(self, stage: str) -> dict[str, Any]:
        stage_def(stage)
        return self.data["stages"].setdefault(stage, {"status": "pending", "attempts": 0})

    def load_docs(self) -> tuple[Docs, dict[str, list[str]]]:
        """Load every existing schema-backed document. Returns docs that are schema-valid and per-doc schema errors."""
        data: dict[str, Any] = {}
        paths: dict[str, Path] = {}
        errors: dict[str, list[str]] = {}
        for key, out in doc_outputs().items():
            path = self.dir / out["path"]
            paths[key] = path
            if not path.is_file():
                continue
            errs = schemas.validate_file(path, out["schema"])
            if errs:
                errors[key] = errs
            else:
                data[key] = load_json(path)
        return Docs(self.dir, data, paths), errors

    def validate(self) -> tuple[dict[str, list[str]], list[Issue]]:
        docs, schema_errors = self.load_docs()
        meta_issues: list[Issue] = []
        outputs = doc_outputs()
        for key, doc in docs.data.items():
            meta = doc.get("meta", {})
            schema = outputs[key]["schema"]
            if meta.get("schema") != schema:
                meta_issues.append(Issue(ERROR, "meta_schema", f"meta.schema is '{meta.get('schema')}', expected '{schema}'", (key,)))
            if key != "project" and meta.get("project") != self.slug:
                meta_issues.append(Issue(ERROR, "meta_project", f"meta.project is '{meta.get('project')}', expected '{self.slug}'", (key,)))
        return schema_errors, meta_issues + run_all(docs)

    # ----- gates -------------------------------------------------------
    def _approval(self, gate: str) -> dict[str, Any]:
        return self.data["approvals"].get(gate, {"status": "pending"})

    def _gate_not_required(self, gate: str) -> bool:
        """True when the gate's not_required_when condition holds on a cleanly finished artifact."""
        gdef = gate_defs()[gate]
        cond = gdef.get("not_required_when")
        if not cond or not self.is_clean_done(gdef["produced_by"]):
            return False
        path = self.dir / cond["path"]
        if not path.is_file():
            return False
        try:
            doc = load_json(path)
        except StudioError:
            return False
        return doc.get(cond["field"]) == cond["equals"]

    def gate_status(self, gate: str) -> str:
        """approved | not_required | void | pending | changes_requested"""
        self._check_gate_name(gate)
        approval = self._approval(gate)
        if approval["status"] == "approved":
            artifact = self.dir / gate_defs()[gate]["artifact"]
            if artifact.is_file() and sha256_file(artifact) == approval.get("artifact_hash"):
                return "approved"
            return "void" if not self._gate_not_required(gate) else "not_required"
        if self._gate_not_required(gate):
            return "not_required"
        return approval["status"]

    def gate_satisfied(self, gate: str) -> bool:
        return self.gate_status(gate) in GATE_SATISFIED

    def gate_problems(self, gate: str) -> list[str]:
        """Reasons the gate cannot be presented to the user for approval yet."""
        self._check_gate_name(gate)
        gdef = gate_defs()[gate]
        problems: list[str] = []
        producer = gdef["produced_by"]
        if not self.is_clean_done(producer):
            problems.append(f"stage '{producer}' is not cleanly done")
        if not (self.dir / gdef["artifact"]).is_file():
            problems.append(f"{gdef['artifact']} does not exist")
        for stage in gdef.get("requires_stages", []):
            if not self.is_clean_done(stage):
                problems.append(f"stage '{stage}' is not cleanly done")
        for check in gdef.get("verdict_checks", []):
            path = self.dir / check["path"]
            if not path.is_file():
                problems.append(f"{check['path']} does not exist")
                continue
            try:
                verdict = load_json(path).get("verdict")
            except StudioError as exc:
                problems.append(str(exc))
                continue
            if verdict not in check["allowed"]:
                problems.append(f"{check['path']} verdict is '{verdict}' (needs {' or '.join(check['allowed'])})")
        return problems

    def approve(self, gate: str, note: str | None) -> None:
        problems = self.gate_problems(gate)
        if problems:
            raise StudioError(f"Cannot approve '{gate}': " + "; ".join(problems))
        artifact = self.dir / gate_defs()[gate]["artifact"]
        approval = {"status": "approved", "at": now_iso(), "artifact_hash": sha256_file(artifact)}
        if note:
            approval["note"] = note
        self.data["approvals"][gate] = approval

    def request_changes(self, gate: str, note: str) -> None:
        self._check_gate_name(gate)
        self.data["approvals"][gate] = {"status": "changes_requested", "at": now_iso(), "note": note}

    @staticmethod
    def _check_gate_name(gate: str) -> None:
        if gate not in gate_defs():
            raise StudioError(f"Unknown gate '{gate}'. Gates: {', '.join(gate_names())}")

    # ----- staleness ---------------------------------------------------
    def stage_flags(self, stage: str) -> list[str]:
        st = self.state(stage)
        flags: list[str] = []
        if st["status"] != "done":
            return flags
        for rel, recorded in st.get("output_hashes", {}).items():
            current = output_hash(self.dir, self.data, rel)
            if current is None:
                flags.append(f"output missing: {rel}")
            elif current != recorded:
                flags.append(f"edited since done: {rel}")
        for rel, recorded in st.get("input_hashes", {}).items():
            current = output_hash(self.dir, self.data, rel)
            if current != recorded:
                flags.append(f"stale (upstream changed): {rel}")
        return flags

    def is_clean_done(self, stage: str) -> bool:
        return self.state(stage)["status"] in ("done", "skipped") and not self.stage_flags(stage)

    def blockers(self, stage: str) -> list[str]:
        sdef = stage_def(stage)
        reasons = [f"needs '{dep}' done" for dep in sdef["depends_on"] if not self.is_clean_done(dep)]
        for gate in sdef["requires_gates"]:
            status = self.gate_status(gate)
            if status not in GATE_SATISFIED:
                reasons.append(f"needs '{gate}' approval ({status})")
        return reasons

    def next_stages(self) -> tuple[list[str], list[str]]:
        """(runnable stages, gates awaiting user approval)."""
        runnable = [s for s in stage_names() if not self.is_clean_done(s) and self.state(s)["status"] != "in_progress" and not self.blockers(s)]
        awaiting = [g for g in gate_names() if not self.gate_satisfied(g) and not self.gate_problems(g)]
        return runnable, awaiting

    def stage_label(self, stage: str) -> str:
        """Display status: Pending, Running, Completed, Failed, Skipped, or Requires approval."""
        status = self.state(stage)["status"]
        if status == "done":
            for gate, gdef in gate_defs().items():
                if gdef["produced_by"] == stage and not self.gate_satisfied(gate):
                    return "Requires approval"
        return STATUS_LABEL[status]

    def views(self) -> list[StageView]:
        return [
            StageView(name, stage_def(name)["skill"], self.state(name)["status"], self.stage_label(name), self.stage_flags(name), self.state(name).get("note", ""))
            for name in stage_names()
        ]

    def timing(self) -> list[dict[str, Any]]:
        """Per-stage attempts and wall time between the last start and done (for the production report)."""
        rows = []
        for name in stage_names():
            st = self.state(name)
            row: dict[str, Any] = {"stage": name, "status": st["status"], "label": self.stage_label(name), "attempts": st.get("attempts", 0)}
            if st.get("started_at") and st.get("finished_at"):
                row["seconds"] = max(0.0, (_parse_iso(st["finished_at"]) - _parse_iso(st["started_at"])).total_seconds())
            rows.append(row)
        return rows

    # ----- transitions -------------------------------------------------
    def start(self, stage: str, force: bool = False) -> list[str]:
        """Mark in_progress and scaffold missing JSON outputs from templates/stages. Returns scaffolded paths."""
        blockers = self.blockers(stage)
        if blockers and not force:
            raise StudioError(f"Stage '{stage}' is blocked: " + "; ".join(blockers) + " (use --force to override)")
        st = self.state(stage)
        st.update({"status": "in_progress", "attempts": st.get("attempts", 0) + 1, "started_at": now_iso(), "updated_at": now_iso()})
        scaffolded = []
        for out in stage_def(stage)["outputs"]:
            target = self.dir / out["path"]
            if out["schema"] and out["schema"] != "project" and not target.exists():
                skeleton = STAGE_TEMPLATES_DIR / f"{out['schema']}.json"
                if skeleton.is_file():
                    doc = load_json(skeleton)
                    doc.setdefault("meta", {})
                    doc["meta"].update({"project": self.slug, "created_at": now_iso(), "updated_at": now_iso()})
                    write_json_atomic(target, doc)
                    scaffolded.append(out["path"])
        return scaffolded

    def done(self, stage: str, note: str | None) -> list[Issue]:
        """Validate the stage's outputs and record hashes. Raises on errors in this stage's documents."""
        sdef = stage_def(stage)
        missing = [o["path"] for o in sdef["outputs"] if output_hash(self.dir, self.data, o["path"]) is None]
        if missing:
            raise StudioError(f"Stage '{stage}' outputs missing: {', '.join(missing)}")
        own = stage_doc_keys(stage)
        schema_errors, issues = self.validate()
        own_schema_errors = {k: v for k, v in schema_errors.items() if k in own}
        if own_schema_errors:
            detail = "\n  ".join(f"{k}: {e}" for k, errs in own_schema_errors.items() for e in errs[:20])
            raise StudioError(f"Stage '{stage}' outputs fail schema validation:\n  {detail}")
        own_errors = [i for i in issues if i.level == ERROR and own.intersection(i.docs)]
        if own_errors:
            raise StudioError(f"Stage '{stage}' has cross-check errors:\n  " + "\n  ".join(map(str, own_errors)))
        upstream_paths = [o["path"] for dep in sdef["depends_on"] for o in stage_def(dep)["outputs"]]
        st = self.state(stage)
        st.update(
            {
                "status": "done",
                "updated_at": now_iso(),
                "finished_at": now_iso(),
                "output_hashes": {o["path"]: output_hash(self.dir, self.data, o["path"]) for o in sdef["outputs"]},
                "input_hashes": {p: h for p in upstream_paths if (h := output_hash(self.dir, self.data, p)) is not None},
            }
        )
        if note:
            st["note"] = note
        return [i for i in issues if own.intersection(i.docs)]

    def fail(self, stage: str, note: str) -> None:
        st = self.state(stage)
        st.update({"status": "failed", "updated_at": now_iso(), "note": note})

    def reset(self, stage: str) -> None:
        self.data["stages"][stage] = {"status": "pending", "attempts": self.state(stage).get("attempts", 0), "updated_at": now_iso()}


def create_project(
    slug: str,
    title: str,
    request: str,
    duration: int,
    aspect: str,
    topic: str | None = None,
    fps: int | None = None,
    language: str | None = None,
    platforms: list[str] | None = None,
    monetized: bool = False,
    voice_profile: str | None = None,
    render_preset: str | None = None,
) -> Path:
    project_dir = PROJECTS_DIR / slug
    if project_dir.exists():
        raise StudioError(f"Project '{slug}' already exists at {project_dir}")
    lo, hi = DURATION_RANGE
    if not lo <= duration <= hi:
        raise StudioError(f"--duration must be between {lo} and {hi} seconds (Shorts: 20–60)")
    defaults = studio_config()["defaults"]
    resolution = copy.deepcopy(defaults["resolution"][aspect])
    now = now_iso()
    data: dict[str, Any] = {
        "meta": {"schema": "project", "version": 1, "project": slug, "created_by": "studio.py", "created_at": now, "updated_at": now},
        "slug": slug,
        "title": title,
        "brief": {
            "request": request,
            "topic": topic or title,
            "duration_target_s": duration,
            "aspect": aspect,
            "resolution": resolution,
            "fps": fps or defaults["fps"],
            "language": language or defaults["language"],
            "platforms": platforms or (["youtube_shorts", "tiktok", "instagram_reels"] if aspect == "vertical" else ["youtube"]),
            "monetized": monetized,
        },
        "settings": {
            "render_preset": render_preset or defaults["render_preset"],
            "voice_profile": voice_profile or defaults["voice_profile"],
            "house_style_version": studio_config()["brand"]["house_style_version"],
            "captions": defaults["captions"],
        },
        "stages": {name: {"status": "pending", "attempts": 0} for name in stage_names()},
        "approvals": {gate: {"status": "pending"} for gate in gate_names()},
    }
    data["stages"]["brief"] = {"status": "done", "attempts": 1, "updated_at": now, "output_hashes": {PROJECT_FILE: sha256_json(data["brief"])}, "input_hashes": {}}
    errors = schemas.validate(data, "project")
    if errors:
        raise StudioError("Generated project.json is invalid:\n  " + "\n  ".join(errors))
    try:
        for sub in PROJECT_SUBDIRS:
            (project_dir / sub).mkdir(parents=True, exist_ok=True)
        write_json_atomic(project_dir / PROJECT_FILE, data)
    except BaseException:
        shutil.rmtree(project_dir, ignore_errors=True)
        raise
    return project_dir
