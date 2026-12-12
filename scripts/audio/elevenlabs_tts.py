#!/usr/bin/env python3
"""Per-scene ElevenLabs narration with character timestamps. DRY RUN BY DEFAULT.

    uv run scripts/audio/elevenlabs_tts.py --project <slug|path>                  # plan + credit estimate, no network
    uv run scripts/audio/elevenlabs_tts.py --project <slug> --check-account       # + free GETs: plan tier, quota, model rate
    uv run scripts/audio/elevenlabs_tts.py --project <slug> --confirm-cost        # billed: generate changed segments
    uv run scripts/audio/elevenlabs_tts.py --project <slug> --audition <voice_id> --confirm-cost   # billed: hook sentence only

Writes narration/audio/<sNN>.<ext>, narration/alignment/<sNN>.json and narration/narration.json, and appends every
billed call to logs/costs.jsonl. Only segments whose text, voice, model, settings or output format changed are
regenerated (segments[].text_hash). Billed calls require: --confirm-cost, a key, a voice the user confirmed
(config/voices.json → profile.voice_choice.status == "confirmed", except auditions), the storyboard gate approved
(or an explicit, logged --allow-without-gate reason for tooling tests), enough remaining credits, and for monetized
projects a plan that permits commercial use.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import audio_common as ac
from elevenlabs_api import (MAX_STITCH_IDS, NO_STITCHING_MODELS, STITCH_MAX_AGE_S, ElevenLabsClient, ElevenLabsError,
                            commercial_terms, credits_per_char)
from studio_core.log import event, get_logger, redact
from studio_core.secrets import get_secret

PLACEHOLDER_VOICE = "REPLACE_WITH_VOICE_ID"
CREATED_BY = "elevenlabs-voice-director"
SUPPORTED_FORMATS = ("mp3_", "wav_", "opus_")


def extension(output_format: str) -> str:
    if not output_format.startswith(SUPPORTED_FORMATS):
        raise ac.StudioError(f"output_format {output_format!r} is not supported by this client (use mp3_*, wav_* or opus_*; raw pcm/ulaw/alaw need wrapping)")
    return output_format.split("_", 1)[0]


def load_profile(name: str) -> dict[str, Any]:
    profiles = ac.voices_config().get("profiles", {})
    if name not in profiles:
        raise ac.StudioError(f"voice profile '{name}' not in config/voices.json (have: {', '.join(profiles)})")
    return profiles[name]


def fingerprint(profile: dict[str, Any]) -> dict[str, Any]:
    return {"provider": "elevenlabs", "voice_id": profile["voice_id"], "model_id": profile["model_id"],
            "output_format": profile["output_format"], "settings": profile.get("settings", {}), "seed": profile.get("seed")}


def text_hash(text_sent: str, profile: dict[str, Any]) -> str:
    return ac.sha256_json({"text": text_sent, **fingerprint(profile)})


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


# ----- planning ------------------------------------------------------------------

def plan(project_dir: Path, profile_name: str, scenes: set[str] | None = None, force: bool = False) -> dict[str, Any]:
    script = ac.load_doc(project_dir, "script/script.json")
    profile = load_profile(profile_name)
    previous = ac.load_doc(project_dir, "narration/narration.json", required=False)
    prev_segs = {s["id"]: s for s in (previous or {}).get("segments", [])} if previous else {}
    prev_is_elevenlabs = bool(previous) and previous.get("provider") == "elevenlabs"
    ext = extension(profile["output_format"])
    rows = []
    for seg in ac.segment_texts(script):
        sid, text = seg["id"], seg["text_sent"]
        want = text_hash(text, profile)
        old = prev_segs.get(sid)
        reason = None
        if not prev_is_elevenlabs:
            reason = "new" if not previous else f"replacing {previous.get('provider')} draft"
        elif not old:
            reason = "new segment"
        elif old.get("status") != "ok":
            reason = f"previous take {old.get('status')}"
        elif old.get("text_hash") != want:
            reason = "text, voice, model or settings changed"
        elif not (project_dir / old["file"]).is_file():
            reason = "audio file missing"
        elif old.get("sha256") and ac.sha256_file(project_dir / old["file"]) != old["sha256"]:
            reason = "audio file changed on disk"
        selected = scenes is None or sid in scenes
        if force and selected:
            reason = reason or "forced"
        action = "generate" if reason and selected else ("reuse" if not reason else "skip")
        rows.append({"id": sid, "text_sent": text, "chars": len(text), "text_hash": want, "action": action,
                     "reason": reason or "unchanged", "file": f"narration/audio/{sid}.{ext}",
                     "alignment_file": f"narration/alignment/{sid}.json", "old": old if prev_is_elevenlabs else None})
    return {"script": script, "profile_name": profile_name, "profile": profile, "previous": previous, "rows": rows}


def estimate(p: dict[str, Any], models: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    rate = credits_per_char(p["profile"]["model_id"], models)
    chars = sum(r["chars"] for r in p["rows"] if r["action"] == "generate")
    return {"rate": rate, "characters": chars, "credits": math.ceil(chars * rate), "with_retakes": math.ceil(2 * chars * rate),
            "all_characters": sum(r["chars"] for r in p["rows"])}


def print_plan(p: dict[str, Any], est: dict[str, Any]) -> None:
    prof = p["profile"]
    print(f"Voice profile {p['profile_name']}: voice_id={prof['voice_id']} model={prof['model_id']} format={prof['output_format']}")
    print(f"{'scene':6} {'chars':>5}  action    reason")
    for r in p["rows"]:
        print(f"{r['id']:6} {r['chars']:>5}  {r['action']:8}  {r['reason']}")
    print(f"To generate: {est['characters']} characters × {est['rate']:g} credit/char ≈ {est['credits']} credits "
          f"(budget {est['with_retakes']} with one retake each). Whole script: {est['all_characters']} characters.")


# ----- generation ----------------------------------------------------------------

def _fresh_id(entry: dict[str, Any] | None, now: datetime) -> str | None:
    if not entry or not entry.get("request_id"):
        return None
    ts = _parse_ts(entry.get("generated_at"))
    if ts is None or (now - ts).total_seconds() > STITCH_MAX_AGE_S:
        return None
    return entry["request_id"]


def stitching(rows: list[dict[str, Any]], state: dict[str, dict[str, Any]], i: int, model_id: str, enabled: bool,
              now: datetime) -> dict[str, Any]:
    """Request-stitching fields for segment i: ids of fresh neighbouring takes (≤3, closest last), else the neighbour's
    text. Never both for one side: the docs ignore previous_text/next_text when the matching ids are also sent."""
    if not enabled or model_id in NO_STITCHING_MODELS:
        return {}
    fields: dict[str, Any] = {}
    prev_ids = []
    for j in range(i - 1, max(-1, i - 1 - MAX_STITCH_IDS), -1):
        rid = _fresh_id(state.get(rows[j]["id"]), now)
        if not rid:
            break
        prev_ids.append(rid)
    if prev_ids:
        fields["previous_request_ids"] = list(reversed(prev_ids))
    elif i > 0:
        fields["previous_text"] = rows[i - 1]["text_sent"]
    next_ids = []
    for j in range(i + 1, min(len(rows), i + 1 + MAX_STITCH_IDS)):
        if rows[j]["action"] == "generate":  # the following take is about to be replaced
            break
        rid = _fresh_id(state.get(rows[j]["id"]), now)
        if not rid:
            break
        next_ids.append(rid)
    if next_ids:
        fields["next_request_ids"] = next_ids
    elif i + 1 < len(rows):
        fields["next_text"] = rows[i + 1]["text_sent"]
    return fields


def _atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".part", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def log_cost(project_dir: Path, scene: str | None, operation: str, units: int, credits: float, request_id: str | None) -> None:
    path = project_dir / "logs" / "costs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": ac.now_iso(), "service": "elevenlabs", "operation": operation, "scene": scene, "units": units,
              "unit": "characters", "estimated_credits": credits, "status": "ok", "request_id": request_id}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def segment_entry(row: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
    if old and row["action"] != "generate":
        return dict(old)
    return {"id": row["id"], "text_sent": row["text_sent"], "file": row["file"], "alignment_file": row["alignment_file"],
            "attempts": 0, "status": "pending"}


def build_doc(project_dir: Path, p: dict[str, Any], state: dict[str, dict[str, Any]], license_check: dict[str, Any],
              notes: str | None) -> dict[str, Any]:
    prof = p["profile"]
    segments = [state[r["id"]] for r in p["rows"]]
    ok = [s for s in segments if s["status"] == "ok"]
    voice = {"profile": p["profile_name"], "voice_id": prof["voice_id"], "model_id": prof["model_id"],
             "output_format": prof["output_format"], "settings": prof.get("settings", {})}
    if prof.get("voice_name"):
        voice["voice_name"] = prof["voice_name"]
    return {
        "meta": ac.new_meta("narration", ac.project_slug(project_dir), CREATED_BY, p["previous"], notes),
        "provider": "elevenlabs",
        "draft": False,
        "voice": voice,
        "script_hash": ac.sha256_file(project_dir / "script" / "script.json"),
        "license_check": license_check,
        "segments": segments,
        "total_duration_s": round(sum(s.get("duration_s", 0) for s in ok), 3),
        "total_characters": sum(int(s.get("characters", 0)) for s in segments),
    }


def check_billable(project_dir: Path, p: dict[str, Any], allow_without_gate: str | None, audition: bool) -> None:
    prof = p["profile"]
    if not audition:
        if prof["voice_id"] in ("", PLACEHOLDER_VOICE):
            raise ac.StudioError(f"profile {p['profile_name']} has no voice_id yet: run scripts/audio/list_voices.py and record the user's choice")
        if (prof.get("voice_choice") or {}).get("status") != "confirmed":
            raise ac.StudioError(f"profile {p['profile_name']}: the voice is not confirmed by the user "
                                 "(list_voices.py --set-profile ... --confirmed --note \"<their words>\")")
    if (project_dir / "project.json").is_file():
        from studio_core.project import Project
        status = Project(project_dir).gate_status("storyboard")
        if status != "approved" and not allow_without_gate:
            raise ac.StudioError(f"storyboard gate is '{status}': ElevenLabs credits are spent only after the storyboard is approved "
                                 "(tooling tests: --allow-without-gate \"<reason>\")")


def generate(project_dir: Path, p: dict[str, Any], client: ElevenLabsClient, license_check: dict[str, Any], rate: float,
             notes: str | None, logger) -> dict[str, Any]:
    prof = p["profile"]
    rows = p["rows"]
    now = datetime.now(timezone.utc)
    state = {r["id"]: segment_entry(r, r["old"]) for r in rows}
    narration_path = project_dir / "narration" / "narration.json"
    stitch_on = bool(prof.get("use_request_stitching", True))
    summary = {"generated": [], "failed": [], "credits": 0.0}
    for i, row in enumerate(rows):
        if row["action"] != "generate":
            continue
        body: dict[str, Any] = {"text": row["text_sent"], "model_id": prof["model_id"],
                                "voice_settings": prof.get("settings", {}), "apply_text_normalization": "auto"}
        if prof.get("seed") is not None:
            body["seed"] = int(prof["seed"])
        if prof.get("language_code"):
            body["language_code"] = prof["language_code"]
        body.update(stitching(rows, state, i, prof["model_id"], stitch_on, now))
        entry = state[row["id"]]
        prev_attempts = int(entry.get("attempts", 0))
        try:
            result = client.tts_with_timestamps(prof["voice_id"], body, prof["output_format"])
        except ElevenLabsError as exc:
            entry.update({"status": "failed", "error": str(exc)[:300], "attempts": prev_attempts + exc.attempts})
            summary["failed"].append(row["id"])
            logger.error("%s: %s", row["id"], exc)
            ac.write_doc(narration_path, build_doc(project_dir, p, state, license_check, notes), "narration")
            if exc.fatal:
                logger.error("stopping: the error is not recoverable by retrying")
                break
            continue
        audio_path = project_dir / row["file"]
        _atomic_bytes(audio_path, result.audio)
        align = {"provider": "elevenlabs", "basis": "measured", "voice_id": prof["voice_id"], "model_id": prof["model_id"],
                 "request_id": result.request_id, "text_sent": row["text_sent"], **result.alignment}
        ac.write_json_atomic(project_dir / row["alignment_file"], align)
        info = ac.probe_audio(audio_path)
        credits = float(result.character_cost) if result.character_cost is not None else round(row["chars"] * rate, 2)
        entry.clear()
        entry.update({
            "id": row["id"], "text_sent": row["text_sent"], "file": row["file"], "alignment_file": row["alignment_file"],
            "duration_s": round(ac.decoded_duration(audio_path), 3), "sample_rate": info["sample_rate"],
            "characters": row["chars"], "attempts": prev_attempts + result.attempts, "status": "ok",
            "sha256": ac.sha256_file(audio_path), "text_hash": row["text_hash"], "generated_at": ac.now_iso(),
            "alignment_basis": "measured", "credits": credits,
        })
        if result.request_id:
            entry["request_id"] = result.request_id
        log_cost(project_dir, row["id"], "tts_with_timestamps", row["chars"], credits, result.request_id)
        event(project_dir, "narration_segment", scene=row["id"], characters=row["chars"], credits=credits)
        summary["generated"].append(row["id"])
        summary["credits"] += credits
        logger.info("%s: %.2fs, %d chars, %.1f credits", row["id"], entry["duration_s"], row["chars"], credits)
        ac.write_doc(narration_path, build_doc(project_dir, p, state, license_check, notes), "narration")
    return summary


def audition(project_dir: Path, voice_id: str, text: str, p: dict[str, Any], client: ElevenLabsClient, rate: float, logger) -> Path:
    prof = p["profile"]
    body = {"text": text, "model_id": prof["model_id"], "voice_settings": prof.get("settings", {}), "apply_text_normalization": "auto"}
    result = client.tts_with_timestamps(voice_id, body, prof["output_format"])
    out_dir = project_dir / "narration" / "auditions"
    n = len(list(out_dir.glob(f"{voice_id}_*.{extension(prof['output_format'])}"))) + 1 if out_dir.is_dir() else 1
    out = out_dir / f"{voice_id}_{n:02d}.{extension(prof['output_format'])}"
    _atomic_bytes(out, result.audio)
    credits = float(result.character_cost) if result.character_cost is not None else round(len(text) * rate, 2)
    log_cost(project_dir, None, "tts_audition", len(text), credits, result.request_id)
    logger.info("audition %s → %s (%d chars, %.1f credits)", voice_id, ac.rel(project_dir, out), len(text), credits)
    return out


def optional_read(fetch, what: str):
    """Free account reads can be refused by a scoped key (HTTP 401 missing_permissions): carry on without them."""
    try:
        return fetch()
    except ElevenLabsError as exc:
        if exc.status in (401, 403) and "permission" in str(exc).lower():
            print(f"note: the API key may not read {what}: {exc}. Continuing without it.")
            return None
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True, help="project slug or path")
    ap.add_argument("--profile", help="voice profile in config/voices.json (default: project settings.voice_profile)")
    ap.add_argument("--scenes", help="comma-separated scene ids to (re)generate; others are kept")
    ap.add_argument("--force", action="store_true", help="regenerate the selected scenes even if unchanged")
    ap.add_argument("--check-account", action="store_true", help="free GETs: plan tier, remaining credits, model credit rate")
    ap.add_argument("--confirm-cost", action="store_true", help="make the billed calls (after the user approved the estimate)")
    ap.add_argument("--allow-without-gate", metavar="REASON", help="tooling test only: generate before the storyboard gate; the reason is logged")
    ap.add_argument("--audition", metavar="VOICE_ID", help="billed: voice the hook sentence (or --text) with this voice into narration/auditions/")
    ap.add_argument("--text", help="audition text (default: the first script sentence)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    try:
        project_dir = ac.resolve_project(args.project)
        logger = get_logger(project_dir, args.verbose)
        proj = ac.load_doc(project_dir, "project.json", required=False) or {}
        profile_name = args.profile or proj.get("settings", {}).get("voice_profile") or ac.studio_config()["defaults"]["voice_profile"]
        scenes = {s.strip() for s in args.scenes.split(",")} if args.scenes else None
        p = plan(project_dir, profile_name, scenes, args.force)
        today = datetime.now(timezone.utc).date().isoformat()
        client = None
        models = subscription = None
        if args.check_account or args.confirm_cost:
            client = ElevenLabsClient(ac.voices_config()["api"], get_secret(ac.voices_config()["api"].get("key_env_var", "ELEVENLABS_API_KEY")) or "")
            subscription = optional_read(client.subscription, "plan tier and remaining credits (user_read)")
            models = optional_read(client.models, "model credit rates (models_read)")
        est = estimate(p, models)
        if args.audition:
            text = args.text or p["script"]["segments"][0]["sentences"][0]["text"]
            est = {**est, "characters": len(text), "credits": math.ceil(len(text) * est["rate"]), "with_retakes": math.ceil(len(text) * est["rate"])}
            print(f"Audition {args.audition}: {len(text)} characters ≈ {est['credits']} credits: {text!r}")
        else:
            print_plan(p, est)
        lic = commercial_terms(subscription, today)
        if subscription is not None:
            remaining = int(subscription.get("character_limit", 0)) - int(subscription.get("character_count", 0))
            print(f"Account: plan {lic['plan']}, commercial use {lic['commercial_use']}, {remaining} credits left this period.")
            if args.confirm_cost and est["credits"] > remaining:
                print(f"BLOCKED: estimate {est['credits']} credits exceeds the {remaining} remaining.")
                return 1
        elif client is not None:
            print("Account: plan not readable with this key, so commercial use is 'unknown' and remaining credits were not checked "
                  "(ask the user for the plan, or give the key the user_read permission).")
        if ac.is_monetized(project_dir) and lic["commercial_use"] != "allowed" and client is not None:
            print("BLOCKED for billed generation: the project is monetized and commercial use is not confirmed for this plan.")
            if args.confirm_cost:
                return 1
        if not args.confirm_cost:
            print("DRY RUN: no billed call made. Re-run with --confirm-cost once the user has approved the estimate above.")
            return 0
        check_billable(project_dir, p, args.allow_without_gate, bool(args.audition))
        notes = None
        if args.allow_without_gate:
            notes = f"Generated before the storyboard gate for a tooling test: {redact(args.allow_without_gate)}"
            event(project_dir, "narration_without_gate", reason=redact(args.allow_without_gate))
        if args.audition:
            audition(project_dir, args.audition, text, p, client, est["rate"], logger)
            return 0
        if est["characters"] == 0:
            print("Nothing to generate: every segment is up to date.")
            return 0
        summary = generate(project_dir, p, client, lic, est["rate"], notes, logger)
        print(f"Generated {len(summary['generated'])} segment(s), {summary['credits']:.1f} credits; failed: {summary['failed'] or 'none'}.")
        return 1 if summary["failed"] else 0
    except (ac.StudioError, ElevenLabsError) as exc:
        print(f"error: {redact(str(exc))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
