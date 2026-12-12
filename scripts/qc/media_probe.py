"""ffprobe / ffmpeg measurements used by video QC (quality-control-director).

Every function runs a real ffprobe or ffmpeg command on this machine and parses its output with the
exact key patterns documented in .claude/skills/quality-control-director/references/automated-checks.md.
Nothing here judges a result: the check modules compare these numbers with the delivery spec.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core.paths import CONFIG_DIR, StudioError  # noqa: E402

Interval = tuple[float, float, float]  # (start_s, end_s, duration_s)


def tool(name: str) -> str:
    """Path to ffmpeg/ffprobe: config/studio.json → tools, else PATH."""
    try:
        configured = json.loads((CONFIG_DIR / "studio.json").read_text(encoding="utf-8"))["tools"].get(name)
    except (OSError, ValueError, KeyError):
        configured = None
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which(name)
    if not found:
        raise StudioError(f"{name} not found (config/studio.json tools.{name} or PATH)")
    return found


def _run(cmd: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe(path: Path) -> dict[str, Any]:
    """A1: stream and format properties as parsed ffprobe JSON."""
    entries = (
        "stream=index,codec_type,codec_name,profile,width,height,sample_aspect_ratio,pix_fmt,r_frame_rate,"
        "avg_frame_rate,color_range,color_space,color_transfer,color_primaries,sample_rate,channels,duration,"
        "start_time,nb_frames:format=format_name,duration,size,bit_rate"
    )
    proc = _run([tool("ffprobe"), "-v", "error", "-show_entries", entries, "-of", "json", str(path)])
    if proc.returncode != 0:
        raise StudioError(f"ffprobe failed on {path}: {proc.stderr.strip()[:300]}")
    return json.loads(proc.stdout or "{}")


def streams(info: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [s for s in info.get("streams", []) if s.get("codec_type") == kind]


def count_frames(path: Path) -> int | None:
    """A2: decoded video frame count (decodes the whole stream)."""
    proc = _run([tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-count_frames",
                 "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)])
    text = proc.stdout.strip().split("\n")[0].strip().rstrip(",")
    return int(text) if text.isdigit() else None


def moov_before_mdat(path: Path) -> bool | None:
    """True when the MP4 'moov' atom precedes 'mdat' (i.e. +faststart). None if neither atom is found."""
    with open(path, "rb") as fh:
        pos = 0
        size_total = path.stat().st_size
        while pos < size_total:
            fh.seek(pos)
            header = fh.read(16)
            if len(header) < 8:
                return None
            size = int.from_bytes(header[:4], "big")
            kind = header[4:8]
            if kind == b"moov":
                return True
            if kind == b"mdat":
                return False
            if size == 1:
                size = int.from_bytes(header[8:16], "big")
            elif size == 0:
                return None
            if size < 8:
                return None
            pos += size
    return None


_BLACK = re.compile(r"black_start:\s*([0-9.]+)\s+black_end:\s*([0-9.]+)\s+black_duration:\s*([0-9.]+)")
_FREEZE = re.compile(r"lavfi\.freezedetect\.freeze_(start|duration|end):\s*([0-9.]+)")
_SILENCE = re.compile(r"silence_(start|end):\s*(-?[0-9.]+)")
_VOLUME = re.compile(r"(mean_volume|max_volume):\s*(-?[0-9.]+|-inf) dB")


def _pair_events(events: list[tuple[str, float]], start_key: str, end_key: str, duration: float) -> list[Interval]:
    out: list[Interval] = []
    current: float | None = None
    for key, value in events:
        if key == start_key:
            current = max(0.0, value)
        elif key == end_key and current is not None:
            out.append((current, value, round(value - current, 4)))
            current = None
    if current is not None:  # still black/frozen/silent at end of file
        out.append((current, duration, round(duration - current, 4)))
    return out


def video_detectors(path: Path, duration: float, freeze_d: float = 1.0) -> dict[str, Any]:
    """A3 + A4 in one decode: every black interval (d=0, so single flash frames show) and freezes ≥ freeze_d."""
    vf = f"blackdetect=d=0:pic_th=0.98:pix_th=0.10,freezedetect=n=-60dB:d={freeze_d}"
    proc = _run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-map", "0:v:0", "-vf", vf, "-an", "-f", "null", "-"])
    log = proc.stderr
    if proc.returncode != 0:
        raise StudioError(f"ffmpeg video detectors failed on {path}: {log.strip()[-300:]}")
    black = [(float(a), float(b), float(c)) for a, b, c in _BLACK.findall(log)]
    events = [(k, float(v)) for k, v in _FREEZE.findall(log) if k in ("start", "end")]
    freezes = _pair_events(events, "start", "end", duration)
    return {"black": black, "freezes": freezes, "log": log}


def audio_detectors(path: Path, duration: float, target: dict[str, float], silence_db: float = -50.0, silence_d: float = 1.0) -> dict[str, Any]:
    """A5 + A6 + A7 in one decode: programme silences, volumedetect, loudnorm measurement (JSON)."""
    af = (
        f"silencedetect=noise={silence_db}dB:d={silence_d},volumedetect,"
        f"loudnorm=I={target['target_lufs']}:TP={target['true_peak_dbtp']}:LRA={target['lra']}:print_format=json"
    )
    proc = _run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", af, "-f", "null", "-"])
    log = proc.stderr
    if proc.returncode != 0:
        raise StudioError(f"ffmpeg audio detectors failed on {path}: {log.strip()[-300:]}")
    events = [(k, float(v)) for k, v in _SILENCE.findall(log)]
    silences = _pair_events(events, "start", "end", duration)
    vol = {k: (float("-inf") if v == "-inf" else float(v)) for k, v in _VOLUME.findall(log)}
    loud: dict[str, Any] = {}
    if "{" in log:
        try:
            loud = json.loads(log[log.rindex("{"): log.rindex("}") + 1])
        except ValueError:
            loud = {}
    return {
        "silences": silences,
        "mean_volume_db": vol.get("mean_volume"),
        "max_volume_db": vol.get("max_volume"),
        "integrated_lufs": _num(loud.get("input_i")),
        "true_peak_dbtp": _num(loud.get("input_tp")),
        "lra": _num(loud.get("input_lra")),
        "log": log,
    }


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def silence_ends(path: Path, noise_db: float = -45.0, d: float = 0.2) -> tuple[list[float], list[Interval]]:
    """A5 onset scan on a narration stem: every silence_end (speech onset) and the silences themselves."""
    proc = _run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-af", f"silencedetect=noise={noise_db}dB:d={d}", "-f", "null", "-"])
    if proc.returncode != 0:
        raise StudioError(f"ffmpeg silencedetect failed on {path}: {proc.stderr.strip()[-300:]}")
    events = [(k, float(v)) for k, v in _SILENCE.findall(proc.stderr)]
    ends = [v for k, v in events if k == "end"]
    begins_silent = bool(events) and events[0][0] == "start" and events[0][1] <= 0.01
    if not begins_silent:  # sound from the first sample: that is an onset too
        ends = [0.0] + ends
    return sorted(set(ends)), _pair_events(events, "start", "end", float("inf"))


def mean_volume(path: Path) -> float | None:
    proc = _run([tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-vn", "-f", "null", "-"])
    vol = {k: v for k, v in _VOLUME.findall(proc.stderr)}
    value = vol.get("mean_volume")
    if value is None:
        return None
    return float("-inf") if value == "-inf" else float(value)


def grab_frame(path: Path, t: float, out: Path) -> bool:
    """A9: one frame at time t (seconds) as PNG."""
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = _run([tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-frames:v", "1", "-update", "1", str(out)])
    return proc.returncode == 0 and out.is_file() and out.stat().st_size > 0


def waveform(path: Path, out: Path) -> bool:
    """A10: waveform image in Ember Orange."""
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = _run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(path), "-filter_complex",
                 "[0:a]aformat=channel_layouts=mono,showwavespic=s=1600x240:colors=0xFF6A2B", "-frames:v", "1", "-update", "1", str(out)])
    return proc.returncode == 0 and out.is_file()


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_state(path: Path) -> str:
    """'ok', 'zero_byte', 'bad_signature' or 'truncated' (no IEND chunk at the end)."""
    size = path.stat().st_size
    if size == 0:
        return "zero_byte"
    with open(path, "rb") as fh:
        if fh.read(8) != PNG_SIGNATURE:
            return "bad_signature"
        fh.seek(max(0, size - 12))
        tail = fh.read(12)
    return "ok" if b"IEND" in tail else "truncated"
