---
paths:
  - "scripts/editing/**"
  - "scripts/audio/**"
  - "scripts/captions/**"
  - "scripts/elevenlabs/**"
  - ".claude/skills/video-editor/**"
  - ".claude/skills/sound-designer/**"
  - ".claude/skills/music-director/**"
  - ".claude/skills/caption-designer/**"
  - ".claude/skills/elevenlabs-voice-director/**"
---

# Audio, video and caption tooling rules

- FFmpeg 9.1 here has **no libass and no libfreetype**: the `subtitles` and `drawtext` filters do not exist. Captions are a Blender-rendered transparent overlay composited with `overlay`, plus an `.srt` sidecar and a `mov_text` track.
- Available filters include xfade, acrossfade, amix, loudnorm, sidechaincompress, ebur128, blackdetect, freezedetect, silencedetect, overlay. Plain `xfade` shortens the output, so use the length-preserving pattern from the video-editor skill. `loudnorm` prints its measurement JSON only at info log level.
- Loudness targets come from `config/audio.json` (master −14 LUFS integrated, −1 dBTP). Measure them; don't assume.
- Log every ffmpeg command into `edit/edit.json → ffmpeg_commands` so assembly is reproducible.
- ElevenLabs: key from the environment only, retries per `config/voices.json`, regenerate failed segments only, store alignment timestamps, and record characters used in `logs/costs.jsonl`. Endpoints and payloads must be verified against the current official docs before the first live call (Phase 6).
- In zsh, don't put a command with arguments in a variable and run `$VAR`. Use a function. Write `${VAR}` before modifiers to avoid `$VAR:l`-style expansion.
