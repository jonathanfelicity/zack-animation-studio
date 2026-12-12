#!/usr/bin/env python3
"""Contact sheets: a grid PNG of frames sampled from a video file, a frames folder or a glob.

Used for QC evidence (visual-qc-reviewer, preview review) and for storyboard/preview review. The local
ffmpeg has no drawtext, so sheets carry no burned-in labels: the JSON summary lists the sampled times
(video) or frame files (sequence) in tile order, left to right, top to bottom.

    uv run scripts/editing/contact_sheet.py edit/demo_vertical_1080.mp4 --out qc/evidence/contact_sheet.png
    uv run scripts/editing/contact_sheet.py render/frames/s01 --out sheet.png --cols 6 --every-n 15
    uv run scripts/editing/contact_sheet.py "render/frames/s0*/*.png" --out all.png --max-tiles 60

Importable: make_contact_sheet(source, out, ...) returns the same summary dict.
"""
from __future__ import annotations

import argparse
import glob as globmod
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qc"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

import media_probe  # noqa: E402
from studio_core.paths import StudioError  # noqa: E402

GRAPHITE = "0x1E2126"
VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}


def _sequence_files(source: str) -> list[Path]:
    path = Path(source)
    if path.is_dir():
        files = sorted(p for p in path.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".exr", ".tif", ".tiff"))
    else:
        files = sorted(Path(p) for p in globmod.glob(source))
    return [f for f in files if f.is_file() and f.stat().st_size > 0]


def _grid(n_tiles: int, cols: int) -> tuple[int, int]:
    cols = max(1, min(cols, n_tiles))
    return cols, max(1, math.ceil(n_tiles / cols))


def make_contact_sheet(
    source: str | Path,
    out: str | Path,
    cols: int = 9,
    every_s: float | None = None,
    every_n: int | None = None,
    width: int = 216,
    max_tiles: int = 90,
) -> dict[str, Any]:
    """Build the sheet. Video: one tile per `every_s` seconds (default: spread max_tiles over the
    duration, at most 1 per second). Sequence: every `every_n`-th file (default: spread max_tiles)."""
    source = str(source)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = media_probe.tool("ffmpeg")
    src_path = Path(source)
    is_video = src_path.is_file() and src_path.suffix.lower() in VIDEO_SUFFIXES

    if is_video:
        info = media_probe.probe(src_path)
        duration = float(info.get("format", {}).get("duration") or 0)
        if duration <= 0:
            raise StudioError(f"{source}: no duration")
        if every_s is None:
            every_s = max(1.0, duration / max_tiles)
        times = [round(i * every_s, 3) for i in range(int(math.floor(duration / every_s)) + 1) if i * every_s < duration]
        times = times[:max_tiles]
        c, r = _grid(len(times), cols)
        vf = f"fps=1/{every_s},scale={width}:-2,tile={c}x{r}:padding=4:margin=4:color={GRAPHITE}"
        cmd = [ffmpeg, "-v", "error", "-y", "-i", source, "-vf", vf, "-frames:v", "1", "-update", "1", str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not out.is_file():
            raise StudioError(f"contact sheet failed: {proc.stderr.strip()[-300:]}")
        return {"out": str(out), "kind": "video", "tiles": len(times), "grid": [c, r], "every_s": every_s, "times_s": times, "command": cmd}

    files = _sequence_files(source)
    if not files:
        raise StudioError(f"{source}: no readable image files")
    if every_n is None:
        every_n = max(1, math.ceil(len(files) / max_tiles))
    picked = files[::every_n][:max_tiles]
    c, r = _grid(len(picked), cols)
    with tempfile.TemporaryDirectory() as tmp:
        listing = Path(tmp) / "frames.txt"
        listing.write_text("".join(f"file '{p.resolve()}'\nduration 1\n" for p in picked) + f"file '{picked[-1].resolve()}'\n", encoding="utf-8")
        vf = f"scale={width}:-2,tile={c}x{r}:padding=4:margin=4:color={GRAPHITE}"
        cmd = [ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-vf", vf, "-fps_mode", "passthrough",
               "-frames:v", "1", "-update", "1", str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out.is_file():
        raise StudioError(f"contact sheet failed: {proc.stderr.strip()[-300:]}")
    return {"out": str(out), "kind": "sequence", "tiles": len(picked), "grid": [c, r], "every_n": every_n, "files": [str(p) for p in picked], "command": cmd}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="video file, frames folder, or quoted glob")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cols", type=int, default=9)
    ap.add_argument("--every-s", type=float, help="video: seconds between tiles")
    ap.add_argument("--every-n", type=int, help="sequence: take every n-th frame")
    ap.add_argument("--width", type=int, default=216, help="tile width in px")
    ap.add_argument("--max-tiles", type=int, default=90)
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = ap.parse_args(argv)
    try:
        summary = make_contact_sheet(args.source, args.out, args.cols, args.every_s, args.every_n, args.width, args.max_tiles)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    summary.pop("command", None)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"{summary['out']}: {summary['tiles']} tiles, grid {summary['grid'][0]}x{summary['grid'][1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
