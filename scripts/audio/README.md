# scripts/audio: narration, sound effects and music (ElevenLabs), timing lock and the mix

Phase 6 (ElevenLabs & sound). Stdlib Python plus FFmpeg and the macOS `say` command; nothing to install. Every script has `--help`.
Tests: `uv run python -m unittest discover -s tests -p 'test_audio.py'` (HTTP mocked, no network).

| Script | Status | What it does |
|---|---|---|
| `elevenlabs_tts.py` | exists, tested (mocked HTTP in `tests/test_audio.py`; first live billed run 2026-12-12: demo, 4 scenes, voice George, 379 credits) | One narration file per scene from `script/script.json` with character timestamps (`POST /v1/text-to-speech/{voice}/with-timestamps`). Request stitching (≤3 request ids, ≤2 h old, never for `eleven_v3`). Retries on 429/5xx/network with `Retry-After`, and stops on 401/403/quota. Regenerates only segments whose text, voice, model or settings changed (`text_hash`), plus failed or missing ones. **Dry run by default**: prints the per-scene plan and the credit estimate. `--check-account` adds free reads (plan, remaining credits, model rate). Billed calls need `--confirm-cost`, a user-confirmed voice and the storyboard gate approved. Every billed call is appended to `logs/costs.jsonl`. |
| `list_voices.py` | exists, tested with mocks; live listing refused by the current key (no `voices_read`) | Lists account voices (`GET /v2/voices`, free) with usage-rights notes. `--propose` ranks voices for the house narrator persona. `--set-profile P --voice-id ID` records the choice in `config/voices.json` as `proposed`. `--confirmed --note "<user's words>"` records the user's choice. `--no-verify --voice-name N` records an id copied from the website when the key cannot read voices. |
| `local_tts.py` | exists, tested | Free offline DRAFT narration with macOS `say` (default Samantha, from `config/voices.json → local_draft`). Sentence boundaries are measured. Per-character timing inside a sentence is estimated (`alignment_basis: "estimated"`). Writes `provider: "macos_say"`, `draft: true`, `commercial_use: "not_allowed"` (macOS SLA §2.F: personal, non-commercial only). Never deliverable. Refuses to overwrite ElevenLabs audio without `--replace-elevenlabs`. **Disabled:** the user wants ElevenLabs for all narration, so the CLI refuses while `config/voices.json → local_draft.enabled` is false. |
| `elevenlabs_sfx.py`, `elevenlabs_music.py` (engine `elevenlabs_media.py`) | exists, tested (scripted HTTP in `tests/test_elevenlabs_media.py`; first live billed run 2026-12-12: demo, 10 sound effects for 256 credits and a 28 s music bed) | Every cue in `sound/sound.json` / track in `sound/music.json` with an `elevenlabs` block is generated into `sound/elevenlabs/<name>.wav`. Sound effects: `POST /v1/sound-generation`, 0.5–30 s, always a set duration (40 credits/s). Music: `POST /v1/music`, `music_v2_5`, instrumental (about 900 credits/min). Decoded to 48 kHz and prepared like the house library (one-shots peak −1 dBFS; loops and beds −23 LUFS). Dry run by default; `--check-account` free reads; `--confirm-cost` bills after the user's yes, after the storyboard gate; each call goes to `logs/costs.jsonl`; only changed items are regenerated (`params_sha256`). Prompts with names or "in the style of" are refused. |
| `timeline.py` | exists, tested | Builds `plans/timeline.json` from the measured narration: `frames = ceil((pre + audio + post) × fps)`, scenes contiguous from frame 1, post-roll absorbs the rounding, sentence times from the alignment. Warns when the narration is a draft or the script changed. |
| `synth.py` | exists, tested; **disabled** (`config/audio.json → procedural.enabled: false`, the user wants ElevenLabs for all audio) | Deterministic, studio-original procedural audio into `sound/generated/`. SFX: whoosh, tick, subswell, thud, rustle, rise, ping, swell. Beds: wind, rumble, drone, outdoor_day. Music: pad, pulse. SFX are peak-normalised to −1 dBFS; beds and music to −23 LUFS. `--project` renders every cue or track that has a `generated` block and skips unchanged ones (manifest fingerprint). `--list` shows recipes and parameters. |
| `mix.py` | exists, tested | Stems `sound/stems/{narration,sfx,ambience,music,master}.wav` (48 kHz stereo 24-bit, exact programme length). Narration is normalised to `config/audio.json` (−16 LUFS). Music sits at `music_bed_db` under it, with silences and sidechain ducking. The master gets gain plus a true-peak limiter to −14 LUFS / −1 dBTP. Measures every stem and writes `sound/sound.json → mix_report` (rewritten only when the measurements change). Exit 0 pass, 2 targets missed, 1 error. `--preview` writes to `sound/stems/preview/` and records nothing. |
| `audio_common.py`, `elevenlabs_api.py` | library | Shared helpers (pronunciations, alignment → sentence spans, loudness and duration measurement) and the stdlib ElevenLabs client. |

## Typical run

```bash
uv run scripts/audio/elevenlabs_tts.py --project <slug> --check-account     # free: plan + estimate, no billed call
#   → ask the user to approve the estimate, then:
uv run scripts/audio/elevenlabs_tts.py --project <slug> --confirm-cost
uv run scripts/audio/timeline.py --project <slug>
uv run scripts/audio/elevenlabs_sfx.py --project <slug>                   # dry run: credits for every cue
uv run scripts/audio/elevenlabs_music.py --project <slug>                 # dry run: credits for the bed
#   → ask the user to approve both estimates, then add --confirm-cost to each
uv run scripts/audio/mix.py --project <slug>
```

Narration is always ElevenLabs (the user's standing instruction, 2026-12-12), so timing is locked from the ElevenLabs audio after the storyboard gate. `local_tts.py` stays in the repo for its tests, but it is switched off.

## Conventions

- **Generated audio** (sound-designer / music-director): a cue or track with `"generated": {"recipe", "seed", "params"?, "duration_s"?}` and `"file": "sound/generated/<asset_id>.wav"`. It is original studio work, so it needs no `assets/registry.json` entry. `sound/generated/manifest.json` records recipe, seed, fingerprint and sha256. Prepare music beds at −23 LUFS with `gain_db: 0`; the mixer sets the bed level from `mix.music_bed_db`.
- **Durations**: a generated cue uses `generated.duration_s`, else the cue's `duration_s`, else its window to the end of its (last spanned) scene. A generated track uses its timeline window plus 0.5 s.
- **Secrets**: the key is read only through `studio_core.secrets`. Errors pass through the redacting logger. The key never goes into URLs, JSON or logs.

## Known limits

- First live run (2026-12-12, demo-hammer-feather): narration 379 credits, sound effects 256 credits. The sound-effect cost came from the response header and matched the account counter: 10 credits per second on this plan, a quarter of the documented 40, so the dry run overestimates sound effects. Music returned no cost header; its charge is read from the account counter. The sound-effect and music responses carried no request id, so those cost records have `request_id: null`.
- The API key's free reads work since 2026-12-12: plan `grant` (33.01M credits/period), 12 models, 23 voices. `grant` is not a published plan, so commercial use reads `unknown` and monetized projects are blocked until its terms are checked.
- `say` rates are quantised: 120, 130 and 140 wpm give the same length. Draft timing will differ from the real narration.
- The procedural music is deliberately simple (chord pads and plucked arpeggios). It is a placeholder-quality bed, not a score.

Rules: `.claude/rules/media-tooling.md`, `.claude/rules/secrets-and-costs.md`, `.claude/rules/licensing.md`.
