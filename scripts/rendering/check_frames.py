#!/usr/bin/env python3
"""Check rendered frame sequences and list the frames to re-render (lighting-rendering, QC).

Project mode (reads render/preview.json or render/render.json and plans/timeline.json):
    uv run scripts/rendering/check_frames.py --project <slug|path> --kind preview|final [--scene sNN] [--json]

Folder mode (any NNNN.png sequence):
    uv run scripts/rendering/check_frames.py --dir <frames_dir> --frames 1-168 [--size 540x960] [--json]

Finds frames that are missing, zero-byte (crash placeholders), unreadable or truncated (PNG
signature, IHDR and chunk walk up to IEND; --deep also verifies every CRC), the wrong
resolution, or unexpectedly black (ffmpeg blackframe: >=99% of pixels below luma 12; skip with
--no-black). Read-only: it never deletes or rewrites frames (render_scene.py does that on resume).
Exit codes: 0 all frames good, 1 problems found, 2 bad arguments or missing input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))
sys.path.insert(0, str(HERE))

from studio_core.jsonio import load_json  # noqa: E402
from studio_core.paths import CONFIG_DIR, StudioError, resolve_project  # noqa: E402

import frames as fr  # noqa: E402

MANIFEST = {"preview": "render/preview.json", "final": "render/render.json"}


def ffmpeg_binary() -> str:
    try:
        return load_json(CONFIG_DIR / "studio.json")["tools"].get("ffmpeg", "ffmpeg")
    except (StudioError, KeyError):
        return "ffmpeg"


def check_dir(frames_dir: Path, first: int, last: int, size: tuple[int, int] | None, black: bool, deep: bool) -> fr.ScanResult:
    w, h = size if size else (None, None)
    res = fr.scan_frames(frames_dir, range(first, last + 1), w, h, deep=deep)
    if black and res.valid:
        fr.add_black(res, frames_dir, ffmpeg=ffmpeg_binary())
    return res


def project_targets(args) -> list[dict]:
    project_dir = resolve_project(args.project)
    manifest_path = project_dir / MANIFEST[args.kind]
    if not manifest_path.exists():
        raise StudioError(f"no {MANIFEST[args.kind]} in {project_dir} (nothing rendered yet)")
    doc = load_json(manifest_path)
    tl_path = project_dir / "plans" / "timeline.json"
    frames_by_scene = {}
    if tl_path.exists():
        frames_by_scene = {s["id"]: s["frame_end"] - s["frame_start"] + 1 for s in load_json(tl_path)["scenes"]}
    pct = int(doc.get("resolution_percentage", 100))
    size = fr.scaled_size(doc["resolution"]["width"], doc["resolution"]["height"], pct)
    targets = []
    for scene in doc["scenes"]:
        if args.scene and scene["scene_id"] != args.scene:
            continue
        n = frames_by_scene.get(scene["scene_id"], scene["frames_expected"])
        targets.append({"scene_id": scene["scene_id"], "dir": project_dir / scene["frames_dir"], "first": 1, "last": n,
                        "size": size, "manifest_status": scene["status"],
                        "manifest_mismatch": n != scene["frames_expected"]})
    if args.scene and not targets:
        raise StudioError(f"scene {args.scene} is not in {MANIFEST[args.kind]}")
    return targets


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--project", help="project slug or path (project mode)")
    p.add_argument("--kind", choices=("preview", "final"), help="which manifest to check (project mode)")
    p.add_argument("--scene", help="limit to one scene (project mode)")
    p.add_argument("--dir", help="frames folder (folder mode)")
    p.add_argument("--frames", help="expected frame range a-b (folder mode)")
    p.add_argument("--size", help="expected WIDTHxHEIGHT (folder mode, optional)")
    p.add_argument("--no-black", action="store_true", help="skip black-frame detection")
    p.add_argument("--deep", action="store_true", help="verify every PNG chunk CRC (reads whole files)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    args = p.parse_args(argv)

    try:
        if args.dir:
            if not args.frames:
                raise StudioError("--dir needs --frames a-b")
            first, last = fr.parse_frame_range(args.frames)
            size = None
            if args.size:
                w, h = args.size.lower().split("x")
                size = (int(w), int(h))
            targets = [{"scene_id": Path(args.dir).name, "dir": Path(args.dir), "first": first, "last": last, "size": size}]
        elif args.project and args.kind:
            targets = project_targets(args)
        else:
            raise StudioError("use --project <slug> --kind preview|final, or --dir <folder> --frames a-b")
    except (StudioError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report = []
    problems = False
    for t in targets:
        res = check_dir(t["dir"], t["first"], t["last"], t["size"], not args.no_black, args.deep)
        entry = {"scene_id": t["scene_id"], "frames_dir": str(t["dir"]), "range": [t["first"], t["last"]],
                 "expected_size": list(t["size"]) if t["size"] else None, **res.as_dict()}
        if t.get("manifest_mismatch"):
            entry["warning"] = "manifest frames_expected differs from the timeline"
        report.append(entry)
        problems = problems or bool(res.to_render)

    if args.json:
        print(json.dumps({"ok": not problems, "scenes": report}, indent=2))
    else:
        for e in report:
            if not e["to_render"]:
                print(f"OK    {e['scene_id']}: {e['valid']}/{e['expected']} frames")
                continue
            print(f"FAIL  {e['scene_id']}: {e['valid']}/{e['expected']} good; re-render {e['to_render_ranges']}")
            for key in ("missing", "zero_byte", "unreadable", "wrong_size", "black"):
                if e[key]:
                    print(f"      {key}: {fr.frame_ranges(e[key])}")
            if e.get("warning"):
                print(f"      warning: {e['warning']}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
