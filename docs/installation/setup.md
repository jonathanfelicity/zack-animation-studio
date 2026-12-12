# Setup

Everything below was checked on the studio machine (Apple M5, macOS 27.2) on 2026-12-12. The steps marked **ask first** install software outside the project, so Claude proposes them and waits for your yes.

## 1. Core (required)

| Step | Command / action | Check |
|---|---|---|
| uv | already installed (0.12.5). Otherwise see https://docs.astral.sh/uv/ | `uv --version` |
| Project venv | `uv sync` (Python 3.13 + jsonschema, inside `.venv/`) | `uv run python --version` |
| Blender 5.2 LTS | already at `/Applications/Blender.app` | `doctor` → blender |
| FFmpeg + ffprobe | already installed (9.1, Homebrew) | `doctor` → ffmpeg |
| yt-dlp | already installed (Homebrew) | `yt-dlp --version` |

Then run:

```bash
uv run scripts/pipeline/studio.py doctor          # read-only; exits non-zero if a core check fails
uv run python -m unittest discover -s tests      # full suite
```

`uv sync` must run before Claude Code edits any JSON here: the validate-on-write hook runs `.venv/bin/python`. If `.venv` is missing, the hook reports an error on each write instead of validating.

## 2. Claude Code hooks

The hooks are registered in `.claude/settings.json` and load when Claude Code starts in this folder. Open `/hooks` to review them. After pulling a changed `settings.json` mid-session, open `/hooks` once (or restart) so the new config is read.

| Hook | Event | Effect |
|---|---|---|
| `scripts/pipeline/hooks/validate_on_write.py` | PostToolUse (Write, Edit) | validates the written JSON against its schema and returns errors to Claude |
| `scripts/pipeline/hooks/guard_env.py` | PreToolUse (Read, Edit, Write, Grep, Bash, NotebookEdit) | refuses `.env` access, credential-variable expansion and environment dumps |

## 3. ElevenLabs (needed from Phase 6)

1. Create an account and choose a plan **yourself**. Claude never buys or upgrades subscriptions.
2. Create an API key in the ElevenLabs dashboard.
3. Add it in one of two ways:
   - Shell profile: `export ELEVENLABS_API_KEY="…"`
   - Or copy `.env.example` to `.env` (git-ignored) and fill it in **yourself**. Claude is blocked from opening `.env`.
4. Confirm with `uv run scripts/pipeline/studio.py doctor`. It reports only whether the key is set.

**Licensing:** check your plan's commercial-use terms and the chosen voice's usage rights before monetized videos. Record them in `config/voices.json` and the asset registry. A `--monetized` project cannot pass its final gate otherwise.

**Cost:** narration is billed per character. The voice director estimates characters for the approved script and asks before generating. Each call is logged to `projects/<slug>/logs/costs.jsonl`.

## 4. Blender MCP (optional, for live inspection)

The Blender Lab MCP extension is installed. To use it, start Blender, enable the add-on (Preferences → Add-ons) and start its server. Claude uses it only to inspect and preview. Reproducible builds and renders always run headless:

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python <script> -- <args>
```

## 5. Optional installs (ask first)

The licence notes below are commonly reported summaries. They were **not re-verified at the source** when this page was written. Read the current terms and record them in `assets/registry.json` before using any output.

| Software | Why | How | Licence note (verify) |
|---|---|---|---|
| MPFB 2 (MakeHuman for Blender) | parametric human characters | Blender → Preferences → Get Extensions → MPFB | add-on code reported as GPL. MakeHuman base assets reported as CC0 |
| Mixamo clips | quick rigs and motion clips | web download (free Adobe account) | reported as usable in projects, with raw files not redistributable. Register each clip |
| FFmpeg with libass | only for burning captions with FFmpeg | rebuild or alternate formula | not needed: captions use the overlay path |
| Kdenlive / Audacity | manual touch-ups | Homebrew casks | GPL, free |
| Ollama | local LLM helpers | Homebrew | not used by the pipeline today |

Each proposed dependency gets a decision record in `docs/decisions/` (purpose, licence, size, alternatives) before it is installed.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| A hook error appears on every JSON write | run `uv sync` (`.venv` missing) |
| `doctor` says blender is missing | Blender is not at `/Applications/Blender.app`. Set the path in `config/studio.json → tools.blender` |
| `validate` reports `meta.schema` mismatch | the document was copied from another stage. Fix `meta.schema` |
| `stage … done` refuses | read the message: the output is missing or invalid, or an upstream gate is unsatisfied. Never force it |
