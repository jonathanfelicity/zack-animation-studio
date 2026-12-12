"""Shared helpers for scripts/audio: project documents, TTS text preparation, ffmpeg/ffprobe, loudness, alignment.

Every tool in scripts/audio imports this module. It puts scripts/pipeline on sys.path so the studio_core
helpers (schemas, atomic JSON writes, redacting logger, project paths) are available.
"""
from __future__ import annotations

import difflib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, sha256_file, sha256_json, write_json_atomic  # noqa: E402
from studio_core.paths import CONFIG_DIR, ROOT, StudioError, resolve_project  # noqa: E402

__all__ = [
    "CONFIG_DIR", "ROOT", "StudioError", "resolve_project", "load_json", "now_iso", "sha256_file", "sha256_json",
    "write_json_atomic", "schemas",
]

SAMPLE_RATE = 48000


# ----- configuration -----------------------------------------------------------

def studio_config() -> dict[str, Any]:
    return load_json(CONFIG_DIR / "studio.json")


def audio_config() -> dict[str, Any]:
    return load_json(CONFIG_DIR / "audio.json")


def voices_config() -> dict[str, Any]:
    return load_json(CONFIG_DIR / "voices.json")


def tool_path(name: str) -> str:
    """ffmpeg / ffprobe from config/studio.json → tools, else PATH."""
    configured = studio_config().get("tools", {}).get(name)
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which(name)
    if not found:
        raise StudioError(f"{name} not found (config/studio.json → tools.{name} or PATH)")
    return found


def run(cmd: list[str], *, capture: bool = True) -> subprocess.CompletedProcess:
    """Run a command; raise StudioError with the tail of stderr on failure."""
    proc = subprocess.run(cmd, capture_output=capture, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-6:]
        raise StudioError(f"{Path(cmd[0]).name} failed (exit {proc.returncode}): " + " | ".join(tail))
    return proc


def ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return run([tool_path("ffmpeg"), "-hide_banner", "-nostdin", "-y", *args])


# ----- project documents ---------------------------------------------------------

def load_doc(project_dir: Path, rel: str, required: bool = True) -> dict[str, Any] | None:
    path = project_dir / rel
    if not path.is_file():
        if required:
            raise StudioError(f"Missing {rel} in {project_dir}")
        return None
    return load_json(path)


def write_doc(path: Path, doc: dict[str, Any], schema: str) -> None:
    """Validate against the schema first; never write an invalid document."""
    errors = schemas.validate(doc, schema)
    if errors:
        raise StudioError(f"{path.name} would not validate against '{schema}': " + "; ".join(errors[:5]))
    write_json_atomic(path, doc)


def new_meta(schema: str, project: str, created_by: str, previous: dict[str, Any] | None, notes: str | None = None) -> dict[str, Any]:
    now = now_iso()
    old = (previous or {}).get("meta", {})
    meta = {
        "schema": schema,
        "version": 1,
        "project": project,
        "created_by": created_by,
        "created_at": old.get("created_at", now),
        "updated_at": now,
        "revision": int(old.get("revision", 0)) + 1,
    }
    if notes:
        meta["notes"] = notes
    return meta


def project_slug(project_dir: Path) -> str:
    proj = load_doc(project_dir, "project.json", required=False) or {}
    return proj.get("slug") or proj.get("meta", {}).get("project") or project_dir.name


def project_fps(project_dir: Path) -> int:
    proj = load_doc(project_dir, "project.json", required=False) or {}
    return int(proj.get("brief", {}).get("fps") or studio_config()["defaults"]["fps"])


def is_monetized(project_dir: Path) -> bool:
    proj = load_doc(project_dir, "project.json", required=False) or {}
    return bool(proj.get("brief", {}).get("monetized"))


# ----- TTS text preparation --------------------------------------------------------

def apply_pronunciations(text: str, pronunciations: list[dict[str, str]]) -> str:
    """Whole-word, case-preserving substitutions from script.json → pronunciations."""
    for item in pronunciations or []:
        term, say_as = item["term"], item["say_as"]
        if not term:
            continue
        pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)

        def repl(match: re.Match[str], say_as: str = say_as) -> str:
            found = match.group(0)
            if found[:1].isupper() and say_as[:1].islower():
                return say_as[:1].upper() + say_as[1:]
            return say_as

        text = pattern.sub(repl, text)
    return text


def segment_texts(script: dict[str, Any]) -> list[dict[str, Any]]:
    """Per script segment: id, prepared sentence texts (with ids and pauses) and text_sent (sentences joined by single spaces)."""
    prons = script.get("pronunciations", [])
    out = []
    for seg in script["segments"]:
        sentences = [
            {"id": s["id"], "text": apply_pronunciations(" ".join(s["text"].split()), prons), "pause_after_s": s.get("pause_after_s")}
            for s in seg["sentences"]
        ]
        out.append({"id": seg["id"], "sentences": sentences, "text_sent": " ".join(s["text"] for s in sentences)})
    return out


# ----- measuring audio ------------------------------------------------------------

def probe_audio(path: Path) -> dict[str, Any]:
    """Codec, sample rate and channels from the first audio stream."""
    proc = run([tool_path("ffprobe"), "-v", "error", "-select_streams", "a:0",
                "-show_entries", "stream=codec_name,sample_rate,channels", "-of", "json", str(path)])
    streams = json.loads(proc.stdout or "{}").get("streams") or []
    if not streams:
        raise StudioError(f"{path}: no audio stream")
    st = streams[0]
    return {"codec": st.get("codec_name"), "sample_rate": int(st.get("sample_rate", 0)), "channels": int(st.get("channels", 0))}


def decoded_duration(path: Path) -> float:
    """Duration by decoding the whole file (not the container header estimate)."""
    proc = run([tool_path("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-i", str(path),
                "-map", "0:a:0", "-f", "null", "-progress", "pipe:1", "-"])
    values = re.findall(r"^out_time_us=(\d+)$", proc.stdout or "", re.MULTILINE)
    if not values:
        raise StudioError(f"{path}: could not decode audio to measure its duration")
    return int(values[-1]) / 1_000_000


def _num(value: Any) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isinf(f) or math.isnan(f) else f


def loudness(path: Path) -> dict[str, float | None]:
    """Integrated loudness (LUFS), true peak (dBTP) and LRA (LU) via ffmpeg loudnorm analysis. Silence gives None."""
    proc = subprocess.run([tool_path("ffmpeg"), "-hide_banner", "-nostdin", "-nostats", "-i", str(path),
                           "-af", "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr or "", re.DOTALL)
    if proc.returncode != 0 or not match:
        raise StudioError(f"{path}: loudness analysis failed")
    data = json.loads(match.group(0))
    i = _num(data.get("input_i"))
    if i is not None and i <= -70:
        i = None
    tp = _num(data.get("input_tp"))
    return {"integrated_lufs": i, "true_peak_dbtp": tp if i is not None else None, "lra": _num(data.get("input_lra")) if i is not None else None}


def peak_dbfs(path: Path) -> float | None:
    proc = subprocess.run([tool_path("ffmpeg"), "-hide_banner", "-nostdin", "-nostats", "-i", str(path),
                           "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    match = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", proc.stderr or "")
    if not match:
        raise StudioError(f"{path}: peak analysis failed")
    return _num(match.group(1))


# ----- alignment ----------------------------------------------------------------

def alignment_chars(doc: dict[str, Any], text_sent: str | None) -> dict[str, list]:
    """The alignment block whose characters reproduce text_sent; else the first usable block."""
    blocks = [b for b in (doc.get("alignment"), doc.get("normalized_alignment")) if b and b.get("characters")]
    if not blocks:
        raise StudioError("alignment has neither 'alignment' nor 'normalized_alignment' characters")
    for block in blocks:
        if text_sent is not None and "".join(block["characters"]) == text_sent:
            return block
    return blocks[0]


def sentence_spans(text_sent: str, sentence_texts: list[str], align_doc: dict[str, Any]) -> list[tuple[float, float]]:
    """(start_s, end_s) per sentence, relative to the audio file: first non-space character start → last character end.

    Sentences are located in order in the aligned character string. When the provider normalised the text so a
    sentence cannot be found verbatim, a character-level diff maps text_sent indices onto the aligned characters.
    """
    block = alignment_chars(align_doc, text_sent)
    chars = block["characters"]
    starts = block["character_start_times_seconds"]
    ends = block["character_end_times_seconds"]
    if not (len(chars) == len(starts) == len(ends)):
        raise StudioError("alignment arrays differ in length")
    aligned = "".join(chars)
    # character index in text_sent -> index in aligned string
    if aligned == text_sent:
        index_map = list(range(len(text_sent)))
    else:
        index_map = [-1] * len(text_sent)
        matcher = difflib.SequenceMatcher(a=text_sent, b=aligned, autojunk=False)
        for block_match in matcher.get_matching_blocks():
            for k in range(block_match.size):
                index_map[block_match.a + k] = block_match.b + k
    spans = []
    cursor = 0
    for text in sentence_texts:
        pos = text_sent.find(text, cursor)
        if pos < 0:
            raise StudioError(f"sentence not found in text_sent: {text[:40]!r}")
        cursor = pos + len(text)
        idxs = [index_map[i] for i in range(pos, pos + len(text)) if index_map[i] >= 0 and not text_sent[i].isspace()]
        if not idxs:
            raise StudioError(f"no aligned characters for sentence {text[:40]!r}")
        spans.append((float(starts[idxs[0]]), float(ends[idxs[-1]])))
    return spans


def rel(project_dir: Path, path: Path) -> str:
    return str(path.resolve().relative_to(project_dir.resolve()))


def resolve_media(project_dir: Path, rel_path: str) -> Path:
    """A media path from a document: relative to the project, else to the studio root."""
    in_project = project_dir / rel_path
    if in_project.exists():
        return in_project
    return ROOT / rel_path


def db_to_amp(db: float) -> float:
    return 10 ** (db / 20)
