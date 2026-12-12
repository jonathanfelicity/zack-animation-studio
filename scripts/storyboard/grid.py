"""Compose still images into contact-sheet grids with ffmpeg (no drawtext: labels are rendered into
the stills themselves). Used by scripts/blender/blocking.py and scripts/storyboard/style_sheet.py.

    uv run scripts/storyboard/grid.py --out sheet.png --cols 2 [--cell 270x480] [--pad 8] a.png b.png …

Cells are scaled to one size, padded with a Graphite border and placed row by row; empty cells at
the end of the last row are filled with Graphite. Rows with different counts can be made with
`rows=[[…], […]]` from Python (compose_rows).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

GRAPHITE = "0x1E2126"


def _ffmpeg() -> str:
    return "ffmpeg"


def compose_rows(rows: list[list[Path]], out: Path, cell: tuple[int, int], pad: int = 8,
                 ffmpeg: str | None = None, background: str = GRAPHITE) -> Path:
    """Place rows of images on a grid (cols = longest row). Every image is scaled to `cell`."""
    rows = [r for r in rows if r]
    if not rows:
        raise ValueError("no images to compose")
    cols = max(len(r) for r in rows)
    cw, ch = cell
    pw, ph = cw + 2 * pad, ch + 2 * pad
    inputs: list[str] = []
    filters: list[str] = []
    layout: list[str] = []
    idx = 0
    for r, row in enumerate(rows):
        for c, img in enumerate(row):
            inputs += ["-i", str(img)]
            filters.append(f"[{idx}:v]scale={cw}:{ch}:force_original_aspect_ratio=decrease,"
                           f"pad={pw}:{ph}:(ow-iw)/2:(oh-ih)/2:color={background},setsar=1,format=rgb24[c{idx}]")
            layout.append(f"{c * pw}_{r * ph}")
            idx += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    total_w, total_h = cols * pw, len(rows) * ph
    if idx == 1:
        graph = f"{filters[0]};[c0]pad={total_w}:{total_h}:0:0:color={background}[out]"
    else:
        stack_in = "".join(f"[c{i}]" for i in range(idx))
        graph = ";".join(filters) + f";{stack_in}xstack=inputs={idx}:layout={'|'.join(layout)}:fill={background}[out]"
    cmd = [ffmpeg or _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *inputs,
           "-filter_complex", graph, "-map", "[out]", "-frames:v", "1", "-update", "1", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg grid failed: {proc.stderr.strip()[-500:]}")
    return out


def compose_grid(images: list[Path], out: Path, cols: int, cell: tuple[int, int], pad: int = 8, ffmpeg: str | None = None) -> Path:
    rows = [images[i:i + cols] for i in range(0, len(images), cols)]
    return compose_rows(rows, out, cell, pad, ffmpeg)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Compose images into a padded grid PNG with ffmpeg.")
    p.add_argument("images", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--cols", type=int, default=2)
    p.add_argument("--cell", default="270x480", help="cell size WxH (images are scaled to fit)")
    p.add_argument("--pad", type=int, default=8)
    args = p.parse_args(argv)
    w, h = (int(v) for v in args.cell.lower().split("x"))
    missing = [i for i in args.images if not Path(i).exists()]
    if missing:
        print(f"error: missing images: {missing}", file=sys.stderr)
        return 2
    compose_grid([Path(i) for i in args.images], Path(args.out), args.cols, (w, h), args.pad)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
