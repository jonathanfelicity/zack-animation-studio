# ElevenLabs REST API: working notes

> **Status: unverified.** These notes come from prior knowledge of the public ElevenLabs API. Every endpoint, parameter, limit and error shape below must be **verified against current docs in Phase 5** (https://elevenlabs.io/docs/api-reference) before code depends on it. When the docs disagree with this file, the docs win: update this file in the same change.

The studio client (`scripts/audio/elevenlabs_tts.py`, Phase 5) uses Python's standard library (`urllib.request`, `json`, `base64`), not the official SDK. That keeps dependencies at zero and the request/response handling explicit and testable.

## Basics

| Item | Value |
|---|---|
| Base URL | `https://api.elevenlabs.io` (from `config/voices.json → api.base_url`) |
| Auth header | `xi-api-key: <key>` |
| Content type | `application/json` for request bodies |
| Timeout | `config/voices.json → api.timeout_s` (120 s) |
| Retries | `api.max_retries` (4) with `api.retry_backoff_s` `[2, 5, 15, 40]` |

## Endpoints the studio uses

### Text to speech (audio bytes)

```
POST /v1/text-to-speech/{voice_id}?output_format=mp3_44100_128
xi-api-key: <key>
Content-Type: application/json

{
  "text": "Drop a hammer and a feather at the same time. Which one hits the ground first?",
  "model_id": "eleven_multilingual_v2",
  "voice_settings": {
    "stability": 0.45,
    "similarity_boost": 0.8,
    "style": 0.15,
    "use_speaker_boost": true,
    "speed": 1.0
  },
  "previous_text": "",
  "next_text": "On Earth, the feather loses. Air pushes back on it far more than on the hammer.",
  "previous_request_ids": []
}
```

The response body is raw audio in the requested `output_format`. A request id comes back in a response header (believed to be `request-id`; verify) and is needed for stitching. Store it as `narration.json → segments[].request_id`.

### Text to speech with timestamps (studio default)

```
POST /v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128
```

Same body. The response is JSON:

```json
{
  "audio_base64": "<base64 mp3>",
  "alignment": {
    "characters": ["D", "r", "o", "p", " ", "a", "..."],
    "character_start_times_seconds": [0.0, 0.07, 0.12, "..."],
    "character_end_times_seconds": [0.07, 0.12, 0.19, "..."]
  },
  "normalized_alignment": { "...": "same shape, for the text after the service's own normalisation" }
}
```

- Decode `audio_base64` to `narration/audio/sNN.mp3`.
- Save the whole JSON *minus* `audio_base64` to `narration/alignment/sNN.json`. It is the source for caption word timing and sentence timing in `plans/timeline.json`.
- Use `alignment` (matches `text_sent`), not `normalized_alignment`, for mapping back to sentences. Fall back to `normalized_alignment` only if the characters do not match `text_sent`.

### Supporting endpoints

| Purpose | Call | Notes |
|---|---|---|
| List voices | `GET /v1/voices` (older) or `GET /v2/voices` (paginated, searchable) | Returns `voice_id`, `name`, `category`, `labels`, preview URL |
| One voice | `GET /v1/voices/{voice_id}` | Check it still exists before a production |
| Voice default settings | `GET /v1/voices/{voice_id}/settings` | Baseline for tuning |
| Models | `GET /v1/models` | `model_id`, languages, `can_do_text_to_speech`, per-request character limits |
| Subscription / quota | `GET /v1/user/subscription` | Plan tier, `character_count`, `character_limit`, reset date: feeds the licence and cost checks |
| History | `GET /v1/history` | Recover a lost file by request id instead of paying again |

## Body and query parameters

| Field | Where | Studio use |
|---|---|---|
| `text` | body | `text_sent` for one segment (one scene) |
| `model_id` | body | From the voice profile. Candidates (verify availability): `eleven_multilingual_v2` (quality, stable: studio default), `eleven_turbo_v2_5` / `eleven_flash_v2_5` (faster, cheaper per character), `eleven_v3` (more expressive; may not support every parameter below) |
| `voice_settings.stability` | body | 0–1. Lower = more varied and emotional, higher = more even and monotone |
| `voice_settings.similarity_boost` | body | 0–1. How closely to stick to the original voice. High values can reproduce artefacts in the source recording |
| `voice_settings.style` | body | 0–1. Style exaggeration. Raises expressiveness and latency. Keep ≤ 0.35 |
| `voice_settings.use_speaker_boost` | body | Boolean. Slightly stronger similarity |
| `voice_settings.speed` | body | Around 0.7–1.2 (verify range). Studio keeps 0.95–1.08 |
| `previous_text` / `next_text` | body | Neighbouring segments' text, for natural intonation across scene cuts |
| `previous_request_ids` / `next_request_ids` | body | Request ids of neighbouring generations (a small maximum, believed to be 3), for prosody continuity ("request stitching"). Verify model support |
| `seed` | body | Integer for best-effort repeatability of a take. Record it if used |
| `language_code` | body | Only for models that accept it; leave unset for `eleven_multilingual_v2` unless the docs say otherwise |
| `apply_text_normalization` | body | `auto` / `on` / `off`. The studio pre-normalises numbers itself, so use `auto` |
| `output_format` | query | `mp3_44100_128` default. `pcm_44100` / `pcm_48000` produce raw PCM with no header and need wrapping. Some formats require higher tiers |
| `enable_logging` | query | Leave at the default unless the user asks for zero-retention mode (plan-dependent) |

Per-request character limits depend on the model (thousands of characters; verify via `GET /v1/models`). A studio segment is 50–600 characters, far below any limit. Never batch a whole long-form script into one request: per-scene files are what make retakes cheap and timing precise.

## Request stitching recipe (per-scene continuity)

Generate segments **in order**. For segment *i*:

```
previous_text        = text_sent[i-1]   (or omit for i = 0)
next_text            = text_sent[i+1]   (or omit for the last)
previous_request_ids = [request_id[i-1]] (up to the last 3 if supported)
```

When regenerating segment *i* alone, pass the same neighbours and the neighbours' **existing** request ids, so the new take still matches the old ones. If the chosen model rejects stitching parameters (422), drop them, note it in `narration.json → meta.notes`, and rely on identical settings plus a short listen-through.

## Errors and retry policy

| HTTP | Typical cause | Action |
|---|---|---|
| 400 | Malformed request, unsupported format for the plan | Do not retry. Fix and log the error `detail` |
| 401 | Missing or invalid key; some quota/permission failures also surface here | Do not retry. Stop and tell the user (no key in the message) |
| 404 | Unknown `voice_id` (voice deleted or not in the account) | Do not retry. Re-cast the voice |
| 422 | Validation error: the body has a `detail` list naming the bad field | Do not retry. Fix the field |
| 429 | Rate limit or too many concurrent requests | Retry with backoff `[2, 5, 15, 40]` s. Honour `Retry-After` if present. Generate sequentially (concurrency 1) |
| 5xx | Server-side | Retry with the same backoff |
| Network / timeout | Connectivity | Retry with backoff. After `max_retries`, mark the segment `failed` with `error` and continue with the others |

Quota exhaustion is reported in the error body (a `detail.status` such as `quota_exceeded`; verify the code). Treat it as non-retryable and report the remaining quota to the user.

After all retries, a failed segment gets `status: "failed"`, `attempts: N`, `error: "<short reason, no secrets>"` in `narration.json`. The stage is **not** done while any segment is failed.

## Key handling

1. The client gets the key with `studio_core.secrets.get_secret("ELEVENLABS_API_KEY")` (variable name from `config/voices.json → api.key_env_var`). It checks the process environment first, then a git-ignored studio-root `.env` with plain `KEY=VALUE` lines. Nothing else ever reads or prints `.env`.
2. `studio_core.secrets.secret_source(name)` reports *where* a key came from (env / .env / missing) without revealing it. `uv run scripts/pipeline/studio.py doctor` uses it.
3. The key goes into the `xi-api-key` header only: never into URLs, logs, exceptions, JSON or command lines (command lines are visible in `ps` and shell history).
4. Log lines and stored errors go through `studio_core.log.get_logger()` (its `RedactingFilter` masks known secret values) or `studio_core.log.redact(text)` before being written to `narration.json → segments[].error`.
5. Checking presence is allowed: `test -n "$ELEVENLABS_API_KEY" && echo set`. Printing, `cat .env`, `env | grep ELEVEN` and `echo $ELEVENLABS_API_KEY` are not.

## Minimal stdlib client shape (Phase 5 reference, untested)

```python
import base64, json, os, time, urllib.error, urllib.request

def tts_with_timestamps(base_url: str, voice_id: str, body: dict, output_format: str,
                        key: str, timeout_s: int, backoff: list[int]) -> tuple[bytes, dict, str | None]:
    url = f"{base_url}/v1/text-to-speech/{voice_id}/with-timestamps?output_format={output_format}"
    data = json.dumps(body).encode()
    for attempt, wait in enumerate([0, *backoff]):
        time.sleep(wait)
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"xi-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                payload = json.load(resp)
                audio = base64.b64decode(payload.pop("audio_base64"))
                return audio, payload, resp.headers.get("request-id")
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"ElevenLabs HTTP {e.code}: {e.read()[:300]!r}") from None
        except (urllib.error.URLError, TimeoutError):
            pass
    raise RuntimeError("ElevenLabs: retries exhausted")
```

The Phase 5 implementation adds: attempt counting for `narration.json`, `Retry-After` handling, atomic file writes, logging through the redacting logger, and a dry-run mode that prints the plan and character count without calling the API.
