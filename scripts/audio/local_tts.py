#!/usr/bin/env python3
"""Local DRAFT narration with the macOS `say` command: free and offline, for previews and pipeline tests.

    uv run scripts/audio/local_tts.py --project <slug|path> [--voice Samantha] [--rate 155] [--scenes s01,s02]

Each sentence is spoken separately, trimmed to its speech and joined with the script's pause (pause_after_s,
default 0.30 s), so sentence boundaries are exact. Character timing inside a sentence is ESTIMATED (spread by
character weight over the measured sentence span) and labelled alignment_basis "estimated".

Licence: Apple's macOS 27 Software License Agreement §2.F allows System Voices only "to create your own original
content and projects for your personal, non-commercial use" and forbids their use "in a profit, non-profit, public
sharing or commercial context". So narration.json gets provider "macos_say", draft true and commercial_use
"not_allowed": never publish this audio. QC blocks it in a final delivery; replace it with elevenlabs_tts.py.

Disabled by default: the user asked (2026-12-12) for ElevenLabs on all narration, so the command line refuses to
run while config/voices.json → local_draft.enabled is false. The unit tests call build() directly.
"""
from __future__ import annotations

import argparse
import array
import os
import re
import subprocess
import sys
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import audio_common as ac
from studio_core.log import get_logger

SAY = "/usr/bin/say"
DEFAULT_GAP_S = 0.30
CREATED_BY = "elevenlabs-voice-director"
SLA_NOTE = ("Apple macOS 27 Software License Agreement §2.F (https://www.apple.com/legal/sla/docs/macOS27.pdf, read 2026-12-12): "
            "System Voices may be used while running the Apple Software and to create original content for personal, "
            "non-commercial use; no use, recording, publishing or redistribution in a profit, non-profit, public sharing or "
            "commercial context. Draft for internal previews and tooling tests only: replace with ElevenLabs narration before delivery.")
TRIM = ("silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.02,areverse,"
        "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,areverse")
_VOICE_LINE = re.compile(r"^(.+?)\s+([a-z]{2,3}_[A-Z0-9]{2,3})\s+#")


def char_weight(ch: str) -> float:
    if ch.isalnum():
        return 1.0
    if ch.isspace():
        return 0.5
    if ch in ",;:—–-":
        return 2.5
    return 0.6


def installed_voices() -> list[tuple[str, str]]:
    proc = subprocess.run([SAY, "-v", "?"], capture_output=True, text=True)
    if proc.returncode != 0:
        raise ac.StudioError("`say -v ?` failed: is this macOS?")
    return [(m.group(1).strip(), m.group(2)) for m in map(_VOICE_LINE.match, proc.stdout.splitlines()) if m]


def resolve_voice(name: str) -> str:
    voices = installed_voices()
    for full, _ in voices:
        if full == name or full.split(" (")[0] == name:
            return full
    english = sorted({full for full, loc in voices if loc.startswith("en_")})
    raise ac.StudioError(f"macOS voice '{name}' is not installed. English voices: {', '.join(english[:20])}")


def say_sentence(text: str, voice: str, rate: int, work: Path, stem: str) -> list[int]:
    """Speak one sentence; return trimmed mono 48 kHz int16 samples."""
    txt, aiff, wav = work / f"{stem}.txt", work / f"{stem}.aiff", work / f"{stem}.wav"
    txt.write_text(text, encoding="utf-8")
    proc = subprocess.run([SAY, "-v", voice, "-r", str(rate), "-o", str(aiff), "-f", str(txt)], capture_output=True, text=True)
    if proc.returncode != 0 or not aiff.is_file():
        raise ac.StudioError(f"say failed for {stem}: {proc.stderr.strip()[:200]}")
    ac.ffmpeg("-i", str(aiff), "-af", TRIM, "-ar", str(ac.SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(wav))
    with wave.open(str(wav), "rb") as fh:
        frames = fh.readframes(fh.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
    if sys.byteorder == "big":
        samples.byteswap()
    if len(samples) < ac.SAMPLE_RATE // 20:
        raise ac.StudioError(f"say produced almost no audio for {stem}")
    return list(samples)


def estimate_alignment(sentences: list[dict[str, Any]], spans: list[tuple[float, float]]) -> dict[str, list]:
    """Characters of text_sent (sentences joined by single spaces) with estimated times inside each measured span."""
    chars: list[str] = []
    starts: list[float] = []
    ends: list[float] = []
    for k, (sent, (a, b)) in enumerate(zip(sentences, spans)):
        text = sent["text"]
        weights = [char_weight(c) for c in text]
        total = sum(weights) or 1.0
        t = a
        for c, w in zip(text, weights):
            d = (b - a) * w / total
            chars.append(c)
            starts.append(round(t, 4))
            ends.append(round(t + d, 4))
            t += d
        ends[-1] = round(b, 4)
        if k + 1 < len(sentences):  # the joining space spans the pause
            chars.append(" ")
            starts.append(round(b, 4))
            ends.append(round(spans[k + 1][0], 4))
    return {"characters": chars, "character_start_times_seconds": starts, "character_end_times_seconds": ends}


def render_segment(seg: dict[str, Any], voice: str, rate: int, out: Path, work: Path) -> dict[str, Any]:
    audio = array.array("h")
    spans = []
    for k, sent in enumerate(seg["sentences"]):
        samples = say_sentence(sent["text"], voice, rate, work, f"{seg['id']}_{k}")
        start = len(audio) / ac.SAMPLE_RATE
        audio.extend(samples)
        spans.append((start, len(audio) / ac.SAMPLE_RATE))
        if k + 1 < len(seg["sentences"]):
            gap = sent.get("pause_after_s")
            audio.extend([0] * int(round((DEFAULT_GAP_S if gap is None else gap) * ac.SAMPLE_RATE)))
    if sys.byteorder == "big":
        audio.byteswap()
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{out.name}.", suffix=".part", dir=out.parent)
    os.close(fd)
    with wave.open(tmp, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(ac.SAMPLE_RATE)
        fh.writeframes(audio.tobytes())
    os.chmod(tmp, 0o644)
    os.replace(tmp, out)
    return {"spans": spans, "alignment": estimate_alignment(seg["sentences"], spans)}


def build(project_dir: Path, voice_name: str, rate: int | None, scenes: set[str] | None, replace_elevenlabs: bool, logger) -> dict[str, Any]:
    script = ac.load_doc(project_dir, "script/script.json")
    previous = ac.load_doc(project_dir, "narration/narration.json", required=False)
    paid_audio = previous and previous.get("provider") == "elevenlabs" and any(
        s.get("status") == "ok" and (project_dir / s["file"]).is_file() for s in previous["segments"])
    if paid_audio and not replace_elevenlabs:
        raise ac.StudioError("narration.json holds ElevenLabs narration; refusing to replace paid audio with a draft (--replace-elevenlabs)")
    voice = resolve_voice(voice_name)
    rate = int(rate or script.get("words_per_minute") or ac.studio_config()["defaults"]["words_per_minute"])
    wpm = int(script.get("words_per_minute") or rate)
    old = {s["id"]: s for s in previous["segments"]} if previous and previous.get("provider") == "macos_say" else {}
    segments = []
    with tempfile.TemporaryDirectory(prefix="studio-say-") as tmp:
        work = Path(tmp)
        for seg in ac.segment_texts(script):
            sid = seg["id"]
            th = ac.sha256_json({"text": seg["text_sent"], "provider": "macos_say", "voice": voice, "rate": rate,
                                 "pauses": [s.get("pause_after_s") for s in seg["sentences"]]})
            prev = old.get(sid)
            audio_rel, align_rel = f"narration/audio/{sid}.wav", f"narration/alignment/{sid}.json"
            reusable = bool(prev) and (project_dir / audio_rel).is_file()
            if scenes is not None:
                keep = sid not in scenes and reusable
            else:
                keep = reusable and prev.get("text_hash") == th
            if keep:
                segments.append(prev)
                continue
            result = render_segment(seg, voice, rate, project_dir / audio_rel, work)
            ac.write_json_atomic(project_dir / align_rel, {
                "provider": "macos_say", "basis": "estimated", "voice": voice, "rate_wpm": rate, "text_sent": seg["text_sent"],
                "sentence_spans_s": [[round(a, 4), round(b, 4)] for a, b in result["spans"]],
                "note": "Sentence spans are measured; per-character times inside each sentence are estimated.",
                "alignment": result["alignment"],
            })
            path = project_dir / audio_rel
            entry = {"id": sid, "text_sent": seg["text_sent"], "file": audio_rel, "alignment_file": align_rel,
                     "duration_s": round(ac.decoded_duration(path), 3), "sample_rate": ac.SAMPLE_RATE, "characters": 0,
                     "attempts": 1, "status": "ok", "sha256": ac.sha256_file(path), "text_hash": th,
                     "generated_at": ac.now_iso(), "alignment_basis": "estimated", "credits": 0}
            segments.append(entry)
            logger.info("%s: %.2fs draft (%s, %d wpm)", sid, entry["duration_s"], voice, rate)
    doc = {
        "meta": ac.new_meta("narration", ac.project_slug(project_dir), CREATED_BY, previous,
                            "DRAFT narration from macOS `say` (local_tts.py). Not deliverable; replace with ElevenLabs."),
        "provider": "macos_say",
        "draft": True,
        "voice": {"profile": "local_draft", "voice_id": f"macos_say:{voice}", "voice_name": f"{voice} (macOS System Voice)",
                  "model_id": "macos_say", "output_format": "wav_48000", "settings": {"speed": round(min(2.0, max(0.5, rate / wpm)), 3)}},
        "script_hash": ac.sha256_file(project_dir / "script" / "script.json"),
        "license_check": {"plan": "macOS System Voices", "commercial_use": "not_allowed", "attribution_required": False,
                          "checked_at": datetime.now(timezone.utc).date().isoformat(), "notes": SLA_NOTE},
        "segments": segments,
        "total_duration_s": round(sum(s["duration_s"] for s in segments), 3),
        "total_characters": 0,
    }
    ac.write_doc(project_dir / "narration" / "narration.json", doc, "narration")
    return doc


def main(argv: list[str] | None = None) -> int:
    cfg = ac.voices_config().get("local_draft", {})
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--voice", default=cfg.get("voice", "Samantha"), help="installed macOS voice (say -v '?')")
    ap.add_argument("--rate", type=int, default=cfg.get("rate_wpm"), help="words per minute (default: script words_per_minute)")
    ap.add_argument("--scenes", help="comma-separated scene ids to re-render")
    ap.add_argument("--replace-elevenlabs", action="store_true", help="allow replacing ElevenLabs narration.json with a draft")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    if not cfg.get("enabled", False):
        print("error: local draft narration is disabled (config/voices.json → local_draft.enabled is false): "
              "the user wants ElevenLabs for all narration. Use scripts/audio/elevenlabs_tts.py.", file=sys.stderr)
        return 2
    try:
        project_dir = ac.resolve_project(args.project)
        logger = get_logger(project_dir, args.verbose)
        scenes = {s.strip() for s in args.scenes.split(",")} if args.scenes else None
        doc = build(project_dir, args.voice, args.rate, scenes, args.replace_elevenlabs, logger)
        print(f"DRAFT narration: {len(doc['segments'])} segments, {doc['total_duration_s']:.2f}s, voice {doc['voice']['voice_name']}. "
              "Not deliverable (macOS licence): previews and tests only.")
        return 0
    except ac.StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
