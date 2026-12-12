#!/usr/bin/env python3
"""Measure a reference video's narration from its timed transcript.

    uv run scripts/research/transcript_metrics.py ref0007 [--json]
    uv run scripts/research/transcript_metrics.py path/to/transcript.txt [--json]

Reads the plain timed transcript written by fetch_reference.py ("[mm:ss.s–mm:ss.s] text"
per line) and prints the numbers the reference-analysis `script` and `hook` blocks need:
words, sentences, spoken duration, words per second, first sentence and its duration, words
spoken in the first 3 seconds, the longest pause and the non-speech tags ([Music], [Applause]).

Timing from platform captions is measured. Caption words, especially automatic ones, can be
wrong, and automatic captions often have no punctuation: `sentences_basis` says whether
sentences were counted from punctuation or estimated from pauses.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core.paths import ROOT, StudioError  # noqa: E402

TRANSCRIPTS_DIR = ROOT / "research" / "transcripts"
LINE_RE = re.compile(r"^\[(\d+):(\d+(?:\.\d+)?)\s*[–-]\s*(\d+):(\d+(?:\.\d+)?)\]\s*(.*)$")
TAG_RE = re.compile(r"\[[^\]]+\]")
WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’.,%-]*")
SENTENCE_END_RE = re.compile(r"[.!?](?=\s|$|[\"”’)])")
PAUSE_AS_SENTENCE_S = 0.6
HOOK_WINDOW_S = 3.0


def parse_transcript(text: str) -> list[dict[str, Any]]:
    lines = []
    for raw in text.splitlines():
        m = LINE_RE.match(raw.strip())
        if not m:
            continue
        start = int(m.group(1)) * 60 + float(m.group(2))
        end = int(m.group(3)) * 60 + float(m.group(4))
        body = m.group(5).strip()
        tags = [t.strip("[]") for t in TAG_RE.findall(body)]
        speech = TAG_RE.sub("", body).replace(">>", " ").strip()
        speech = " ".join(speech.split())
        if speech and lines and any(prev["speech"] == speech for prev in lines[-3:]):
            # Rolling automatic captions repeat a line across cues; keep the first, extend its end.
            for prev in reversed(lines[-3:]):
                if prev["speech"] == speech:
                    prev["end"] = max(prev["end"], end)
                    break
            continue
        lines.append({"start": start, "end": max(end, start), "speech": speech, "tags": tags})
    return lines


def _words(text: str) -> list[str]:
    return WORD_RE.findall(text)


def measure(lines: list[dict[str, Any]]) -> dict[str, Any]:
    speech_lines = [ln for ln in lines if ln["speech"]]
    if not speech_lines:
        return {
            "speech_lines": 0,
            "words": 0,
            "note": "No speech in the transcript (music-only, tags only, or no captions).",
            "non_speech_tags": sorted({t for ln in lines for t in ln["tags"]}),
        }

    full_text = " ".join(ln["speech"] for ln in speech_lines)
    words = _words(full_text)
    first_start = speech_lines[0]["start"]
    last_end = speech_lines[-1]["end"]
    spoken_span = last_end - first_start

    gaps = [
        (speech_lines[i]["start"] - speech_lines[i - 1]["end"], speech_lines[i - 1]["end"])
        for i in range(1, len(speech_lines))
    ]
    longest_gap, longest_gap_at = max(gaps, default=(0.0, first_start))

    punct_sentences = len(SENTENCE_END_RE.findall(full_text))
    if punct_sentences >= max(1, len(words) // 40):
        sentences, sentences_basis = punct_sentences, "punctuation"
        m = SENTENCE_END_RE.search(full_text)
        first_sentence = full_text[: m.end()].strip() if m else full_text
    else:
        sentences = 1 + sum(1 for g, _ in gaps if g >= PAUSE_AS_SENTENCE_S)
        sentences_basis = "estimated_from_pauses"
        first_sentence = speech_lines[0]["speech"]
        for i, (g, _) in enumerate(gaps):
            if g >= PAUSE_AS_SENTENCE_S:
                first_sentence = " ".join(ln["speech"] for ln in speech_lines[: i + 1])
                break

    first_sentence_end = _time_of_word(speech_lines, len(_words(first_sentence)))
    hook_words = _words_before(speech_lines, first_start + HOOK_WINDOW_S)

    return {
        "speech_lines": len(speech_lines),
        "words": len(words),
        "sentences": sentences,
        "sentences_basis": sentences_basis,
        "speech_starts_at_s": round(first_start, 2),
        "speech_ends_at_s": round(last_end, 2),
        "spoken_duration_s": round(spoken_span, 2),
        "words_per_second": round(len(words) / spoken_span, 2) if spoken_span > 0 else 0,
        "words_per_minute": round(len(words) / spoken_span * 60) if spoken_span > 0 else 0,
        "first_sentence": first_sentence,
        "first_sentence_duration_s": round(first_sentence_end - first_start, 2),
        "words_in_first_3s": hook_words,
        "longest_pause_s": round(max(longest_gap, 0.0), 2),
        "longest_pause_at_s": round(longest_gap_at, 2),
        "non_speech_tags": sorted({t for ln in lines for t in ln["tags"]}),
        "basis": "measured (caption timing); words from captions may contain recognition errors",
    }


def _time_of_word(speech_lines: list[dict[str, Any]], n: int) -> float:
    """Approximate end time of the n-th word, spreading each line's words evenly over its span."""
    seen = 0
    for ln in speech_lines:
        w = len(_words(ln["speech"]))
        if seen + w >= n and w:
            frac = (n - seen) / w
            return ln["start"] + frac * (ln["end"] - ln["start"])
        seen += w
    return speech_lines[-1]["end"]


def _words_before(speech_lines: list[dict[str, Any]], t: float) -> int:
    count = 0.0
    for ln in speech_lines:
        w = len(_words(ln["speech"]))
        if ln["end"] <= t:
            count += w
        elif ln["start"] < t:
            span = ln["end"] - ln["start"]
            count += w * ((t - ln["start"]) / span if span > 0 else 1)
    return round(count)


def resolve_transcript(arg: str) -> Path:
    path = Path(arg).expanduser()
    if path.is_file():
        return path
    by_id = TRANSCRIPTS_DIR / f"{arg}.txt"
    if by_id.is_file():
        return by_id
    raise StudioError(f"No transcript '{arg}' (looked for {path} and {by_id}). Captured references without captions have no transcript.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("transcript", help="reference id (refNNNN) or path to a timed .txt transcript")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    try:
        path = resolve_transcript(args.transcript)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    metrics = measure(parse_transcript(path.read_text(encoding="utf-8")))
    metrics["transcript_file"] = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
    if args.json:
        print(json.dumps(metrics, indent=2, ensure_ascii=False))
    else:
        for key, value in metrics.items():
            print(f"{key:28} {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
