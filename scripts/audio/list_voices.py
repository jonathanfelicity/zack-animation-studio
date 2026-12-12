#!/usr/bin/env python3
"""List the ElevenLabs voices available to the account (free GET /v2/voices) and record a profile's voice.

    uv run scripts/audio/list_voices.py                                  # premade + account voices, table
    uv run scripts/audio/list_voices.py --search narration --json
    uv run scripts/audio/list_voices.py --propose                        # rank voices for the house narrator persona
    uv run scripts/audio/list_voices.py --set-profile narrator_default --voice-id <id>            # record as a proposal
    uv run scripts/audio/list_voices.py --set-profile narrator_default --voice-id <id> --confirmed --note "<user's words>"

A voice written without --confirmed is a proposal: elevenlabs_tts.py refuses billed generation until the user has
chosen the voice (usually after hearing auditions) and it is recorded with --confirmed. Never clone or imitate a real
person's voice without documented consent.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

import audio_common as ac
from elevenlabs_api import ElevenLabsClient, ElevenLabsError
from studio_core.log import redact
from studio_core.secrets import get_secret

PERSONA_WORDS = {  # config/house-style.md §10: curious, warm, slightly conspiratorial; clear; never announcer
    "narration": 3, "narrative_story": 3, "informative_educational": 3, "educational": 2, "documentary": 3,
    "warm": 2, "conversational": 2, "friendly": 1, "calm": 1, "clear": 1, "engaging": 1, "natural": 1,
}
AVOID_WORDS = {"announcer", "hyped", "intense", "whisper", "asmr", "news", "child", "characters_animation", "video_games"}


def usage_note(voice: dict[str, Any]) -> str:
    cat = voice.get("category") or "?"
    sharing = voice.get("sharing") or {}
    if cat == "premade":
        note = "ElevenLabs default voice: usable under your plan's terms"
    elif cat in ("cloned", "professional") and voice.get("is_owner"):
        note = "your own clone: only with the speaker's documented consent"
    elif sharing.get("status") in ("enabled", "copied") or cat in ("professional", "high_quality", "famous"):
        note = "Voice Library voice: owner can withdraw it; check notice period and any rate"
    else:
        note = "check origin and rights before use"
    if sharing.get("notice_period"):
        note += f" (notice period {sharing['notice_period']} days)"
    return note


def score(voice: dict[str, Any]) -> int:
    text = " ".join([voice.get("name", ""), voice.get("description") or "", *[str(v) for v in (voice.get("labels") or {}).values()]]).lower()
    value = sum(w for word, w in PERSONA_WORDS.items() if word in text)
    value -= sum(3 for word in AVOID_WORDS if word in text)
    if voice.get("category") == "premade":
        value += 2  # stable and covered by the plan; not withdrawable by a third party
    return value


def row(voice: dict[str, Any]) -> dict[str, Any]:
    labels = voice.get("labels") or {}
    return {"voice_id": voice.get("voice_id"), "name": voice.get("name"), "category": voice.get("category"),
            "labels": {k: labels[k] for k in sorted(labels)}, "usage": usage_note(voice), "preview_url": voice.get("preview_url")}


def client() -> ElevenLabsClient:
    api = ac.voices_config()["api"]
    return ElevenLabsClient(api, get_secret(api.get("key_env_var", "ELEVENLABS_API_KEY")) or "")


def set_profile(profile: str, voice_id: str, confirmed: bool, note: str | None, voice: dict[str, Any]) -> None:
    path = ac.CONFIG_DIR / "voices.json"
    cfg = ac.load_json(path)
    if profile not in cfg.get("profiles", {}):
        raise ac.StudioError(f"no profile '{profile}' in config/voices.json")
    if confirmed and not note:
        raise ac.StudioError("--confirmed needs --note with the user's own words choosing this voice")
    prof = cfg["profiles"][profile]
    prof["voice_id"] = voice_id
    prof["voice_name"] = voice.get("name", "")
    prof["voice_choice"] = {
        "status": "confirmed" if confirmed else "proposed",
        "recorded_at": ac.now_iso(),
        "category": voice.get("category"),
        "usage": usage_note(voice),
        "note": note or "Proposed by list_voices.py --propose; the user has not chosen it yet.",
    }
    ac.write_json_atomic(path, cfg)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--search")
    ap.add_argument("--category", choices=["premade", "cloned", "generated", "professional"])
    ap.add_argument("--voice-type", choices=["personal", "community", "default", "workspace", "non-default", "non-community", "saved"])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--propose", action="store_true", help="rank voices for the house narrator persona and show the top 3")
    ap.add_argument("--set-profile", metavar="PROFILE")
    ap.add_argument("--voice-id")
    ap.add_argument("--confirmed", action="store_true", help="the user chose this voice (needs --note)")
    ap.add_argument("--note", help="the user's words, recorded with the choice")
    ap.add_argument("--no-verify", action="store_true",
                    help="with --set-profile: record the id without GET /v1/voices/{id} (for keys without voices_read)")
    ap.add_argument("--voice-name", help="with --no-verify: the voice's display name")
    args = ap.parse_args(argv)
    try:
        if args.set_profile and args.no_verify:
            if not args.voice_id:
                raise ac.StudioError("--set-profile needs --voice-id")
            voice = {"name": args.voice_name or "", "category": None}
            set_profile(args.set_profile, args.voice_id, args.confirmed, args.note, voice)
            state = "confirmed" if args.confirmed else "proposed"
            print(f"config/voices.json: {args.set_profile} → {voice['name'] or '?'} ({args.voice_id}), {state}, "
                  "not verified against the account (usage rights unknown until checked)")
            return 0
        c = client()
        if args.set_profile:
            if not args.voice_id:
                raise ac.StudioError("--set-profile needs --voice-id")
            voice = c.voice(args.voice_id)  # free GET; also proves the voice exists in this account
            set_profile(args.set_profile, args.voice_id, args.confirmed, args.note, voice)
            state = "confirmed" if args.confirmed else "proposed"
            print(f"config/voices.json: {args.set_profile} → {voice.get('name')} ({args.voice_id}), {state}")
            return 0
        voices = c.voices(search=args.search, category=args.category, voice_type=args.voice_type)
        rows = [row(v) for v in voices]
        if args.propose:
            ranked = sorted(voices, key=lambda v: (-score(v), v.get("name", "")))
            rows = [{**row(v), "score": score(v)} for v in ranked[:3]]
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            for r in rows:
                labels = ", ".join(f"{k}={v}" for k, v in r["labels"].items())
                extra = f" score={r['score']}" if "score" in r else ""
                print(f"{r['voice_id']}  {r['name']:<28} {r['category'] or '?':<12} {labels}{extra}\n    {r['usage']}")
            print(f"{len(rows)} voice(s).")
        return 0
    except (ac.StudioError, ElevenLabsError) as exc:
        print(f"error: {redact(str(exc))}", file=sys.stderr)
        if isinstance(exc, ElevenLabsError) and exc.status in (401, 403) and "voices_read" in str(exc):
            print("hint: this API key is scoped without voices_read. Either enable 'Voices: read' on the key in the "
                  "ElevenLabs dashboard, or pick a voice on the website and record it with "
                  "--set-profile PROFILE --voice-id ID --no-verify --voice-name NAME.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
