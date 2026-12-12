#!/usr/bin/env python3
"""Build the timing lock plans/timeline.json from MEASURED narration (narration.json + alignment files).

    uv run scripts/audio/timeline.py --project <slug|path> [--pre-roll 0.25] [--post-roll 0.35] [--fps 30]

Per scene, in order (elevenlabs-voice-director references/voice-direction.md §4):
    frames      = ceil((pre_roll + audio + post_roll) * fps)      never cut audio short
    duration_s  = frames / fps                                    post_roll absorbs the rounding
    frame_start = previous frame_end + 1 (first scene starts at 1)
    sentence    = pre_roll + first non-space character start … pre_roll + last character end (from the alignment)
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any

import audio_common as ac
from studio_core.jsonio import write_json_atomic
from studio_core.log import get_logger

CREATED_BY = "elevenlabs-voice-director"


def build(project_dir: Path, pre_roll: float | None = None, post_roll: float | None = None, fps: int | None = None,
          logger=None) -> tuple[dict[str, Any], list[str]]:
    defaults = ac.studio_config()["defaults"]
    pre = float(defaults["pre_roll_s"] if pre_roll is None else pre_roll)
    post = float(defaults["post_roll_s"] if post_roll is None else post_roll)
    fps = int(fps or ac.project_fps(project_dir))
    narration_path = project_dir / "narration" / "narration.json"
    narr = ac.load_doc(project_dir, "narration/narration.json")
    script = ac.load_doc(project_dir, "script/script.json")
    texts = {s["id"]: s for s in ac.segment_texts(script)}
    not_ok = [s["id"] for s in narr["segments"] if s["status"] != "ok"]
    if not_ok:
        raise ac.StudioError(f"narration segments not ok: {not_ok}; the timeline needs measured audio for every scene")
    if [s["id"] for s in narr["segments"]] != [s["id"] for s in script["segments"]]:
        raise ac.StudioError("narration segments do not match the script segments; regenerate the narration first")
    warnings: list[str] = []
    if narr.get("script_hash") != ac.sha256_file(project_dir / "script" / "script.json"):
        warnings.append("script.json changed after the narration was generated (script_hash mismatch)")
    if narr.get("provider") != "elevenlabs":
        warnings.append(f"narration provider is '{narr.get('provider')}' (draft): this timing changes when the real narration arrives")
    scenes = []
    cursor = 1
    for seg in narr["segments"]:
        sid = seg["id"]
        audio = float(seg["duration_s"])
        frames = math.ceil((pre + audio + post) * fps - 1e-9)
        duration = frames / fps
        scene: dict[str, Any] = {
            "id": sid, "frame_start": cursor, "frame_end": cursor + frames - 1, "duration_s": round(duration, 4),
            "pre_roll_s": pre, "post_roll_s": round(duration - pre - audio, 4),
            "audio": {"file": seg["file"], "offset_s": pre, "duration_s": audio},
        }
        align_rel = seg.get("alignment_file")
        info = texts[sid]
        if align_rel and (project_dir / align_rel).is_file():
            try:
                spans = ac.sentence_spans(info["text_sent"], [s["text"] for s in info["sentences"]], ac.load_json(project_dir / align_rel))
                scene["sentences"] = [
                    {"id": s["id"], "start_s": round(pre + a, 3), "end_s": round(min(pre + b, duration), 3)}
                    for s, (a, b) in zip(info["sentences"], spans)
                ]
            except ac.StudioError as exc:
                warnings.append(f"{sid}: sentence timing omitted ({exc})")
        else:
            warnings.append(f"{sid}: no alignment file, sentence timing omitted")
        scenes.append(scene)
        cursor += frames
    total_frames = cursor - 1
    previous = ac.load_doc(project_dir, "plans/timeline.json", required=False)
    basis = "measured" if narr.get("provider") == "elevenlabs" else f"draft ({narr.get('provider')})"
    doc = {
        "meta": ac.new_meta("timeline", ac.project_slug(project_dir), CREATED_BY, previous,
                            f"Built by scripts/audio/timeline.py from {basis} narration; pre-roll {pre}s, post-roll {post}s."),
        "fps": fps,
        "total_frames": total_frames,
        "total_duration_s": round(total_frames / fps, 4),
        "narration_hash": ac.sha256_file(narration_path),
        "scenes": scenes,
    }
    if previous and [(s["id"], s["duration_s"], s.get("sentences")) for s in previous.get("scenes", [])] != \
            [(s["id"], s["duration_s"], s.get("sentences")) for s in scenes]:
        # Plans were timed against the old clock: keep it so scripts/plans/retime.py can re-anchor them.
        write_json_atomic(project_dir / "plans" / "timeline.previous.json", previous)
        warnings.append("timing changed: previous timeline kept at plans/timeline.previous.json; "
                        "re-time the plans with scripts/plans/retime.py --project <slug>")
    ac.write_doc(project_dir / "plans" / "timeline.json", doc, "timeline")
    if logger:
        for w in warnings:
            logger.warning(w)
    return doc, warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--pre-roll", type=float)
    ap.add_argument("--post-roll", type=float)
    ap.add_argument("--fps", type=int)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    try:
        project_dir = ac.resolve_project(args.project)
        doc, _ = build(project_dir, args.pre_roll, args.post_roll, args.fps, get_logger(project_dir, args.verbose))
        for s in doc["scenes"]:
            print(f"{s['id']}: frames {s['frame_start']}–{s['frame_end']} ({s['duration_s']:.3f}s, audio {s['audio']['duration_s']:.3f}s)")
        print(f"timeline: {doc['total_frames']} frames = {doc['total_duration_s']:.3f}s at {doc['fps']} fps")
        return 0
    except ac.StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
