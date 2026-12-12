# ElevenLabs REST API: working notes

> **Status: verified 2026-12-12** against the official pages listed in §Sources (each opened on that date). The studio client is `scripts/audio/elevenlabs_api.py` with `scripts/audio/elevenlabs_tts.py`, tested against mocked HTTP (`tests/test_audio.py`). **No billed call has been made yet.** When the docs disagree with this file, the docs win: update this file and the client in the same change.

The client uses Python's standard library (`urllib.request`, `json`, `base64`), not the official SDK. That keeps dependencies at zero and the request/response handling explicit and testable.

## Basics

| Item | Value |
|---|---|
| Base URL | `https://api.elevenlabs.io` (from `config/voices.json → api.base_url`) |
| Auth header | `xi-api-key: <key>` (verified). Keys can carry a **scope restriction** (endpoints the key may call), a **credit quota** and an **IP allowlist** |
| Content type | `application/json` for request bodies |
| Timeout | `config/voices.json → api.timeout_s` (120 s) |
| Retries | `api.max_retries` (4) with `api.retry_backoff_s` `[2, 5, 15, 40]`. `Retry-After` raises the next wait (capped at 120 s) |

**This studio's key (checked 2026-12-12 with free reads):** a restricted key. At first `GET /v1/user/subscription`, `GET /v1/models` and `GET /v2/voices` returned `401 missing_permissions`. The same day the user set Voices: Read, Models: Access and User: Access in the dashboard; Text to Speech, Sound Effects and Music Generation were already allowed. All three reads now succeed: tier `grant`, status `active`, annual billing, `character_limit` 33,010,000; 12 models; 23 voices. If a permission is removed again, the scripts carry on without the read and record the plan and commercial use as `unknown`. The generation permissions have not been exercised, because no billed call was made.

## Text to speech with timestamps (the only billed call)

```
POST /v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128
xi-api-key: <key>
Content-Type: application/json

{
  "text": "Drop a hammer and a feather at the same time. Which one hits the ground first?",
  "model_id": "eleven_multilingual_v2",
  "voice_settings": { "stability": 0.45, "similarity_boost": 0.8, "style": 0.15, "use_speaker_boost": true, "speed": 1.0 },
  "apply_text_normalization": "auto",
  "next_text": "On Earth, the feather loses. Air pushes back on it far more than on the hammer."
}
```

- `output_format` is a query parameter with default `mp3_44100_128`. The client supports `mp3_*`, `wav_*` and `opus_*`; raw `pcm_*`/`ulaw`/`alaw` would need a header.
- Response JSON: `audio_base64` (required), `alignment` and `normalized_alignment` (both optional and nullable; each has `characters`, `character_start_times_seconds`, `character_end_times_seconds`).
- Response headers: `request-id` (store it as `segments[].request_id`, for stitching) and `character-cost` (the generation's cost in characters; logged as the credits billed). Both header names come from the request-stitching guide's code samples.
- The client writes `narration/audio/sNN.<ext>` and stores the JSON minus `audio_base64` (plus provider, voice, model, request id and `text_sent`) as `narration/alignment/sNN.json`. Sentence timing prefers the block whose characters reproduce `text_sent`, then maps normalised text back with a character diff.

### Body fields the studio sends

| Field | Studio use |
|---|---|
| `text` | `text_sent` for one segment (one scene), after `script.json → pronunciations` |
| `model_id` | From the voice profile. Studio default `eleven_multilingual_v2`. `eleven_v4`, `eleven_v4_turbo`, `eleven_v3` and the Flash models also exist; Turbo is superseded by Flash |
| `voice_settings` | From the profile (`stability`, `similarity_boost`, `style`, `use_speaker_boost`, `speed`) |
| `seed` | Only if the profile sets one (best-effort repeatability) |
| `language_code` | Only if the profile sets one; not for `eleven_multilingual_v2` |
| `apply_text_normalization` | `auto` (the studio pre-normalises numbers itself) |
| `previous_request_ids` / `next_request_ids` | Request stitching, see below |
| `previous_text` / `next_text` | Fallback when no fresh neighbouring request id exists |

## Request stitching (per-scene continuity)

Verified rules: at most **3** request ids per side (more gives HTTP 400). Ids should be **no older than two hours**. Stitching is **not available for `eleven_v3`**. When both `previous_text` and `previous_request_ids` are sent, the text is ignored (same for `next_*`).

The studio's implementation (`elevenlabs_tts.stitching`):

- Segments are generated in order, one request at a time.
- previous side: ids of up to 3 contiguous preceding segments with a fresh `request_id` (generated < 2 h ago), closest last. Else `previous_text` of the preceding segment.
- next side: ids of following segments that are kept (not about to be regenerated) and fresh. Else `next_text`.
- Regenerating one segment alone therefore stitches to its neighbours' existing takes when they are recent, and to their text otherwise.

## Free, read-only endpoints

| Purpose | Call | Notes |
|---|---|---|
| Subscription / quota | `GET /v1/user/subscription` | `tier`, `character_count`, `character_limit`, `status` ∈ trialing, active, incomplete, past_due, free, free_disabled. Feeds `license_check` and the remaining-credit check |
| Models | `GET /v1/models` | `model_rates.character_cost_multiplier` (the client prefers it over the built-in rate table) |
| List voices | `GET /v2/voices` | `page_size` ≤ 100 (default 10), `next_page_token`, `has_more`; filters `search`, `category`, `voice_type` |
| One voice | `GET /v1/voices/{voice_id}` | `list_voices.py --set-profile` uses it to prove the voice exists in the account |

## Errors and retry policy (as implemented)

| HTTP | Action |
|---|---|
| 429, 500, 502, 503, 504, network errors, timeouts | Retry with backoff; honour `Retry-After` |
| 401, 403 | Fatal: stop the run (bad key, or a scoped key missing a permission). The message names the missing permission; no key is ever included |
| quota in the error detail (status or message contains "quota") | Fatal: stop and report |
| 400, 404, 422 and others | Not retried. The segment is marked `failed` with a short redacted `error` (422 `detail` lists are flattened to `field: message`) |

A failed segment gets `status: "failed"`, `attempts`, `error` in `narration.json`, and the run continues with the next segment unless the error was fatal. Re-running regenerates only failed, changed or missing segments. The stage is not done while any segment is failed.

## Cost

API credit cost per character (pricing FAQ): Eleven v4, v3 and Multilingual v2 **1 credit/char**; Turbo, Flash and v3 Conversational **0.5 credit/char**. The API price list gives the same 2:1 ratio in USD: $0.08 per 1K characters for v4, v3 and Multilingual v2, and $0.04 for v4 Turbo, v3 Conversational and Flash/Turbo. Self-serve plans deduct credits at a plan-specific rate. See `licensing-and-cost.md` for the estimate and approval flow.

## Sound effects and music (billed; the user wants ElevenLabs for all audio)

Checked in the official docs on 2026-12-12. No page showed a date.

| | Sound effects | Music |
|---|---|---|
| Call | `POST /v1/sound-generation?output_format=…` | `POST /v1/music?output_format=…` |
| Body the studio sends | `text`, `duration_seconds` (0.5–30, always set), `loop`, `prompt_influence` (0–1, default 0.3), `model_id` `eleven_text_to_sound_v3` | `prompt`, `music_length_ms` (3000–600000; the capability page says 5 min max, so the studio caps at 300 s), `force_instrumental` true, `model_id` `music_v2_5` |
| Not used | `enable_logging=false` (enterprise only) | `composition_plan` (can't be combined with `prompt`), `seed` (can't be combined with `prompt`), `finetune_id`, `sign_with_c2pa`, `store_for_inpainting` |
| Response | raw audio bytes in `output_format` (MP3 for all effects; WAV 48 kHz for non-looping) | raw audio bytes; a song id is "in the response headers" (header name not documented) |
| Format the studio asks for | `mp3_44100_128` (every plan; 192 kbps MP3 needs Creator+, 44.1 kHz PCM/WAV needs Pro), decoded to 48 kHz WAV | `mp3_44100_128`, decoded to 48 kHz WAV |
| Cost | Pricing FAQ: 40 credits per second with a set duration (200 per generation when automatic) | Pricing FAQ: "about 900 per minute, and the exact cost varies by plan"; API price $0.15/min. Observed on this account (grant plan, 2026-12-12): sound effects 10 credits/s (response header and account counter agree), music 1,069 credits for 28 s (~2,290/min, from the account counter; no cost header). The dry run quotes 40/s for sound effects and 2,300/min for music so it never under-quotes. |
| Plan | any (Free = personal use only) | "The Music API is available for paid subscribers" |
| Deprecations | `eleven_text_to_sound_v2` (API default) is removed on 1 March 2027 | `music_v1` (API default) is removed on 31 January 2027; migrate to `music_v2_5` |

Not documented: cost or id response headers for either call (`request-id` is stored if present), automatic-duration behaviour beyond the FAQ price, a separate composition-plan endpoint, and what the music API does with a prompt that names an artist (the Music Terms forbid such prompts, so the studio never sends one). The sound-effects minimum duration is 0.5 s on the API reference but 0.1 s on the capability page; the studio uses 0.5 s.

Implementation: `scripts/audio/elevenlabs_api.py` (`sound_generation`, `compose_music`), `scripts/audio/elevenlabs_media.py` (planning, dry run, gate, generation, house-level preparation, cost log), entry points `elevenlabs_sfx.py` and `elevenlabs_music.py`.

## Key handling

1. The client gets the key with `studio_core.secrets.get_secret("ELEVENLABS_API_KEY")` (variable name from `config/voices.json → api.key_env_var`): process environment first, then the git-ignored studio-root env file. Nothing else reads or prints that file.
2. `uv run scripts/pipeline/studio.py doctor` reports presence only.
3. The key goes into the `xi-api-key` header only: never into URLs, logs, exceptions, JSON or command lines. `ElevenLabsClient.__repr__` hides it. Every error message passes through `studio_core.log.redact`. Tests check that an echoed key is redacted and that `costs.jsonl` never contains it.

## Sources (opened 2026-12-12)

| Page | URL | Used for |
|---|---|---|
| Convert with timestamps | https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps | path, `output_format` default, response fields, 3-id limit, text ignored when ids are also sent |
| Authentication | https://elevenlabs.io/docs/api-reference/authentication | `xi-api-key`, scope restriction, credit quota, IP allowlist |
| Get user subscription | https://elevenlabs.io/docs/api-reference/user/subscription/get | fields and status enum |
| List voices (v2) | https://elevenlabs.io/docs/api-reference/voices/search | pagination |
| List models | https://elevenlabs.io/docs/api-reference/models/list | `model_rates.character_cost_multiplier` |
| Request stitching guide | https://elevenlabs.io/docs/developers/guides/cookbooks/text-to-speech/request-stitching | `request-id` / `character-cost` headers, no `eleven_v3`, 2-hour limit, >3 ids → 400 |
| Pricing (FAQ, plans) | https://elevenlabs.io/pricing | credits per character, "Commercial License" from Starter up |
| API pricing | https://elevenlabs.io/pricing/api | USD per 1K characters by model |
| Terms of Service (non-EEA) | https://elevenlabs.io/terms-of-use | last updated 09 Oct 2026, §1(c) commercial use |
| Text to sound effects (API) | https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert | path, body fields and ranges, output formats and tier limits, model ids |
| Sound effects (capability) | https://elevenlabs.io/docs/overview/capabilities/sound-effects | 40 credits/s, v2 deprecation, formats |
| Compose music (API) | https://elevenlabs.io/docs/api-reference/music/compose | path, body fields and ranges, model ids, output formats |
| Music (capability) | https://elevenlabs.io/docs/overview/capabilities/music | paid subscribers only, 3 s–5 min, v1 deprecation |
| Music Terms | https://elevenlabs.io/music-terms | last updated 09 Oct 2026: Exhibit A rights by plan, §2.1 prompt restrictions, §4.4 platform AI disclosure |
| Sound effects page | https://elevenlabs.io/sound-effects | Free "Personal use only", Starter+ "Commercial"; FAQ: royalty-free commercial use on paid accounts, YouTube included |

The errors reference page refused automated fetching (HTTP 403), so the error handling above follows the API reference pages and observed responses (the live `401 missing_permissions` body).
