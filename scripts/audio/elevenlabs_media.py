"""ElevenLabs sound effects and music for a project: shared engine of elevenlabs_sfx.py and elevenlabs_music.py.

    uv run scripts/audio/elevenlabs_sfx.py   --project <slug> [--only sfx01,amb01] [--force] [--check-account] [--confirm-cost]
    uv run scripts/audio/elevenlabs_music.py --project <slug> [--only mus01] [--force] [--check-account] [--confirm-cost]

Every cue in sound/sound.json (or track in sound/music.json) with an "elevenlabs" block is generated into its "file"
(project-relative, sound/elevenlabs/<name>.wav, decoded to 48 kHz stereo PCM). The default is a DRY RUN: it prints
each request and the credit estimate (sound effects: 40 credits per second, duration always set; music: quoted at 2,300
credits per minute, varies by plan). --check-account adds free reads (plan, remaining credits). --confirm-cost makes
the billed calls, and only after the user approved the estimate. It also needs the storyboard gate approved (or a
logged --allow-without-gate reason for a tooling test), and for a monetized project a plan cleared for commercial use.

Only items whose request changed (prompt, length, loop, model, format: params_sha256) or whose file is missing are
generated; --force/--only regenerate on purpose. Each billed call is logged to logs/costs.jsonl and the document is
rewritten after every item, so an interrupted run resumes where it stopped.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import audio_common as ac
import synth
from elevenlabs_api import (MUSIC_CREDITS_PER_MIN, MUSIC_MAX_S, MUSIC_MIN_S, SFX_CREDITS_PER_S, SFX_MAX_S, SFX_MIN_S,
                            ElevenLabsClient, ElevenLabsError, commercial_terms)
from elevenlabs_tts import optional_read
from studio_core.log import event, get_logger, redact
from studio_core.secrets import get_secret

KINDS = {
    "sfx": {"doc": "sound/sound.json", "schema": "sound", "list": "cues", "created_by": "sound-designer",
            "operation": "sound_generation", "tool": "elevenlabs_sfx.py"},
    "music": {"doc": "sound/music.json", "schema": "music", "list": "tracks", "created_by": "music-director",
              "operation": "music_compose", "tool": "elevenlabs_music.py"},
}
OUT_DIR = "sound/elevenlabs/"


def media_config(kind: str) -> dict[str, Any]:
    return dict((ac.audio_config().get("elevenlabs") or {}).get(kind) or {})


def denylist() -> list[str]:
    return [w.lower() for w in (ac.audio_config().get("elevenlabs") or {}).get("prompt_denylist", [])]


def check_prompt(item_id: str, prompt: str) -> None:
    low = prompt.lower()
    hits = [w for w in denylist() if w in low]
    if hits:
        raise ac.StudioError(f"{item_id}: the prompt contains {hits}. Describe the sound in neutral terms: no artist, song, "
                             "album, channel or 'in the style of' references (originality rule, ElevenLabs Music Terms §2.1)")


def extension(output_format: str) -> str:
    if output_format.startswith("mp3_"):
        return ".mp3"
    if output_format.startswith("wav_"):
        return ".wav"
    raise ac.StudioError(f"output_format {output_format!r}: use an mp3_* or wav_* format (decoded to 48 kHz WAV afterwards)")


def request_for(kind: str, item: dict[str, Any], timeline: dict[str, Any] | None) -> tuple[dict[str, Any], str, float]:
    """(JSON body, output_format, requested seconds) for one cue/track."""
    block, cfg = item["elevenlabs"], media_config(kind)
    check_prompt(item["id"], block["prompt"])
    model = block.get("model_id") or cfg.get("model_id")
    fmt = block.get("output_format") or cfg.get("output_format", "mp3_44100_128")
    extension(fmt)
    if kind == "sfx":
        dur = block.get("duration_s")
        if dur is None:
            raise ac.StudioError(f"{item['id']}: set elevenlabs.duration_s ({SFX_MIN_S}–{SFX_MAX_S} s) so the cost is fixed "
                                 "(an automatic length costs 200 credits)")
        dur = float(dur)
        if not SFX_MIN_S <= dur <= SFX_MAX_S:
            raise ac.StudioError(f"{item['id']}: sound effects are {SFX_MIN_S}–{SFX_MAX_S} s; loop a shorter clip for longer ambience")
        body = {"text": block["prompt"], "duration_seconds": round(dur, 2), "loop": bool(block.get("loop", False)),
                "prompt_influence": float(block.get("prompt_influence", cfg.get("prompt_influence", 0.3)))}
    else:
        dur = block.get("duration_s")
        if dur is None:
            if not timeline:
                raise ac.StudioError(f"{item['id']}: no elevenlabs.duration_s and no plans/timeline.json to size it")
            dur = math.ceil(synth.track_window(item, timeline)[1] + float(cfg.get("tail_s", 1.0)))
        dur = min(max(float(dur), MUSIC_MIN_S), MUSIC_MAX_S)
        body = {"prompt": block["prompt"], "music_length_ms": int(round(dur * 1000)),
                "force_instrumental": bool(block.get("force_instrumental", cfg.get("force_instrumental", True)))}
    if model:
        body["model_id"] = model
    return body, fmt, dur


def estimate_credits(kind: str, seconds: float) -> int:
    if kind == "sfx":
        return math.ceil(SFX_CREDITS_PER_S * seconds)
    return math.ceil(MUSIC_CREDITS_PER_MIN * seconds / 60)


def plan(project_dir: Path, kind: str, only: set[str] | None = None, force: bool = False) -> dict[str, Any]:
    spec = KINDS[kind]
    doc = ac.load_doc(project_dir, spec["doc"], required=False)
    if doc is None:
        raise ac.StudioError(f"no {spec['doc']} in {project_dir}")
    timeline = ac.load_doc(project_dir, "plans/timeline.json", required=False)
    items = [i for i in doc.get(spec["list"], []) if "elevenlabs" in i]
    if only:
        unknown = sorted(only - {i["id"] for i in items})
        if unknown:
            raise ac.StudioError(f"--only: no ElevenLabs {spec['list']} named {unknown}")
    rows: list[dict[str, Any]] = []
    owner: dict[str, dict[str, Any]] = {}
    for item in items:
        if not item["file"].startswith(OUT_DIR) or not item["file"].endswith(".wav"):
            raise ac.StudioError(f"{item['id']}: file must be {OUT_DIR}<name>.wav inside the project (got {item['file']})")
        body, fmt, seconds = request_for(kind, item, timeline)
        params = ac.sha256_json({"body": body, "output_format": fmt})
        first = owner.get(item["file"])
        if first is not None:
            # Several cues may reuse one file (a house tick on every cut): it is made, and paid for, once.
            if first["params"] != params or prep_mode(kind, item) != first["mode"]:
                raise ac.StudioError(f"{item['id']}: shares {item['file']} with {first['id']} but asks for a different sound; "
                                     f"give it its own file or the same elevenlabs block")
            rows.append({"id": item["id"], "file": item["file"], "body": body, "output_format": fmt, "seconds": seconds,
                         "params": params, "action": "shared", "shared_with": first["id"], "credits": 0,
                         "prompt": item["elevenlabs"]["prompt"]})
            continue
        exists = (project_dir / item["file"]).is_file()
        if only is not None:
            action = "generate" if item["id"] in only and (force or not exists or params != item["elevenlabs"].get("params_sha256")) else "keep"
        elif force or not exists:
            action = "generate"
        else:
            action = "generate" if params != item["elevenlabs"].get("params_sha256") else "keep"
        rows.append({"id": item["id"], "file": item["file"], "body": body, "output_format": fmt, "seconds": seconds,
                     "params": params, "action": action, "credits": estimate_credits(kind, seconds) if action == "generate" else 0,
                     "prompt": item["elevenlabs"]["prompt"], "mode": prep_mode(kind, item)})
        owner[item["file"]] = rows[-1]
    return {"kind": kind, "doc": doc, "rows": rows, "credits": sum(r["credits"] for r in rows)}


def print_plan(p: dict[str, Any]) -> None:
    unit = "40 credits/s" if p["kind"] == "sfx" else f"~{MUSIC_CREDITS_PER_MIN} credits/min (varies by plan)"
    print(f"ElevenLabs {p['kind']} plan ({unit}):")
    for r in p["rows"]:
        flag = {"generate": "GENERATE", "shared": "shared  "}.get(r["action"], "keep    ")
        what = f"same file as {r['shared_with']}" if r["action"] == "shared" else repr(r["prompt"][:70])
        print(f"  {flag} {r['id']:<6} {r['seconds']:6.1f}s  {r['credits']:5d} cr  {what}")
    n = sum(1 for r in p["rows"] if r["action"] == "generate")
    print(f"Total: {n} generation(s), about {p['credits']} credits (about {p['credits'] * 2} with one retake each).")


def prepare(raw: Path, out: Path, mode: str) -> None:
    """Decode to 48 kHz stereo WAV and prepare it like the house library, so cue gain_db means the same for every file.

    oneshot: 5 ms guards, peak to −1 dBFS. loop: integrated loudness to −23 LUFS, no edge fades (seamless).
    bed (music): −23 LUFS with a −1.5 dBFS limiter and short edge fades. The mixer sets the final levels.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="el-prep-") as work:
        flat = Path(work) / "flat.wav"
        ac.ffmpeg("-i", str(raw), "-ar", str(ac.SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_f32le", str(flat))
        dur = ac.decoded_duration(flat)
        if mode == "oneshot":
            guarded = Path(work) / "guarded.wav"
            ac.ffmpeg("-i", str(flat), "-af", f"afade=t=in:st=0:d=0.005,afade=t=out:st={max(0.0, dur - 0.005):.6f}:d=0.005",
                      "-c:a", "pcm_f32le", str(guarded))
            peak = ac.peak_dbfs(guarded)
            if peak is None:
                raise ac.StudioError(f"{out.name}: ElevenLabs returned silence")
            src, chain = guarded, f"volume={synth.SFX_PEAK_DBFS - peak:.4f}dB"
        else:
            level = ac.loudness(flat)["integrated_lufs"]
            if level is None:
                raise ac.StudioError(f"{out.name}: ElevenLabs returned silence")
            src = flat
            chain = f"volume={synth.BED_LUFS - level:.4f}dB,alimiter=limit={ac.db_to_amp(-1.5):.6f}:level=false:latency=true"
            if mode == "bed":
                chain += f",afade=t=in:st=0:d=0.02,afade=t=out:st={max(0.0, dur - 0.05):.6f}:d=0.05"
        fd, tmp = tempfile.mkstemp(prefix=f".{out.stem}.", suffix=".wav", dir=out.parent)
        os.close(fd)
        try:
            ac.ffmpeg("-i", str(src), "-af", chain, "-c:a", "pcm_s24le", tmp)
            os.replace(tmp, out)
        finally:
            Path(tmp).unlink(missing_ok=True)


def prep_mode(kind: str, item: dict[str, Any]) -> str:
    if kind == "music":
        return "bed"
    return "loop" if item.get("kind") == "ambience" or item["elevenlabs"].get("loop") else "oneshot"


def check_gate(project_dir: Path, allow_without_gate: str | None) -> None:
    if (project_dir / "project.json").is_file():
        from studio_core.project import Project
        status = Project(project_dir).gate_status("storyboard")
        if status != "approved" and not allow_without_gate:
            raise ac.StudioError(f"storyboard gate is '{status}': ElevenLabs credits are spent only after the storyboard is approved "
                                 "(tooling tests: --allow-without-gate \"<reason>\")")


def write(project_dir: Path, kind: str, doc: dict[str, Any], license_check: dict[str, Any], notes: str | None) -> None:
    spec = KINDS[kind]
    doc["meta"] = ac.new_meta(spec["schema"], ac.project_slug(project_dir), doc["meta"].get("created_by", spec["created_by"]),
                              doc, notes or doc["meta"].get("notes"))
    doc["license_check"] = license_check
    ac.write_doc(project_dir / spec["doc"], doc, spec["schema"])


def cost_record(project_dir: Path, kind: str, item_id: str, scene: str | None, seconds: float, credits: float,
                request_id: str | None, estimated: bool) -> None:
    path = project_dir / "logs" / "costs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": ac.now_iso(), "service": "elevenlabs", "operation": KINDS[kind]["operation"], "scene": scene,
              "item": item_id, "units": round(seconds, 2), "unit": "seconds", "estimated_credits": credits,
              "credits_basis": "estimate" if estimated else "response header", "status": "ok", "request_id": request_id}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def generate(project_dir: Path, p: dict[str, Any], client: ElevenLabsClient, license_check: dict[str, Any],
             notes: str | None, logger) -> dict[str, Any]:
    kind, doc = p["kind"], p["doc"]
    by_id = {i["id"]: i for i in doc[KINDS[kind]["list"]]}
    done, failed, credits = [], [], 0.0
    for row in [r for r in p["rows"] if r["action"] == "generate"]:
        item = by_id[row["id"]]
        call = client.sound_generation if kind == "sfx" else client.compose_music
        try:
            result = call(row["body"], row["output_format"])
        except ElevenLabsError as exc:
            failed.append(row["id"])
            logger.error("%s: %s", row["id"], redact(str(exc)))
            if exc.fatal:
                break
            continue
        with tempfile.TemporaryDirectory(prefix="el-media-") as work:
            raw = Path(work) / f"raw{extension(row['output_format'])}"
            raw.write_bytes(result.audio)
            prepare(raw, project_dir / row["file"], prep_mode(kind, item))
        used = result.cost if result.cost is not None else float(row["credits"])
        credits += used
        stamp = {"params_sha256": row["params"], "request_id": result.request_id, "generated_at": ac.now_iso(),
                 "output_format": row["output_format"]}
        if row["body"].get("model_id"):
            stamp["model_id"] = row["body"]["model_id"]
        if kind == "music":
            stamp["song_id"] = result.song_id
        item["elevenlabs"].update(stamp, credits=used)
        for other in p["rows"]:
            if other["action"] == "shared" and other["shared_with"] == row["id"]:
                by_id[other["id"]]["elevenlabs"].update(stamp, credits=0)
        scene = item.get("scene_id") or item.get("start_scene")
        cost_record(project_dir, kind, row["id"], scene, row["seconds"], used, result.request_id, result.cost is None)
        write(project_dir, kind, doc, license_check, notes)
        done.append(row["id"])
        logger.info("%s → %s (%.1fs, %.0f credits)", row["id"], row["file"], row["seconds"], used)
    return {"generated": done, "failed": failed, "credits": credits}


def main(kind: str, argv: list[str] | None = None) -> int:
    spec = KINDS[kind]
    ap = argparse.ArgumentParser(prog=spec["tool"], description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True, help="project slug or path")
    ap.add_argument("--only", help=f"comma-separated {spec['list']} ids to (re)generate")
    ap.add_argument("--force", action="store_true", help="regenerate even if unchanged")
    ap.add_argument("--check-account", action="store_true", help="free reads: plan tier and remaining credits")
    ap.add_argument("--confirm-cost", action="store_true", help="make the billed calls (after the user approved the estimate)")
    ap.add_argument("--allow-without-gate", metavar="REASON", help="tooling test only: generate before the storyboard gate; the reason is logged")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    try:
        project_dir = ac.resolve_project(args.project)
        logger = get_logger(project_dir, args.verbose)
        only = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
        p = plan(project_dir, kind, only, args.force)
        if not p["rows"]:
            print(f"No ElevenLabs {spec['list']} in {spec['doc']} (add an \"elevenlabs\" block to each one).")
            return 0
        print_plan(p)
        today = datetime.now(timezone.utc).date().isoformat()
        client = subscription = None
        if args.check_account or args.confirm_cost:
            api = ac.voices_config()["api"]
            client = ElevenLabsClient(api, get_secret(api.get("key_env_var", "ELEVENLABS_API_KEY")) or "")
            subscription = optional_read(client.subscription, "plan tier and remaining credits (user_read)")
        lic = commercial_terms(subscription, today, kind)
        if subscription is not None:
            remaining = int(subscription.get("character_limit", 0)) - int(subscription.get("character_count", 0))
            print(f"Account: plan {lic['plan']}, commercial use {lic['commercial_use']}, {remaining} credits left this period.")
            if args.confirm_cost and p["credits"] > remaining:
                print(f"BLOCKED: estimate {p['credits']} credits exceeds the {remaining} remaining.")
                return 1
        elif client is not None:
            print("Account: plan not readable with this key, so commercial use is 'unknown' and remaining credits were not checked.")
        if ac.is_monetized(project_dir) and lic["commercial_use"] != "allowed" and client is not None:
            print("BLOCKED for billed generation: the project is monetized and commercial use is not confirmed for this plan.")
            if args.confirm_cost:
                return 1
        if not args.confirm_cost:
            print("DRY RUN: no billed call made. Re-run with --confirm-cost once the user has approved the estimate above.")
            return 0
        if p["credits"] == 0:
            print("Nothing to generate: every item is up to date.")
            return 0
        check_gate(project_dir, args.allow_without_gate)
        notes = None
        if args.allow_without_gate:
            notes = f"Generated before the storyboard gate for a tooling test: {redact(args.allow_without_gate)}"
            event(project_dir, f"{kind}_without_gate", reason=redact(args.allow_without_gate))
        summary = generate(project_dir, p, client, lic, notes, logger)
        print(f"Generated {len(summary['generated'])} item(s), about {summary['credits']:.0f} credits; failed: {summary['failed'] or 'none'}.")
        return 1 if summary["failed"] else 0
    except (ac.StudioError, ElevenLabsError) as exc:
        print(f"error: {redact(str(exc))}", file=sys.stderr)
        return 1

