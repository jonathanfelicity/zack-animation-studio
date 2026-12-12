#!/usr/bin/env python3
"""Build edit/captions.json and the SRT sidecar for a project.

Word timing comes from ElevenLabs character alignment (narration/alignment/sNN.json)
mapped back to the script's own wording, or, with --estimate (or when alignment is
missing or unusable), from each sentence's window in plans/timeline.json.

    uv run scripts/captions/build_captions.py <slug-or-path> [--estimate] [--max-words 4] [--max-chars 22]

Exit code 0 when captions.json validates and has no caption cross-check errors.
"""
from __future__ import annotations

import argparse
import difflib
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.crosscheck import ERROR  # noqa: E402
from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
from studio_core.paths import StudioError, resolve_project  # noqa: E402

CAPTIONS_REL = "edit/captions.json"
SRT_REL = "edit/captions/captions.srt"
OVERLAY_REL = "edit/captions/overlay"

LEAD_S = 0.05            # caption appears this long before its first word
HOLD_S = 0.15            # and stays this long after its last word
MIN_DUR_S = 0.50         # shortest on-screen time when the next caption allows it
PAUSE_BREAK_S = 0.35     # a pause this long between words forces a new caption
MIN_MATCH_RATIO = 0.6    # below this, alignment is not trusted for a scene

DEFAULT_STYLE: dict[str, Any] = {
    "font_asset_id": "font-caption-primary",
    "font_size_px": 72,
    "position_y_pct": 66,
    "max_words": 4,
    "max_chars_per_line": 22,
    "max_lines": 2,
    "text_color": "#F2EDE4",
    "highlight_color": "#FF6A2B",
    "box_color": "#1E2126",
    "box_opacity": 0.7,
    "word_highlight": True,
    "animation": "pop_in_subtle",
}

NUMBER_WORDS = {
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
    "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty",
    "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "billion", "trillion",
    "half", "quarter", "dozen", "dozens", "hundreds", "thousands", "millions", "billions",
}
NUMBER_PREFIXES = {"minus", "negative", "about", "around", "nearly", "almost", "over", "under", "roughly"}
UNITS = {
    "%", "percent", "per", "degree", "degrees", "°", "°c", "°f", "celsius", "fahrenheit", "kelvin", "k",
    "mm", "cm", "m", "km", "metre", "metres", "meter", "meters", "kilometre", "kilometres", "kilometer", "kilometers",
    "mile", "miles", "foot", "feet", "ft", "inch", "inches", "light-year", "light-years", "au",
    "g", "kg", "gram", "grams", "kilogram", "kilograms", "ton", "tons", "tonne", "tonnes", "pound", "pounds", "lb", "lbs",
    "s", "ms", "second", "seconds", "minute", "minutes", "hour", "hours", "day", "days", "week", "weeks",
    "month", "months", "year", "years", "decade", "decades", "century", "centuries",
    "mph", "km/h", "kph", "knots", "g's", "gs", "times", "x", "atmospheres", "atm", "bar", "psi", "pascals", "pa",
    "newtons", "n", "joules", "j", "watts", "w", "volts", "v", "amps", "calories", "kcal", "litres", "liters", "l", "ml",
    "decibels", "db", "hz", "kilohertz", "megatons", "kilotons",
}
WEAK_ENDINGS = {
    "a", "an", "the", "and", "or", "but", "nor", "so", "of", "at", "in", "on", "to", "into", "onto", "with", "for",
    "from", "by", "as", "than", "that", "which", "who", "if", "when", "while", "its", "it's", "your", "his", "her",
    "their", "our", "my", "this", "these", "those", "is", "are", "was", "were", "be", "very", "just", "no", "not",
}
_STRIP = re.compile(r"^[^\w°%]+|[^\w°%]+$")


def norm(token: str) -> str:
    return _STRIP.sub("", token.lower())


def is_numberish(token: str) -> bool:
    n = norm(token)
    return bool(re.search(r"\d", n)) or n in NUMBER_WORDS


def frame_floor(t: float, fps: int) -> int:
    return math.floor(t * fps + 1e-6)


def frame_ceil(t: float, fps: int) -> int:
    return math.ceil(t * fps - 1e-6)


@dataclass
class Word:
    text: str
    sentence_id: str
    scene_id: str
    start: float
    end: float


@dataclass
class Chunk:
    words: list[Word] = field(default_factory=list)
    start_f: int = 0
    end_f: int = 0

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


# ----- alignment -------------------------------------------------------------

def alignment_words(doc: dict[str, Any], text_sent: str | None = None) -> list[tuple[str, float, float]]:
    """Words with (start, end) seconds from an ElevenLabs with-timestamps response saved as JSON.

    Uses `alignment` when its characters reproduce text_sent (or when text_sent is not given),
    otherwise `normalized_alignment`. Untested against live API output (no key configured yet);
    the shape follows elevenlabs-voice-director/references/elevenlabs-api.md.
    """
    candidates = [doc.get("alignment"), doc.get("normalized_alignment")]
    chosen = None
    for cand in candidates:
        if not cand or not cand.get("characters"):
            continue
        if text_sent is None or "".join(cand["characters"]).strip() == text_sent.strip():
            chosen = cand
            break
    if chosen is None:
        chosen = next((c for c in candidates if c and c.get("characters")), None)
    if chosen is None:
        raise StudioError("alignment JSON has neither 'alignment' nor 'normalized_alignment' characters")
    chars = chosen["characters"]
    starts = chosen["character_start_times_seconds"]
    ends = chosen["character_end_times_seconds"]
    if not (len(chars) == len(starts) == len(ends)):
        raise StudioError("alignment arrays differ in length")
    words: list[tuple[str, float, float]] = []
    buf: list[str] = []
    w_start = w_end = 0.0
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if buf:
                words.append(("".join(buf), w_start, w_end))
                buf = []
            continue
        if not buf:
            w_start = float(s)
        buf.append(ch)
        w_end = float(e)
    if buf:
        words.append(("".join(buf), w_start, w_end))
    return words


def map_script_words(script_words: list[tuple[str, str]], aligned: list[tuple[str, float, float]]) -> tuple[list[tuple[float, float]], float]:
    """Give each script word a time span from the aligned (spoken) words.

    Handles pronunciation substitutions and normalised numbers: unequal spans share the
    time of the spoken span. Returns per-script-word (start, end) and the match ratio.
    """
    a = [norm(w) for w, _ in script_words]
    b = [norm(w) for w, _, _ in aligned]
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    times: list[tuple[float, float] | None] = [None] * len(a)
    matched = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = (aligned[j1 + k][1], aligned[j1 + k][2])
            matched += i2 - i1
        elif tag == "replace":
            span_start, span_end = aligned[j1][1], aligned[j2 - 1][2]
            step = (span_end - span_start) / (i2 - i1)
            for k in range(i2 - i1):
                times[i1 + k] = (span_start + k * step, span_start + (k + 1) * step)
    # script words with no spoken counterpart ("delete") sit between their neighbours
    for i, t in enumerate(times):
        if t is None:
            prev_end = next((times[j][1] for j in range(i - 1, -1, -1) if times[j]), aligned[0][1] if aligned else 0.0)
            next_start = next((times[j][0] for j in range(i + 1, len(times)) if times[j]), prev_end)
            times[i] = (prev_end, max(prev_end, next_start))
    ratio = matched / max(1, len(a))
    return [t for t in times if t is not None], ratio


# ----- word timing per scene ------------------------------------------------

def estimate_scene(scene: dict, sentences: list[dict], offset: float) -> list[Word]:
    """Spread each sentence's words across its timeline window, weighted by word length."""
    windows = {s["id"]: (s["start_s"], s["end_s"]) for s in scene.get("sentences", [])}
    audio = scene["audio"]
    whole = (audio.get("offset_s", 0.0), audio.get("offset_s", 0.0) + audio.get("duration_s", scene["duration_s"]))
    words: list[Word] = []
    if not windows:  # no sentence timing: share the whole audio window by word count
        total = sum(len(s["text"].split()) for s in sentences) or 1
        cursor = whole[0]
        per = (whole[1] - whole[0]) / total
        for sent in sentences:
            n = len(sent["text"].split())
            windows[sent["id"]] = (cursor, cursor + n * per)
            cursor += n * per
    for sent in sentences:
        start, end = windows.get(sent["id"], whole)
        tokens = sent["text"].split()
        weights = [max(2, len(norm(t))) + 1 for t in tokens]
        span = (end - start) / sum(weights)
        t = start
        for tok, w in zip(tokens, weights):
            words.append(Word(tok, sent["id"], scene["id"], offset + t, offset + t + w * span))
            t += w * span
    return words


def aligned_scene(scene: dict, sentences: list[dict], offset: float, align_doc: dict, text_sent: str | None) -> tuple[list[Word], float]:
    script_words = [(tok, s["id"]) for s in sentences for tok in s["text"].split()]
    aligned = alignment_words(align_doc, text_sent)
    if not aligned:
        return [], 0.0
    spans, ratio = map_script_words(script_words, aligned)
    audio_offset = offset + scene["audio"].get("offset_s", 0.0)
    words = [Word(tok, sid, scene["id"], audio_offset + s, audio_offset + max(s, e)) for (tok, sid), (s, e) in zip(script_words, spans)]
    return words, ratio


# ----- chunking ---------------------------------------------------------------

def _closes_phrase(w: Word) -> bool:
    """True when punctuation after the word ends the phrase (nothing may be glued after it)."""
    return w.text[-1:] in ".?!,;:—"


def atoms_of(words: list[Word]) -> list[list[Word]]:
    """Group words that must never be split: '180 degrees', 'minus 180 degrees Celsius',
    'two hundred kilometres', '9.8 metres per second'."""
    atoms: list[list[Word]] = []
    i = 0
    while i < len(words):
        atom = [words[i]]
        j = i + 1

        def take() -> None:
            nonlocal j
            atom.append(words[j])
            j += 1

        def next_is(pred) -> bool:
            return (j < len(words) and not _closes_phrase(atom[-1]) and pred(words[j].text)
                    and words[j].start - atom[-1].end <= PAUSE_BREAK_S)

        if norm(atom[0].text) in NUMBER_PREFIXES and next_is(is_numberish):
            take()
        if is_numberish(atom[-1].text):
            while next_is(is_numberish):
                take()
            if next_is(lambda t: norm(t) in UNITS):
                take()
                if next_is(lambda t: norm(t) in {"celsius", "fahrenheit", "kelvin"}):
                    take()
                if norm(atom[-1].text) == "per" and next_is(lambda t: True):
                    take()
                elif next_is(lambda t: norm(t) == "per"):
                    take()
                    if next_is(lambda t: True):
                        take()
        atoms.append(atom)
        i = j
    return atoms


def _n_words(group: list[list[Word]]) -> int:
    return sum(len(a) for a in group)


def _chars(group: list[list[Word]]) -> int:
    return len(" ".join(w.text for a in group for w in a))


def _is_weak(atom: list[Word]) -> bool:
    return len(atom) == 1 and norm(atom[0].text) in WEAK_ENDINGS and atom[0].text[-1:].isalnum()


def _breaks_after(word: Word, n_words: int) -> bool:
    return word.text[-1:] in ".?!" or (word.text[-1:] in ",;:—" and n_words >= 2)


def chunk_sentence(words: list[Word], max_words: int, max_chars: int, max_lines: int = 2) -> list[Chunk]:
    """Greedy chunking of one sentence into captions, never splitting a number group.

    A single function word that would otherwise flash alone ('At | minus 180 degrees Celsius')
    is merged into the next caption if it fits on max_lines lines; that caption may then exceed
    max_words, which the captions cross-check reports as a warning for the caption designer.
    """
    queue = atoms_of(words)
    groups: list[list[list[Word]]] = []
    while queue:
        cur: list[list[Word]] = []
        while queue:
            atom = queue[0]
            if cur:
                fits = _n_words(cur) + len(atom) <= max_words and _chars(cur + [atom]) <= max_chars
                paused = atom[0].start - cur[-1][-1].end > PAUSE_BREAK_S
                if not fits or paused:
                    break
            cur.append(queue.pop(0))
            if _breaks_after(cur[-1][-1], _n_words(cur)):
                break
        if queue:  # never end a caption on an article, preposition or conjunction when it can move on
            while len(cur) > 1 and _is_weak(cur[-1]):
                queue.insert(0, cur.pop())
        groups.append(cur)
    i = 0
    while i < len(groups) - 1:
        nxt = groups[i + 1]
        if len(groups[i]) == 1 and _is_weak(groups[i][0]) and nxt[0][0].start - groups[i][0][-1].end <= PAUSE_BREAK_S:
            merged = groups[i] + nxt
            if _chars(merged) <= max_chars * max_lines:
                groups[i:i + 2] = [merged]
                continue
        i += 1
    if len(groups) >= 2 and _n_words(groups[-1]) == 1:  # avoid a lone last word
        prev, last = groups[-2], groups[-1]
        if len(prev) > 1 and _n_words(prev) > 2 and prev[-1][-1].text[-1:].isalnum():
            moved = [prev.pop()]
            while len(prev) > 1 and _is_weak(prev[-1]):
                moved.insert(0, prev.pop())
            candidate = moved + last
            if _n_words(candidate) <= max_words and _chars(candidate) <= max_chars:
                groups[-1] = candidate
            else:
                prev.extend(moved)
    return [Chunk([w for atom in g for w in atom]) for g in groups]


def time_chunks(chunks: list[Chunk], fps: int, total_frames: int) -> None:
    for c in chunks:
        start = c.words[0].start - LEAD_S
        end = max(c.words[-1].end + HOLD_S, start + MIN_DUR_S)
        c.start_f = max(0, frame_floor(start, fps))
        c.end_f = min(total_frames, frame_ceil(end, fps))
    for a, b in zip(chunks, chunks[1:]):
        if a.end_f > b.start_f:
            a.end_f = max(b.start_f, frame_ceil(a.words[-1].end, fps)) if b.start_f > a.start_f else a.start_f + 1
            b.start_f = max(b.start_f, a.end_f)
        elif 0 < b.start_f - a.end_f < 2:
            a.end_f = b.start_f
    for c in chunks:
        if c.end_f <= c.start_f:
            c.end_f = c.start_f + 1
    if chunks and chunks[-1].end_f > total_frames:
        chunks[-1].end_f = total_frames
    # display word times live inside their chunk
    for c in chunks:
        lo, hi = c.start_f / fps, c.end_f / fps
        prev = lo
        for w in c.words:
            w.start = min(max(w.start, prev), hi)
            w.end = min(max(w.end, w.start), hi)
            prev = w.start


# ----- output -----------------------------------------------------------------

def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(chunks: list[dict]) -> str:
    blocks = [f"{i}\n{srt_time(c['start_s'])} --> {srt_time(c['end_s'])}\n{c['text']}\n" for i, c in enumerate(chunks, 1)]
    return "\n".join(blocks)


def build(project_dir: Path, estimate: bool = False, max_words: int | None = None, max_chars: int | None = None) -> tuple[dict, list[str]]:
    """Return (captions document, notes). Raises StudioError on missing inputs."""
    project = load_json(project_dir / "project.json")
    timeline_path = project_dir / "plans/timeline.json"
    script_path = project_dir / "script/script.json"
    for path in (timeline_path, script_path):
        if not path.is_file():
            raise StudioError(f"missing {path.relative_to(project_dir)}")
    timeline = load_json(timeline_path)
    script = load_json(script_path)
    fps = timeline["fps"]
    segments = {seg["id"]: seg["sentences"] for seg in script["segments"]}

    style = dict(DEFAULT_STYLE)
    style_path = project_dir / "design/style.json"
    if style_path.is_file():
        for key, value in load_json(style_path).get("captions", {}).items():
            if key in style:
                style[key] = value
    if max_words:
        style["max_words"] = max_words
    if max_chars:
        style["max_chars_per_line"] = max_chars

    narration_path = project_dir / "narration/narration.json"
    narr_doc = load_json(narration_path) if narration_path.is_file() else {}
    narr_segments = {s["id"]: s for s in narr_doc.get("segments", [])}
    draft_provider = narr_doc.get("provider") not in (None, "elevenlabs") or bool(narr_doc.get("draft"))

    notes: list[str] = []
    aligned_scenes: list[str] = []
    estimated_scenes: list[str] = []
    all_chunks: list[tuple[str, Chunk]] = []
    for scene in timeline["scenes"]:
        sid = scene["id"]
        sentences = segments.get(sid)
        if not sentences:
            raise StudioError(f"timeline scene {sid} has no script segment")
        offset = (scene["frame_start"] - 1) / fps
        words: list[Word] = []
        if not estimate:
            seg = narr_segments.get(sid, {})
            align_rel = seg.get("alignment_file", f"narration/alignment/{sid}.json")
            align_path = project_dir / align_rel
            if align_path.is_file():
                try:
                    words, ratio = aligned_scene(scene, sentences, offset, load_json(align_path), seg.get("text_sent"))
                except StudioError as exc:
                    notes.append(f"{sid}: alignment unusable ({exc}); estimated")
                    words, ratio = [], 0.0
                if words and ratio < MIN_MATCH_RATIO:
                    notes.append(f"{sid}: only {ratio:.0%} of script words matched the alignment; estimated")
                    words = []
            else:
                notes.append(f"{sid}: no alignment file {align_rel}; estimated")
        if words:
            aligned_scenes.append(sid)
        else:
            words = estimate_scene(scene, sentences, offset)
            estimated_scenes.append(sid)
        for sent in sentences:
            sent_words = [w for w in words if w.sentence_id == sent["id"]]
            if sent_words:
                all_chunks.extend((sid, c) for c in chunk_sentence(sent_words, style["max_words"], style["max_chars_per_line"], style.get("max_lines", 2)))

    chunks_only = [c for _, c in all_chunks]
    time_chunks(chunks_only, fps, timeline["total_frames"])

    old_overrides: dict[tuple[str, str], float] = {}
    old_meta: dict[str, Any] = {}
    existing = project_dir / CAPTIONS_REL
    if existing.is_file():
        try:
            old = load_json(existing)
            old_meta = old.get("meta", {})
            old_overrides = {(c.get("sentence_id", ""), c["text"]): c["position_override_y_pct"] for c in old.get("chunks", []) if "position_override_y_pct" in c}
        except StudioError:
            pass

    out_chunks = []
    for n, (sid, c) in enumerate(all_chunks, 1):
        item: dict[str, Any] = {
            "id": f"c{n:03d}",
            "scene_id": sid,
            "sentence_id": c.words[0].sentence_id,
            "start_s": round(c.start_f / fps, 4),
            "end_s": round(c.end_f / fps, 4),
            "text": c.text,
            "words": [{"w": w.text, "start_s": round(w.start, 4), "end_s": round(w.end, 4)} for w in c.words],
        }
        override = old_overrides.get((item["sentence_id"], item["text"]))
        if override is not None:
            item["position_override_y_pct"] = override
        out_chunks.append(item)

    source = "elevenlabs_alignment" if not estimated_scenes else "script_estimate"
    if source == "elevenlabs_alignment" and draft_provider:
        source = "draft_alignment"
        notes.append(f"timed from draft narration ({narr_doc.get('provider')}); rebuild after the ElevenLabs narration")
    if aligned_scenes and estimated_scenes:
        notes.append(f"aligned scenes: {', '.join(aligned_scenes)}; estimated scenes: {', '.join(estimated_scenes)}")
    now = now_iso()
    meta = {
        "schema": "captions",
        "version": 1,
        "project": project["slug"],
        "created_by": "caption-designer (scripts/captions/build_captions.py)",
        "created_at": old_meta.get("created_at", now),
        "updated_at": now,
        "revision": old_meta.get("revision", 0) + 1,
    }
    if notes:
        meta["notes"] = "; ".join(notes)
    doc = {
        "meta": meta,
        "source": source,
        "timeline_hash": sha256_file(timeline_path),
        "style": style,
        "chunks": out_chunks,
        "srt_file": SRT_REL,
        "overlay": OVERLAY_REL,
    }
    return doc, notes


def caption_errors(project_dir: Path) -> list[str]:
    """Schema + caption cross-check errors for the written captions.json."""
    from studio_core.project import Project

    schema_errors, issues = Project(project_dir).validate()
    errors = [f"schema: {e}" for e in schema_errors.get("captions", [])]
    errors += [str(i) for i in issues if i.level == ERROR and "captions" in i.docs]
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", nargs="?", help="slug under projects/ or a path to a project folder")
    parser.add_argument("--project", dest="project_opt", metavar="PROJECT", help="same as the positional argument (media-contracts form)")
    parser.add_argument("--estimate", action="store_true", help="ignore alignment files; spread words over each sentence's timeline window")
    parser.add_argument("--max-words", type=int, help="override style max_words (Shorts: ≤ 4)")
    parser.add_argument("--max-chars", type=int, help="override style max_chars_per_line")
    parser.add_argument("--dry-run", action="store_true", help="print the chunks; write nothing")
    args = parser.parse_args(argv)
    if args.project and args.project_opt and args.project != args.project_opt:
        parser.error("give the project once")
    args.project = args.project or args.project_opt
    if not args.project:
        parser.error("a project is required (slug or path)")
    try:
        project_dir = resolve_project(args.project)
        doc, notes = build(project_dir, args.estimate, args.max_words, args.max_chars)
        errors = schemas.validate(doc, "captions")
        if errors:
            raise StudioError("generated captions.json is invalid:\n  " + "\n  ".join(errors))
        if args.dry_run:
            for c in doc["chunks"]:
                print(f"{c['id']}  {c['start_s']:7.3f}–{c['end_s']:7.3f}  {c['text']}")
            return 0
        write_json_atomic(project_dir / CAPTIONS_REL, doc)
        srt = project_dir / SRT_REL
        srt.parent.mkdir(parents=True, exist_ok=True)
        srt.write_text(to_srt(doc["chunks"]), encoding="utf-8", newline="\n")
        problems = caption_errors(project_dir)
        for note in notes:
            print(f"note: {note}")
        print(f"{CAPTIONS_REL}: {len(doc['chunks'])} captions, source {doc['source']}; {SRT_REL} written")
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        return 0
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
