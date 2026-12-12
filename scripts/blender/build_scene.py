"""Headless scene build: JSON plans -> scenes/<sNN>.blend + scenes/build_report.json.

    /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
        --python-exit-code 1 --python scripts/blender/build_scene.py -- --project <slug|path> --scene s01
    ... -- --project <slug|path> --all          (one Blender process per scene, sequential)

`--all` also works from the project venv (uv run scripts/blender/build_scene.py --project X --all):
it then launches Blender for each scene. Reads design/{cast,environments,style}.json,
storyboard/storyboard.json and plans/{timeline,shots,animation,vfx,lighting}.json.
Passes: render_settings, environment, characters, props, animation, vfx, camera, lighting,
validate (see scripts/blender/README.md). Deterministic and idempotent: every build starts from
factory settings and seeds come from crc32(project:scene:part) unless the plans give one.

Exit codes: 0 ok (or warnings), 1 the scene failed (report written; a failed build is saved as
scenes/<sNN>.failed.blend and no stale scenes/<sNN>.blend is left behind), 2 bad arguments or
missing input.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT / "scripts", ROOT / "scripts" / "pipeline"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
PASS_NAMES = ("render_settings", "environment", "characters", "props", "animation", "vfx", "camera", "lighting",
              "validate")

try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="build_scene.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--project", required=True, help="project slug (projects/<slug>) or path")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--scene", help="scene id, e.g. s01")
    g.add_argument("--all", action="store_true", help="build every scene in plans/timeline.json")
    ap.add_argument("--no-preview", action="store_true", help="skip the Workbench preview still")
    ap.add_argument("--blender", default=BLENDER, help="Blender binary for --all from outside Blender")
    return ap.parse_args(argv)


def resolve_project(arg: str) -> Path:
    p = Path(arg)
    for cand in (p, ROOT / p, ROOT / "projects" / arg):
        if (cand / "project.json").is_file():
            return cand.resolve()
    raise FileNotFoundError(f"project '{arg}' not found (no project.json at {arg} or projects/{arg})")


def timeline_scenes(project: Path) -> list[str]:
    from studio_core.jsonio import load_json
    path = project / "plans" / "timeline.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing input plans/timeline.json in {project}")
    return [s["id"] for s in load_json(path)["scenes"]]


def build_all(project: Path, args) -> int:
    binary = bpy.app.binary_path if IN_BLENDER else args.blender
    codes = {}
    for sid in timeline_scenes(project):
        cmd = [binary, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(Path(__file__)),
               "--", "--project", str(project), "--scene", sid]
        if args.no_preview:
            cmd.append("--no-preview")
        t0 = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True)
        codes[sid] = proc.returncode
        tail = [l for l in (proc.stdout + proc.stderr).splitlines() if "ERROR" in l or l.startswith("BUILD ")]
        print(f"[build_all] {sid}: exit {proc.returncode} in {time.time() - t0:.1f} s", flush=True)
        for line in tail[-12:]:
            print(f"[build_all]   {line}", flush=True)
    worst = 2 if 2 in codes.values() else (1 if any(codes.values()) else 0)
    print(f"BUILD_ALL {'ok' if worst == 0 else 'failed'} {codes}", flush=True)
    return worst


def _counts(tris: int) -> dict:
    objs = list(bpy.context.scene.objects)
    return {"objects": len(objs), "meshes": sum(o.type == "MESH" for o in objs),
            "cameras": sum(o.type == "CAMERA" for o in objs), "lights": sum(o.type == "LIGHT" for o in objs),
            "armatures": sum(o.type == "ARMATURE" for o in objs), "triangles": int(tris)}


def write_report(ctx, entry: dict) -> Path:
    from blender.lib.context import load_json, now_iso, write_json_atomic
    path = ctx.project_dir / "scenes" / "build_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    report = None
    if path.is_file():
        try:
            report = load_json(path)
        except Exception:  # unreadable previous report: start over
            report = None
    now = now_iso()
    if not report or report.get("meta", {}).get("schema") != "build_report":
        report = {"meta": {"schema": "build_report", "version": 1, "project": ctx.slug,
                           "created_by": "blender-technical-artist", "created_at": now, "updated_at": now,
                           "revision": 1}, "blender_version": "", "plan_hashes": {}, "scenes": []}
    report["meta"]["updated_at"] = now
    report["meta"]["revision"] = int(report["meta"].get("revision", 1)) + (1 if report["scenes"] else 0)
    report["blender_version"] = bpy.app.version_string
    report["plan_hashes"] = {**report.get("plan_hashes", {}), **ctx.plan_hashes}
    report["scenes"] = sorted([s for s in report["scenes"] if s["scene_id"] != entry["scene_id"]] + [entry],
                              key=lambda s: s["scene_id"])
    write_json_atomic(path, report)
    return path


def build_one(project: Path, sid: str, preview: bool) -> int:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    from blender.lib import (animation, camera, characters, environment, lighting, props, render_settings,
                             validate, vfx)
    from blender.lib.common import BuildError, ensure_collections
    from blender.lib.context import BuildContext, PassResult, now_iso, run_pass

    t_start = time.time()
    try:
        ctx = BuildContext(project, sid)
    except BuildError as exc:
        print(f"BUILD {sid} missing input: {exc}", file=sys.stderr, flush=True)
        return 2
    ctx.colls = ensure_collections(ctx.scene)
    ctx.triangles = 0
    fns = {"render_settings": render_settings.run, "environment": environment.run, "characters": characters.run,
           "props": props.run, "animation": animation.run, "vfx": vfx.run, "camera": camera.run,
           "lighting": lighting.run, "validate": validate.run}
    results: list[PassResult] = []
    failed = False
    for name in PASS_NAMES:
        if failed:
            skipped = PassResult(name, status="skipped", messages=["skipped: an earlier pass failed"])
            results.append(skipped)
            continue
        res = run_pass(ctx, name, fns[name])
        results.append(res)
        failed = res.status == "failed"
    preview_rel = None
    if not failed and preview:
        preview_rel = validate.preview_still(ctx, results[-1])
    scenes_dir = ctx.project_dir / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    good = scenes_dir / f"{sid}.blend"
    bad = scenes_dir / f"{sid}.failed.blend"
    ctx.scene.frame_set(1)
    if failed:
        if good.exists():
            good.unlink()
        bpy.ops.wm.save_as_mainfile(filepath=str(bad), compress=True, relative_remap=True)
    else:
        if bad.exists():
            bad.unlink()
        bpy.ops.wm.save_as_mainfile(filepath=str(good), compress=True, relative_remap=True)
        # External files (the registered caption font) were loaded with absolute paths; store them
        # relative to the .blend so the project folder can move.
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_mainfile(compress=True)
        for backup in scenes_dir.glob(f"{sid}.blend1"):
            backup.unlink()
    status = "failed" if failed else ("warnings" if ctx.warnings else "ok")
    entry = {"scene_id": sid, "status": status, "blend_file": f"scenes/{sid}.blend", "frame_start": 1,
             "frame_end": ctx.frames, "passes": [r.as_report() for r in results],
             "counts": _counts(getattr(ctx, "triangles", 0)), "missing": sorted(set(ctx.missing)),
             "warnings": ctx.warnings[:200], "errors": ctx.errors[:200], "built_at": now_iso()}
    if preview_rel:
        entry["preview"] = preview_rel
    report = write_report(ctx, entry)
    print(f"BUILD {sid} {status} in {time.time() - t_start:.1f} s -> "
          f"{(bad if failed else good).relative_to(ctx.project_dir)}; report {report.relative_to(ctx.project_dir)}",
          flush=True)
    for e in ctx.errors:
        print(f"BUILD {sid} ERROR {e}", file=sys.stderr, flush=True)
    return 1 if failed else 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        project = resolve_project(args.project)
    except FileNotFoundError as exc:
        print(f"BUILD error: {exc}", file=sys.stderr, flush=True)
        return 2
    if args.all:
        try:
            return build_all(project, args)
        except FileNotFoundError as exc:
            print(f"BUILD error: {exc}", file=sys.stderr, flush=True)
            return 2
    if not IN_BLENDER:
        cmd = [args.blender, "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(Path(__file__)), "--", "--project", str(project), "--scene", args.scene]
        if args.no_preview:
            cmd.append("--no-preview")
        return subprocess.run(cmd).returncode
    return build_one(project, args.scene, not args.no_preview)


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    sys.exit(code)
