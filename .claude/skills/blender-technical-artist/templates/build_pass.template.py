"""Build-pass template for the studio's Blender scene builder.

Copy this file to scripts/blender/lib/<pass_name>.py (Phase 3) and replace
`run_pass()` with the real work. Everything else (argument parsing, logging,
idempotent helpers, result file, exit codes) is the house pattern every pass
follows.

What this template does when run as-is ("props" pass, placeholder mode):
  * reads projects/<slug>/storyboard/storyboard.json (if present),
  * ensures the house collections exist (ENV, CHAR, PROP, FX, CAM, LIGHT),
  * ensures one placeholder Empty per storyboard object of the scene,
    named <scene>__prop__<name>, inside PROP,
  * optionally saves the .blend (relative paths) and
  * writes a JSON result shaped like a build_report "passes" item.

Run headless (verified on Blender 5.2.2):
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python-exit-code 1 \
      --python .claude/skills/blender-technical-artist/templates/build_pass.template.py -- \
      --project-dir projects/<slug> --scene s01 --result /tmp/pass_result.json \
      [--blend-out projects/<slug>/scenes/s01.blend] [--seed 123]

Exit codes: 0 = ok or warnings, 1 = pass failed (result file still written),
2 = bad arguments.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
import time
import traceback
import zlib
from pathlib import Path

import bpy

PASS_NAME = "props"  # one of: environment, characters, props, animation, camera, lighting, render_settings, validate
HOUSE_COLLECTIONS = ("ENV", "CHAR", "PROP", "FX", "CAM", "LIGHT")
ROLE_FOR_COLLECTION = {"ENV": "env", "CHAR": "char", "PROP": "prop", "FX": "fx", "CAM": "cam", "LIGHT": "light"}

log = logging.getLogger(f"pass.{PASS_NAME}")


# --------------------------------------------------------------------------- args / logging

def parse_args() -> argparse.Namespace:
    """Parse only the arguments after '--'; Blender owns everything before it."""
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog=f"{PASS_NAME}-pass", description=__doc__.splitlines()[0])
    p.add_argument("--project-dir", required=True, type=Path, help="projects/<slug>")
    p.add_argument("--scene", required=True, help="scene id, e.g. s01")
    p.add_argument("--result", required=True, type=Path, help="where to write the JSON pass result")
    p.add_argument("--blend-out", type=Path, default=None, help="save the .blend here after the pass")
    p.add_argument("--seed", type=int, default=None, help="override the deterministic seed")
    p.add_argument("--verbose", action="store_true")
    try:
        return p.parse_args(argv)
    except SystemExit:
        # argparse already printed usage; convert to the documented exit code.
        raise SystemExit(2)


def setup_logging(verbose: bool) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("[%(name)s] %(levelname)s %(message)s"))
    root = logging.getLogger("pass")
    root.handlers[:] = [handler]
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    root.propagate = False


# --------------------------------------------------------------------------- idempotent helpers

def deterministic_seed(project: str, scene_id: str, pass_name: str) -> int:
    """Same inputs, same seed, same scene: rebuilds are reproducible."""
    return zlib.crc32(f"{project}:{scene_id}:{pass_name}".encode("utf-8"))


def ensure_collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if parent.children.get(coll.name) is None:
        parent.children.link(coll)
    return coll


def ensure_house_collections() -> dict[str, bpy.types.Collection]:
    return {name: ensure_collection(name) for name in HOUSE_COLLECTIONS}


def object_name(scene_id: str, collection: str, name: str) -> str:
    return f"{scene_id}__{ROLE_FOR_COLLECTION[collection]}__{name}"


def ensure_empty(name: str, collection: bpy.types.Collection, display: str = "PLAIN_AXES") -> tuple[bpy.types.Object, bool]:
    """Return (object, created). Re-running never duplicates; the object ends up only in `collection`."""
    ob = bpy.data.objects.get(name)
    created = ob is None
    if created:
        ob = bpy.data.objects.new(name, None)
        ob.empty_display_type = display
    if collection.objects.get(ob.name) is None:
        collection.objects.link(ob)
    for other in list(ob.users_collection):
        if other != collection:
            other.objects.unlink(ob)
    return ob, created


def load_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_result(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)  # atomic: a crash never leaves half a result file


def save_blend(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path.resolve()), relative_remap=True, compress=True)


# --------------------------------------------------------------------------- the pass itself

def run_pass(args: argparse.Namespace, messages: list[str]) -> str:
    """Do the work. Return 'ok' or 'warnings'; raise on failure."""
    project = args.project_dir.name
    seed = args.seed if args.seed is not None else deterministic_seed(project, args.scene, PASS_NAME)
    rng = random.Random(seed)
    messages.append(f"seed={seed}")

    colls = ensure_house_collections()
    storyboard = load_json(args.project_dir / "storyboard" / "storyboard.json")
    if storyboard is None:
        messages.append("storyboard/storyboard.json not found: nothing to place")
        return "warnings"

    scene = next((s for s in storyboard.get("scenes", []) if s.get("id") == args.scene), None)
    if scene is None:
        raise ValueError(f"scene {args.scene} not in storyboard")

    status = "ok"
    for i, obj in enumerate(scene.get("objects", [])):
        name = object_name(args.scene, "PROP", obj["name"])
        ob, created = ensure_empty(name, colls["PROP"])
        # Placeholder layout: deterministic spread along X so overlapping objects are visible.
        ob.location = (i * 0.5, rng.uniform(-0.05, 0.05), 1.0)
        ob["source"] = obj.get("source", "procedural")  # custom property for the validate pass
        messages.append(f"{'created' if created else 'reused'} {name}")
        if obj.get("source") == "new_asset":
            status = "warnings"
            messages.append(f"{name}: new_asset requested; placeholder only")
    return status


def main() -> int:
    args = parse_args()
    setup_logging(args.verbose)
    t0 = time.perf_counter()
    messages: list[str] = []
    result = {"name": PASS_NAME, "scene_id": args.scene, "status": "failed", "duration_s": 0.0, "messages": messages}
    code = 1
    try:
        log.info("start scene=%s project=%s blender=%s", args.scene, args.project_dir, bpy.app.version_string)
        result["status"] = run_pass(args, messages)
        if args.blend_out:
            save_blend(args.blend_out)
            messages.append(f"saved {args.blend_out}")
        code = 0
    except Exception as exc:  # noqa: BLE001 - every failure must land in the result file
        log.error("pass failed: %s", exc)
        messages.append(f"ERROR {type(exc).__name__}: {exc}")
        messages.extend(traceback.format_exc().strip().splitlines()[-6:])
    finally:
        result["duration_s"] = round(time.perf_counter() - t0, 3)
        write_result(args.result, result)
        log.info("done status=%s in %.2fs -> %s", result["status"], result["duration_s"], args.result)
    return code


if __name__ == "__main__":
    sys.exit(main())
