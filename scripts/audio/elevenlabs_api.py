"""Minimal stdlib ElevenLabs REST client (no SDK).

Endpoints, parameters and pricing were checked against the official docs on 2026-12-12; see
.claude/skills/elevenlabs-voice-director/references/elevenlabs-api.md for the URLs. The API key is passed
only in the `xi-api-key` header. It never appears in URLs, logs, exceptions or files: every error message
goes through studio_core.log.redact.

Billed vs free: text-to-speech, sound-generation and music calls consume credits. GET /v1/user/subscription,
/v1/models, /v2/voices and /v1/voices/{id} do not.

Sound effects and music (official docs read 2026-12-12; URLs in the voice-director references):
- POST /v1/sound-generation?output_format=…  body {text, duration_seconds 0.5–30, loop, prompt_influence 0–1, model_id}
  → raw audio bytes. Pricing FAQ: 40 credits per second with a set duration (200 per generation when automatic).
- POST /v1/music?output_format=…  body {prompt, music_length_ms 3000–600000, force_instrumental, model_id} → raw audio
  bytes. "The Music API is available for paid subscribers." Pricing FAQ: "about 900 [credits] per minute, and the exact
  cost varies by plan". Music Terms (09 Oct 2026) §2.1: prompts must not contain an artist's name, a song or album title
  or lyrics.
"""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

import audio_common  # noqa: F401  (sets up sys.path for studio_core)
from studio_core.log import redact

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER_S = 120

# API credit cost per character (https://elevenlabs.io/pricing, FAQ, re-read 2026-12-12): "Through the API,
# Eleven v4, v3, and Multilingual v2 also cost 1 credit, while Turbo, Flash, and v3 Conversational models
# cost 0.5." GET /v1/models → model_rates.character_cost_multiplier is preferred when available.
CREDITS_PER_CHAR = {
    "eleven_v4": 1.0,
    "eleven_v3": 1.0,
    "eleven_multilingual_v2": 1.0,
    "eleven_multilingual_v1": 1.0,
    "eleven_v4_turbo": 0.5,
    "eleven_v3_conversational": 0.5,
    "eleven_flash_v2_5": 0.5,
    "eleven_flash_v2": 0.5,
    "eleven_turbo_v2_5": 0.5,
    "eleven_turbo_v2": 0.5,
}
# https://elevenlabs.io/docs/developers/guides/cookbooks/text-to-speech/request-stitching (2026-12-12): not available
# for eleven_v3; at most 3 previous_request_ids (more → 400); ids no older than two hours.
NO_STITCHING_MODELS = {"eleven_v3"}
MAX_STITCH_IDS = 3
STITCH_MAX_AGE_S = 2 * 3600

# Terms of Service (Non-EEA), last updated 09 October 2026, §1(c): Free Users "may only use the Services for
# non-commercial purposes"; Paid Users "may use the Services for commercial purposes". Pricing lists
# "Commercial License" from Starter up. Read 2026-12-12.
SFX_CREDITS_PER_S = 40          # pricing FAQ, 2026-12-12: "40 per second with manual duration"
SFX_AUTO_CREDITS = 200          # "200 per generation" when the duration is left to the model
MUSIC_CREDITS_PER_MIN = 2300    # FAQ says "about 900 per minute ... varies by plan", but the first live track (2026-12-12,
                                # grant plan) cost 1,069 credits for 28 s (~2,290/min): quote the observed rate so the
                                # dry run never under-quotes. SFX stays at the documented 40/s (observed 10/s: over-quotes).
SFX_MIN_S, SFX_MAX_S = 0.5, 30.0
MUSIC_MIN_S, MUSIC_MAX_S = 3.0, 300.0   # API accepts 3000–600000 ms; the capability page states a 5-minute maximum

PRODUCT_NOTES = {
    "tts": "",
    "sfx": (" Sound effects: the Sound Effects page lists Free 'Personal use only' and Starter+ 'Commercial'; its FAQ says paid "
            "accounts may use them royalty-free in commercial projects, YouTube videos included (read 2026-12-12)."),
    "music": (" Music: Music Terms (last updated 09 Oct 2026) Exhibit A: API access from Starter up; Starter+ media rights 'All online "
              "and offline commercial use permitted, except film, TV, radio, and Studio Games' (Business+: all); no attribution "
              "from Starter up (Free: 'denote Eleven Music'); Free-Pro are 'For Individual Use Only' (companies need Scale+); "
              "music-streaming distribution of the track itself is prohibited on Free and Starter; §4.4: follow the platform's "
              "AI-content disclosure rules; §2.1: no artist names, song or album titles or lyrics in prompts."),
}

TERMS_NOTE = ("ElevenLabs Terms of Service (Non-EEA, last updated 09 Oct 2026) §1(c): free users non-commercial only, paid "
              "subscribers may use the Services commercially; pricing page lists 'Commercial License' from Starter up. "
              "Checked 2026-12-12. EEA accounts are under the EEA terms: re-check if the account is in the EEA.")


# Paid plans on the public pricing page (checked 2026-12-12). Any other tier (a grant, a custom contract) has its own
# terms, so its commercial use stays "unknown" until someone reads them.
PUBLISHED_PAID_TIERS = frozenset({"starter", "creator", "pro", "scale", "business", "enterprise"})

class ElevenLabsError(Exception):
    def __init__(self, message: str, status: int | None = None, fatal: bool = False, attempts: int = 1):
        super().__init__(redact(message))
        self.status = status
        self.fatal = fatal  # stop the whole run (auth, quota), not just this segment
        self.attempts = attempts


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes
    attempts: int


@dataclass
class MediaResult:
    audio: bytes
    request_id: str | None
    song_id: str | None
    cost: float | None
    content_type: str | None
    attempts: int


@dataclass
class TTSResult:
    audio: bytes
    alignment: dict[str, Any]
    request_id: str | None
    character_cost: int | None
    attempts: int


def credits_per_char(model_id: str, models: list[dict[str, Any]] | None = None) -> float:
    for model in models or []:
        if model.get("model_id") == model_id:
            rate = (model.get("model_rates") or {}).get("character_cost_multiplier")
            if isinstance(rate, (int, float)):
                return float(rate)
    return CREDITS_PER_CHAR.get(model_id, 1.0)


def commercial_terms(subscription: dict[str, Any] | None, today: str, product: str = "tts") -> dict[str, Any]:
    """license_check block from the subscription tier and the terms read on 2026-12-12 (product: tts | sfx | music)."""
    extra = PRODUCT_NOTES.get(product, "")
    if not subscription:
        return {"plan": "unknown", "commercial_use": "unknown", "attribution_required": True, "checked_at": today,
                "notes": "Subscription not read. " + TERMS_NOTE + extra}
    tier = str(subscription.get("tier") or "unknown")
    status = str(subscription.get("status") or "unknown")
    if tier.lower() == "free" or status in ("free", "free_disabled"):
        use, attribution = "not_allowed", True
        note = (f"Plan '{tier}' (status {status}) is a free plan: non-commercial use only. No attribution rule was found in "
                "the terms or pricing (2026-12-12); credit ElevenLabs anyway as a conservative default. ")
    elif status in ("active", "trialing") and tier.lower() not in PUBLISHED_PAID_TIERS:
        use, attribution = "unknown", True
        note = (f"Plan '{tier}' (status {status}) is not one of the published plans ({', '.join(sorted(PUBLISHED_PAID_TIERS))}), "
                "so the commercial terms above may not apply. Read this plan's own terms (grant or custom agreement), then "
                "record what they allow. ")
    elif status in ("active", "trialing"):
        use, attribution = "allowed", False
        note = f"Plan '{tier}' (status {status}) is a paid plan: commercial use permitted; no attribution requirement found. "
    else:
        use, attribution = "unknown", True
        note = f"Plan '{tier}' has status '{status}': commercial rights unclear until the subscription is active. "
    return {"plan": tier, "commercial_use": use, "attribution_required": attribution, "checked_at": today,
            "notes": note + TERMS_NOTE + extra}


def _error_detail(body: bytes) -> tuple[str, bool]:
    """Short error text and whether it means the quota is exhausted (not retryable)."""
    text = body[:600].decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text.strip()[:200], "quota" in text.lower()
    detail = data.get("detail", data) if isinstance(data, dict) else data
    if isinstance(detail, dict):
        status = str(detail.get("status") or detail.get("code") or "")
        msg = str(detail.get("message") or "")
        quota = "quota" in status.lower() or "quota" in msg.lower()
        return (f"{status}: {msg}".strip(": ") or text)[:200], quota
    if isinstance(detail, list):  # 422 validation errors
        parts = [f"{'.'.join(str(x) for x in d.get('loc', []))}: {d.get('msg')}" for d in detail if isinstance(d, dict)]
        return "; ".join(parts)[:200] or text[:200], False
    return str(detail)[:200], False


class ElevenLabsClient:
    def __init__(self, api_cfg: dict[str, Any], key: str, *, urlopen: Callable[..., Any] = urllib.request.urlopen,
                 sleep: Callable[[float], None] = time.sleep):
        if not key:
            raise ElevenLabsError("ELEVENLABS_API_KEY is not set (environment or the git-ignored env file)", fatal=True)
        self.base_url = api_cfg.get("base_url", "https://api.elevenlabs.io").rstrip("/")
        self.timeout = float(api_cfg.get("timeout_s", 120))
        self.backoff = list(api_cfg.get("retry_backoff_s", [2, 5, 15, 40]))[: int(api_cfg.get("max_retries", 4))]
        self._key = key
        self._urlopen = urlopen
        self._sleep = sleep

    def __repr__(self) -> str:  # never show the key
        return f"ElevenLabsClient(base_url={self.base_url!r})"

    def request(self, method: str, path: str, query: dict[str, Any] | None = None, body: dict[str, Any] | None = None,
                accept: str = "application/json") -> Response:
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None}, doseq=True)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"xi-api-key": self._key, "Accept": accept}
        if data is not None:
            headers["Content-Type"] = "application/json"
        waits = [0.0, *self.backoff]
        last_error = "no attempt made"
        for attempt in range(1, len(waits) + 1):
            wait = waits[attempt - 1]
            if wait:
                self._sleep(wait)
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            try:
                with self._urlopen(req, timeout=self.timeout) as resp:
                    hdrs = {k.lower(): v for k, v in resp.headers.items()}
                    return Response(resp.status, hdrs, resp.read(), attempt)
            except urllib.error.HTTPError as exc:
                body_bytes = exc.read() if hasattr(exc, "read") else b""
                detail, quota = _error_detail(body_bytes or b"")
                last_error = f"HTTP {exc.code} on {method} {path}: {detail}"
                if quota:
                    raise ElevenLabsError(last_error + " (quota exhausted)", exc.code, fatal=True, attempts=attempt) from None
                if exc.code in (401, 403):
                    raise ElevenLabsError(last_error + " (check the key and its scope)", exc.code, fatal=True, attempts=attempt) from None
                if exc.code not in RETRYABLE_STATUS or attempt == len(waits):
                    raise ElevenLabsError(last_error, exc.code, attempts=attempt) from None
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after and retry_after.strip().isdigit():
                    waits[attempt] = max(waits[attempt], min(float(retry_after), MAX_RETRY_AFTER_S))
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last_error = f"network error on {method} {path}: {getattr(exc, 'reason', exc)}"
                if attempt == len(waits):
                    raise ElevenLabsError(last_error, attempts=attempt) from None
        raise ElevenLabsError(f"retries exhausted: {last_error}", attempts=len(waits))

    def get_json(self, path: str, query: dict[str, Any] | None = None) -> Any:
        resp = self.request("GET", path, query)
        try:
            return json.loads(resp.body.decode("utf-8"))
        except json.JSONDecodeError:
            raise ElevenLabsError(f"GET {path}: response is not JSON") from None

    # ----- free, read-only -----
    def subscription(self) -> dict[str, Any]:
        return self.get_json("/v1/user/subscription")

    def models(self) -> list[dict[str, Any]]:
        data = self.get_json("/v1/models")
        return data if isinstance(data, list) else []

    def voice(self, voice_id: str) -> dict[str, Any]:
        return self.get_json(f"/v1/voices/{urllib.parse.quote(voice_id, safe='')}")

    def voices(self, *, search: str | None = None, category: str | None = None, voice_type: str | None = None,
               page_size: int = 100, max_pages: int = 5) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        token = None
        for _ in range(max_pages):
            data = self.get_json("/v2/voices", {"page_size": page_size, "search": search, "category": category,
                                                "voice_type": voice_type, "next_page_token": token,
                                                "include_total_count": "false"})
            out += data.get("voices", [])
            token = data.get("next_page_token")
            if not data.get("has_more") or not token:
                break
        return out

    # ----- billed -----
    def _media(self, path: str, body: dict[str, Any], output_format: str) -> MediaResult:
        resp = self.request("POST", path, {"output_format": output_format}, body, accept="*/*")
        ctype = resp.headers.get("content-type")
        if not resp.body or (ctype or "").startswith("application/json"):
            detail, _ = _error_detail(resp.body or b"")
            raise ElevenLabsError(f"POST {path} returned no audio ({ctype}): {detail}", attempts=resp.attempts)
        cost = None
        for name in ("character-cost", "x-character-cost", "credit-cost", "x-credit-cost"):
            raw = (resp.headers.get(name) or "").strip()
            try:
                cost = float(raw) if raw else None
            except ValueError:
                cost = None
            if cost is not None:
                break
        song = resp.headers.get("song-id") or resp.headers.get("x-song-id")
        return MediaResult(audio=resp.body, request_id=resp.headers.get("request-id"), song_id=song, cost=cost,
                           content_type=ctype, attempts=resp.attempts)

    def sound_generation(self, body: dict[str, Any], output_format: str) -> MediaResult:
        return self._media("/v1/sound-generation", body, output_format)

    def compose_music(self, body: dict[str, Any], output_format: str) -> MediaResult:
        return self._media("/v1/music", body, output_format)

    def tts_with_timestamps(self, voice_id: str, body: dict[str, Any], output_format: str) -> TTSResult:
        path = f"/v1/text-to-speech/{urllib.parse.quote(voice_id, safe='')}/with-timestamps"
        resp = self.request("POST", path, {"output_format": output_format}, body)
        try:
            payload = json.loads(resp.body.decode("utf-8"))
            audio = base64.b64decode(payload.pop("audio_base64"))
        except (json.JSONDecodeError, KeyError, ValueError):
            raise ElevenLabsError("text-to-speech response had no decodable audio_base64", attempts=resp.attempts) from None
        if not payload.get("alignment") and not payload.get("normalized_alignment"):
            raise ElevenLabsError("text-to-speech response had no alignment", attempts=resp.attempts)
        cost = resp.headers.get("character-cost")
        return TTSResult(audio=audio, alignment=payload, request_id=resp.headers.get("request-id"),
                         character_cost=int(cost) if cost and cost.strip().isdigit() else None, attempts=resp.attempts)
