"""Build context: the project's plans for one scene, time conversion and name resolution."""
from __future__ import annotations

import json
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bpy

from .common import BuildError, frame_at, frame_f, get_logger, obj_name, seed_for, slug

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))
from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402

PLAN_FILES = {
    "project": "project.json",
    "timeline": "plans/timeline.json",
    "shots": "plans/shots.json",
    "animation": "plans/animation.json",
    "vfx": "plans/vfx.json",
    "lighting": "plans/lighting.json",
    "cast": "design/cast.json",
    "environments": "design/environments.json",
    "style": "design/style.json",
    "storyboard": "storyboard/storyboard.json",
}
REQUIRED = ("project", "timeline", "shots", "animation", "lighting", "environments")


@dataclass
class PassResult:
    name: str
    status: str = "ok"
    messages: list[str] = field(default_factory=list)
    duration_s: float = 0.0

    def info(self, msg: str) -> None:
        self.messages.append(msg)
        get_logger(f"pass.{self.name}").info(msg)

    def warn(self, msg: str, ctx: "BuildContext | None" = None) -> None:
        self.messages.append(f"WARNING {msg}")
        if self.status == "ok":
            self.status = "warnings"
        get_logger(f"pass.{self.name}").warning(msg)
        if ctx is not None:
            ctx.warnings.append(f"{self.name}: {msg}")

    def error(self, msg: str, ctx: "BuildContext | None" = None) -> None:
        self.messages.append(f"ERROR {msg}")
        self.status = "failed"
        get_logger(f"pass.{self.name}").error(msg)
        if ctx is not None:
            ctx.errors.append(f"{self.name}: {msg}")

    def as_report(self) -> dict[str, Any]:
        return {"name": self.name, "status": self.status, "duration_s": round(self.duration_s, 3),
                "messages": self.messages[:200]}


class BuildContext:
    def __init__(self, project_dir: Path, scene_id: str) -> None:
        self.project_dir = project_dir
        self.scene_id = scene_id
        self.docs: dict[str, Any] = {}
        self.plan_hashes: dict[str, str] = {}
        for key, rel in PLAN_FILES.items():
            path = project_dir / rel
            if path.exists():
                self.docs[key] = load_json(path)
                self.plan_hashes[rel] = sha256_file(path)
            elif key in REQUIRED:
                raise BuildError(f"missing input {rel}")
        self.slug = self.docs["project"].get("slug") or project_dir.name
        tl = self.docs["timeline"]
        self.fps = int(tl["fps"])
        entry = next((s for s in tl["scenes"] if s["id"] == scene_id), None)
        if entry is None:
            raise BuildError(f"scene {scene_id} is not in plans/timeline.json")
        self.timeline_scene = entry
        self.frames = entry["frame_end"] - entry["frame_start"] + 1
        self.duration_s = float(entry["duration_s"])
        brief = self.docs["project"].get("brief", {})
        res = brief.get("resolution") or {"width": 1080, "height": 1920}
        self.width, self.height = int(res["width"]), int(res["height"])
        self.scene: bpy.types.Scene = bpy.context.scene
        self.colls: dict[str, bpy.types.Collection] = {}
        self.objects: dict[str, bpy.types.Object] = {}   # plan name -> object
        self.characters: dict[str, Any] = {}             # ref -> CharacterRig
        self.props: dict[str, bpy.types.Object] = {}
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.missing: list[str] = []
        self.deferred_tracks: list[dict] = []
        self.applied_tracks: list[str] = []
        self.applied_effects: list[str] = []
        self.env_info: dict[str, Any] = {}
        self.started = time.time()

    # ------------------------------------------------------------------ plan access
    def scene_entry(self, key: str) -> dict[str, Any] | None:
        doc = self.docs.get(key)
        if not doc:
            return None
        for sc in doc.get("scenes", []):
            if sc.get("scene_id", sc.get("id")) == self.scene_id:
                return sc
        return None

    def storyboard_scene(self) -> dict[str, Any] | None:
        return self.scene_entry("storyboard")

    def seed(self, *parts: object) -> int:
        return seed_for(self.slug, self.scene_id, *parts)

    def frame(self, t_s: float) -> int:
        return frame_at(t_s, self.fps)

    def frame_f(self, t_s: float) -> float:
        return frame_f(t_s, self.fps)

    def name(self, role: str, name: str) -> str:
        return obj_name(self.scene_id, role, name)

    # ------------------------------------------------------------------ objects
    def register(self, plan_name: str, obj: bpy.types.Object, aliases: tuple[str, ...] = ()) -> None:
        for n in (plan_name, *aliases):
            self.objects[slug(n)] = obj
        if aliases:
            existing = list(obj.get("studio_aliases", []))
            obj["studio_aliases"] = sorted(set(existing) | {slug(a) for a in aliases})

    def resolve(self, plan_name: str) -> bpy.types.Object | None:
        key = slug(plan_name)
        if key in self.objects:
            obj = self.objects[key]
            try:
                obj.name  # noqa: B018  (raises if removed)
                return obj
            except ReferenceError:
                return None
        for role in ("char", "prop", "env", "fx"):
            obj = bpy.data.objects.get(obj_name(self.scene_id, role, plan_name))
            if obj is not None:
                return obj
        for obj in bpy.data.objects:
            if key in obj.get("studio_aliases", []):
                return obj
        return None

    def require(self, plan_name: str, what: str = "target") -> bpy.types.Object:
        obj = self.resolve(plan_name)
        if obj is None:
            raise BuildError(f"{what} '{plan_name}' does not exist in {self.scene_id}")
        return obj


def run_pass(ctx: BuildContext, name: str, fn) -> PassResult:
    result = PassResult(name)
    t0 = time.time()
    try:
        fn(ctx, result)
    except BuildError as exc:
        result.error(str(exc), ctx)
    except Exception as exc:  # unexpected: keep the traceback for the report
        tb = traceback.format_exc().strip().splitlines()[-4:]
        result.error(f"{type(exc).__name__}: {exc} | " + " / ".join(t.strip() for t in tb), ctx)
    result.duration_s = time.time() - t0
    return result


__all__ = ["BuildContext", "PassResult", "run_pass", "ROOT", "load_json", "now_iso", "write_json_atomic",
           "sha256_file", "json"]
