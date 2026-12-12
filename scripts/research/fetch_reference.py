#!/usr/bin/env python3
"""Capture a reference video's public metadata and captions with the installed yt-dlp.

    uv run scripts/research/fetch_reference.py <url> [--id ref0007] [--lang en] [--with-video] [--force]

Writes (studio level, not per project):
    research/references/<id>.json      public metadata + capture date (views are public counts, not retention)
    research/transcripts/<id>.vtt      captions as published (manual preferred, else automatic)
    research/transcripts/<id>.txt      plain timed transcript: "[mm:ss.s–mm:ss.s] text"
    research/references/<id>/video.*   only with --with-video: a low-resolution copy for frame sampling (git-ignored)

No video is downloaded unless --with-video is given. No credentials or cookies are used.
Respect the platform's terms and the creator's rights: references are studied, never reused in our videos.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core.jsonio import now_iso, write_json_atomic  # noqa: E402
from studio_core.paths import ROOT, StudioError, rel_to_root  # noqa: E402

REFERENCES_DIR = ROOT / "research" / "references"
TRANSCRIPTS_DIR = ROOT / "research" / "transcripts"
ANALYSES_DIR = ROOT / "research" / "analyses"
DEFAULT_YTDLP = "/opt/homebrew/bin/yt-dlp"
ID_RE = re.compile(r"^ref[0-9]{3,4}$")
TIMEOUT_S = 180


def find_ytdlp(explicit: str | None = None) -> str:
    for candidate in (explicit, DEFAULT_YTDLP, shutil.which("yt-dlp")):
        if candidate and Path(candidate).is_file():
            return candidate
    raise StudioError("yt-dlp not found (expected /opt/homebrew/bin/yt-dlp). It is not installed automatically: ask the user first.")


def next_reference_id(*dirs: Path) -> str:
    used = [0]
    for d in dirs or (REFERENCES_DIR, ANALYSES_DIR, TRANSCRIPTS_DIR):
        if d.is_dir():
            for p in d.iterdir():
                m = re.match(r"^ref([0-9]{3,4})", p.name)
                if m:
                    used.append(int(m.group(1)))
    return f"ref{max(used) + 1:04d}"


def run_ytdlp(ytdlp: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    cmd = [ytdlp, "--no-playlist", "--no-warnings", "--ignore-config", *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise StudioError(f"yt-dlp timed out after {TIMEOUT_S}s") from None
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-3:]
        hint = ""
        if "confirm you" in proc.stderr and "bot" in proc.stderr:
            hint = (" — the platform is rate-limiting anonymous requests. Wait and retry later, or ask the user;"
                    " this tool never passes browser cookies or account credentials.")
        raise StudioError("yt-dlp failed: " + " | ".join(tail)[:400] + hint)
    return proc


def pick_caption_language(info: dict[str, Any], lang: str) -> tuple[str, str] | None:
    """(kind, language key) for the best caption track: manual in `lang`, else automatic in `lang`."""
    def match(tracks: dict[str, Any]) -> str | None:
        keys = list(tracks or {})
        for key in keys:
            if key == lang:
                return key
        for key in keys:
            if key.split("-")[0] == lang and "orig" in key:
                return key
        for key in keys:
            if key.split("-")[0] == lang:
                return key
        return None

    manual = match(info.get("subtitles") or {})
    if manual:
        return "manual", manual
    auto = match(info.get("automatic_captions") or {})
    if auto:
        return "auto", auto
    return None


def summarise_metadata(info: dict[str, Any], url: str, ref_id: str, captured: str) -> dict[str, Any]:
    upload = info.get("upload_date")
    published = f"{upload[:4]}-{upload[4:6]}-{upload[6:]}" if isinstance(upload, str) and len(upload) == 8 else None
    meta = {
        "id": ref_id,
        "url": url,
        "webpage_url": info.get("webpage_url") or url,
        "platform_id": info.get("id"),
        "extractor": info.get("extractor_key") or info.get("extractor"),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "channel_url": info.get("channel_url") or info.get("uploader_url"),
        "published_at": published,
        "duration_s": info.get("duration"),
        "public_views": info.get("view_count"),
        "public_likes": info.get("like_count"),
        "public_comments": info.get("comment_count"),
        "captured_at": captured,
        "captured_at_utc": now_iso(),
        "description": (info.get("description") or "")[:2000],
        "tags": info.get("tags") or [],
        "aspect": "vertical" if (info.get("height") or 0) > (info.get("width") or 0) else "horizontal",
        "note": "Public counts at capture time only. They say nothing about retention, swipe rate or watch time.",
    }
    return {k: v for k, v in meta.items() if v not in (None, "", [])}


_TS = r"(\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}"
_CUE_RE = re.compile(rf"^({_TS})\s*-->\s*({_TS})")


def _seconds(stamp: str) -> float:
    parts = stamp.replace(",", ".").split(":")
    secs = float(parts[-1])
    mins = int(parts[-2])
    hours = int(parts[-3]) if len(parts) == 3 else 0
    return hours * 3600 + mins * 60 + secs


def _fmt(t: float) -> str:
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


def vtt_to_timed_text(vtt: str) -> list[tuple[float, float, str]]:
    """Parse WebVTT into (start, end, text) lines. Rolling auto-caption repeats are collapsed."""
    lines: list[tuple[float, float, str]] = []
    start = end = 0.0
    in_cue = False
    last_text = ""
    for raw in vtt.splitlines():
        line = raw.strip()
        m = _CUE_RE.match(line)
        if m:
            start, end = _seconds(m.group(1)), _seconds(m.group(3))
            in_cue = True
            continue
        if raw.rstrip("\r") == "":
            in_cue = False
            continue
        if not in_cue or not line:
            continue
        text = re.sub(r"<[^>]+>", "", line)
        text = re.sub(r"\s+", " ", text).replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<").strip()
        if not text or text == last_text:
            continue
        if lines and text.startswith(last_text) and last_text:
            text = text[len(last_text):].strip()
            if not text:
                continue
        lines.append((start, end, text))
        last_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", line)).strip()
    return lines


def write_transcript(vtt_path: Path, txt_path: Path) -> int:
    rows = vtt_to_timed_text(vtt_path.read_text(encoding="utf-8", errors="replace"))
    txt_path.write_text("".join(f"[{_fmt(s)}–{_fmt(e)}] {t}\n" for s, e, t in rows), encoding="utf-8")
    return len(rows)


def fetch(url: str, ref_id: str, lang: str = "en", with_video: bool = False, force: bool = False, ytdlp: str | None = None) -> dict[str, Any]:
    if not ID_RE.match(ref_id):
        raise StudioError(f"reference id must match ref0001…: got {ref_id}")
    meta_path = REFERENCES_DIR / f"{ref_id}.json"
    if meta_path.exists() and not force:
        raise StudioError(f"{rel_to_root(meta_path)} exists (use --force to refetch)")
    tool = find_ytdlp(ytdlp)
    info = json.loads(run_ytdlp(tool, ["--skip-download", "--dump-single-json", url]).stdout)
    captured = date.today().isoformat()
    meta = summarise_metadata(info, url, ref_id, captured)
    meta["yt_dlp_version"] = run_ytdlp(tool, ["--version"]).stdout.strip()

    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    choice = pick_caption_language(info, lang)
    if choice:
        kind, key = choice
        flag = "--write-subs" if kind == "manual" else "--write-auto-subs"
        out_tmpl = str(TRANSCRIPTS_DIR / f"{ref_id}.%(ext)s")
        run_ytdlp(tool, ["--skip-download", flag, "--sub-langs", key, "--sub-format", "vtt", "-o", out_tmpl, url])
        written = sorted(TRANSCRIPTS_DIR.glob(f"{ref_id}.*.vtt"))
        if not written:
            raise StudioError(f"yt-dlp reported success but no {ref_id}.*.vtt was written")
        vtt_path = TRANSCRIPTS_DIR / f"{ref_id}.vtt"
        written[0].replace(vtt_path)
        for extra in written[1:]:
            extra.unlink(missing_ok=True)
        txt_path = TRANSCRIPTS_DIR / f"{ref_id}.txt"
        meta["transcript_source"] = "platform_captions" if kind == "manual" else "auto_captions"
        meta["caption_language"] = key
        meta["transcript_vtt"] = rel_to_root(vtt_path)
        meta["transcript_file"] = rel_to_root(txt_path)
        meta["transcript_lines"] = write_transcript(vtt_path, txt_path)
    else:
        meta["transcript_source"] = "none"

    if with_video:
        video_dir = REFERENCES_DIR / ref_id
        video_dir.mkdir(parents=True, exist_ok=True)
        run_ytdlp(tool, ["-f", "bv*[height<=480][ext=mp4]/b[height<=480][ext=mp4]/worst[ext=mp4]/worst", "-o", str(video_dir / "video.%(ext)s"), url])
        videos = sorted(video_dir.glob("video.*"))
        if videos:
            meta["video_file"] = rel_to_root(videos[0])

    write_json_atomic(meta_path, meta)
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fetch_reference.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url")
    parser.add_argument("--id", dest="ref_id", help="reference id (default: next free refNNNN)")
    parser.add_argument("--lang", default="en", help="caption language (default en)")
    parser.add_argument("--with-video", action="store_true", help="also download a ≤480p copy for frame sampling (git-ignored)")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--yt-dlp", dest="ytdlp")
    args = parser.parse_args(argv)
    try:
        meta = fetch(args.url, args.ref_id or next_reference_id(), args.lang, args.with_video, args.force, args.ytdlp)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{meta['id']}: {meta.get('title')!r} by {meta.get('channel')}, {meta.get('duration_s')} s, "
          f"{meta.get('public_views')} public views on {meta['captured_at']}; transcript: {meta['transcript_source']}")
    print(f"wrote {rel_to_root(REFERENCES_DIR / (meta['id'] + '.json'))}" + (f", {meta['transcript_file']}" if meta.get("transcript_file") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
