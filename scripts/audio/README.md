# scripts/audio: narration and audio tools

Nothing here is implemented yet. All of it is planned for **Phase 6 (ElevenLabs & sound)** in the 9-phase plan (`docs/architecture/overview.md` §8).

| Path | Phase | Purpose |
|---|---|---|
| `elevenlabs_tts.py` | 6 | Generate one narration file per scene with character-level timestamps (stdlib HTTP client, retries, manifest). Key from `ELEVENLABS_API_KEY` only. Endpoints are verified against the current official docs before the first live call. Each billed call is appended to `logs/costs.jsonl` |
| `list_voices.py` | 6 | List voices available to the account to fill `config/voices.json`, including usage-rights notes |
| `timeline.py` | 6 | Derive `plans/timeline.json` (global frames) from the measured narration durations and alignment |
| `mix.py` | 6 | Build SFX/ambience/music stems from `sound/sound.json` + `sound/music.json` and mix under narration with ducking, measured against `config/audio.json` loudness targets |

Rules: `.claude/rules/media-tooling.md` and `.claude/rules/secrets-and-costs.md`.
