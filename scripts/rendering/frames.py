"""Frame-sequence inspection shared by render_scene.py and check_frames.py (stdlib + ffmpeg only).

Frames follow docs/architecture/media-contracts.md: `<frames_dir>/NNNN.png`, 4-digit scene-local
frame numbers from 0001, PNG RGB 8-bit.
"""
from __future__ import annotations

import re
import struct
import subprocess
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FRAME_NAME = re.compile(r"^(\d{4,})\.png$")

# A frame is "black" when at least BLACK_AMOUNT % of its pixels have full-range luma below
# BLACK_THRESHOLD (0-255). 12 sits just above #0B0B0B, so Graphite (#1E2126, luma 32) and dark
# space scenes pass, while pure black (which the house style forbids) and empty renders fail.
BLACK_THRESHOLD = 12
BLACK_AMOUNT = 99


def frame_path(frames_dir: Path, frame: int) -> Path:
    return frames_dir / f"{frame:04d}.png"


def inspect_png(path: Path, deep: bool = False) -> dict:
    """Check that a PNG is complete without decoding pixels.

    Walks the chunk structure (signature, IHDR, ..., IEND) so a file cut off mid-write is caught.
    With deep=True every chunk CRC is verified too (reads the whole file).
    Returns {"ok", "reason", "width", "height", "bytes"}; reason is one of
    zero_byte, not_png, bad_ihdr, truncated, bad_crc, no_iend, unreadable.
    """
    result: dict = {"ok": False, "reason": None, "width": None, "height": None, "bytes": 0}
    try:
        size = path.stat().st_size
    except OSError:
        result["reason"] = "unreadable"
        return result
    result["bytes"] = size
    if size == 0:
        result["reason"] = "zero_byte"
        return result
    try:
        with path.open("rb") as fh:
            if fh.read(8) != PNG_SIGNATURE:
                result["reason"] = "not_png"
                return result
            first = True
            while True:
                header = fh.read(8)
                if len(header) < 8:
                    result["reason"] = "truncated" if header or not first else "no_iend"
                    return result
                length, ctype = struct.unpack(">I4s", header)
                if first:
                    if ctype != b"IHDR" or length != 13:
                        result["reason"] = "bad_ihdr"
                        return result
                    data = fh.read(13)
                    crc = fh.read(4)
                    if len(data) < 13 or len(crc) < 4:
                        result["reason"] = "truncated"
                        return result
                    if zlib.crc32(ctype + data) & 0xFFFFFFFF != struct.unpack(">I", crc)[0]:
                        result["reason"] = "bad_crc"
                        return result
                    result["width"], result["height"] = struct.unpack(">II", data[:8])
                    first = False
                    continue
                if deep:
                    data = fh.read(length)
                    crc = fh.read(4)
                    if len(data) < length or len(crc) < 4:
                        result["reason"] = "truncated"
                        return result
                    if zlib.crc32(ctype + data) & 0xFFFFFFFF != struct.unpack(">I", crc)[0]:
                        result["reason"] = "bad_crc"
                        return result
                else:
                    end = fh.tell() + length + 4
                    if end > size:
                        result["reason"] = "truncated"
                        return result
                    fh.seek(end)
                if ctype == b"IEND":
                    result["ok"] = True
                    return result
    except OSError:
        result["reason"] = "unreadable"
        return result


@dataclass
class ScanResult:
    expected: list[int]
    valid: list[int] = field(default_factory=list)
    missing: list[int] = field(default_factory=list)
    zero_byte: list[int] = field(default_factory=list)
    unreadable: list[int] = field(default_factory=list)  # truncated, not PNG, bad CRC
    wrong_size: list[int] = field(default_factory=list)
    black: list[int] = field(default_factory=list)
    extra: list[int] = field(default_factory=list)  # numbered frames outside the expected range
    sizes: dict[int, tuple[int, int]] = field(default_factory=dict)

    @property
    def invalid(self) -> list[int]:
        return sorted(set(self.zero_byte) | set(self.unreadable) | set(self.wrong_size) | set(self.black))

    @property
    def usable(self) -> list[int]:
        bad = set(self.black)
        return [f for f in self.valid if f not in bad]

    @property
    def to_render(self) -> list[int]:
        return sorted(set(self.missing) | set(self.invalid))

    def as_dict(self) -> dict:
        return {
            "expected": len(self.expected),
            "valid": len(self.usable),
            "missing": self.missing,
            "zero_byte": self.zero_byte,
            "unreadable": self.unreadable,
            "wrong_size": self.wrong_size,
            "black": self.black,
            "extra": self.extra,
            "to_render": self.to_render,
            "to_render_ranges": frame_ranges(self.to_render),
        }


def numbered_frames(frames_dir: Path) -> dict[int, Path]:
    found: dict[int, Path] = {}
    if frames_dir.is_dir():
        for p in frames_dir.iterdir():
            m = FRAME_NAME.match(p.name)
            if m and p.is_file():
                found[int(m.group(1))] = p
    return found


def scan_frames(
    frames_dir: Path,
    expected: Iterable[int],
    width: int | None = None,
    height: int | None = None,
    deep: bool = False,
) -> ScanResult:
    exp = sorted(set(expected))
    res = ScanResult(expected=exp)
    present = numbered_frames(frames_dir)
    exp_set = set(exp)
    res.extra = sorted(f for f in present if f not in exp_set)
    for f in exp:
        p = present.get(f)
        if p is None:
            res.missing.append(f)
            continue
        info = inspect_png(p, deep=deep)
        if not info["ok"]:
            (res.zero_byte if info["reason"] == "zero_byte" else res.unreadable).append(f)
            continue
        res.sizes[f] = (info["width"], info["height"])
        if width is not None and height is not None and (info["width"], info["height"]) != (width, height):
            res.wrong_size.append(f)
            continue
        res.valid.append(f)
    return res


def detect_black(
    paths: list[Path],
    ffmpeg: str = "ffmpeg",
    threshold: int = BLACK_THRESHOLD,
    amount: int = BLACK_AMOUNT,
) -> list[int]:
    """Return the indexes (into `paths`) of frames that are black, using ffmpeg's blackframe filter.

    Frames go through the concat demuxer (one entry per file), so gaps in numbering don't matter.
    format=gray gives full-range luma: pure black is 0, Graphite #1E2126 is 32.
    """
    if not paths:
        return []
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
        for p in paths:
            escaped = str(p.resolve()).replace("'", "'\\''")
            fh.write(f"file '{escaped}'\nduration 0.04\n")
        list_path = Path(fh.name)
    try:
        cmd = [
            ffmpeg, "-hide_banner", "-nostats", "-f", "concat", "-safe", "0", "-i", str(list_path),
            "-vf", f"format=gray,blackframe=amount={amount}:threshold={threshold}",
            "-fps_mode", "passthrough", "-f", "null", "-",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg blackframe failed: {proc.stderr.strip()[-400:]}")
        hits = sorted({int(m.group(1)) for m in re.finditer(r"blackframe.*?frame:(\d+)", proc.stderr)})
        return [i for i in hits if 0 <= i < len(paths)]
    finally:
        list_path.unlink(missing_ok=True)


def add_black(res: ScanResult, frames_dir: Path, ffmpeg: str = "ffmpeg", only: Iterable[int] | None = None) -> ScanResult:
    """Run black detection on the valid frames (or the `only` subset of them) and record hits."""
    candidates = [f for f in res.valid if only is None or f in set(only)]
    hits = detect_black([frame_path(frames_dir, f) for f in candidates], ffmpeg=ffmpeg)
    res.black = sorted(set(res.black) | {candidates[i] for i in hits})
    return res


def frame_ranges(frames: Iterable[int]) -> str:
    nums = sorted(set(frames))
    if not nums:
        return ""
    parts = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        parts.append(f"{start}" if start == prev else f"{start}-{prev}")
        start = prev = n
    parts.append(f"{start}" if start == prev else f"{start}-{prev}")
    return ", ".join(parts)


def parse_frame_range(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", text)
    if not m:
        raise ValueError(f"bad frame range '{text}' (use a or a-b)")
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else a
    if a < 1 or b < a:
        raise ValueError(f"bad frame range '{text}'")
    return a, b


def scaled_size(width: int, height: int, percentage: int) -> tuple[int, int]:
    """Output size Blender writes for a base resolution and resolution_percentage (truncates)."""
    return int(width * percentage / 100), int(height * percentage / 100)
