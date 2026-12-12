# AI 3D Shorts Studio — Project Instructions

This folder is a Claude Code production studio for original, cinematic 3D explainer Shorts ("what would happen if…" genre). It runs on Blender, ElevenLabs and FFmpeg. Claude acts as director and orchestrator, and each craft lives in a skill under `.claude/skills/` (25 skills).

## Entry point

For any "make a video about X" request, use the **production-manager** skill. It owns the pipeline, project state, gates, recovery and reports. Every other skill also works on its own (e.g. "just give me hooks for…", "check this script").

## Pipeline v2 (source of truth: `config/pipeline.json`)

```
brief → topic ⛔ → research → story (+hooks) → script → script_qc + first_listen → ⛔ script
→ storyboard ⛔ → style ⛔* → narration (timing lock) → characters · environments
→ shots · animation · vfx · lighting → scene_build → preview → preview_review → render
→ sound · music · captions → assembly → qc → final ⛔ → output/final/<slug>/
```

⛔ = user approval gate: **topic**, **script**, **storyboard**, **style** (\*only when `design/style.json → approval_required` is true; otherwise recorded as not required) and **final**. Stop and ask at each gate. Never start the next stage in the same turn. Gate rules are in `.claude/rules/approvals-and-honesty.md`.

Narration runs right after the storyboard gate, in parallel with the style stage. Characters and environments wait for the style gate. Animation, cameras, VFX, sound and captions are timed to the *measured* audio in `plans/timeline.json`. Never animate to estimated durations and stretch audio afterwards.

## Golden rules

1. **Originality.** The look lives in `config/house-style.md`. Never copy or imitate another channel's work or name it as a style target. See `.claude/rules/originality.md`.
2. **Facts.** Every claim goes in the claim ledger (`research/claims.json`) with sources. Speculation is labelled and hedged. See `.claude/rules/facts-and-sources.md`.
3. **JSON is the source of truth.** Each stage writes a document that validates against `schemas/<name>.schema.json`. A hook validates JSON on every write. Still run `uv run scripts/pipeline/studio.py validate <slug>` before handoff (cross-document checks). See `.claude/rules/json-data.md`.
4. **One script segment = one storyboard scene = one narration file = one render clip**, sharing the scene id. Every sentence gets a visual beat, and every beat moves something.
5. **Licences before use, secrets never shown, costs approved first.** See `.claude/rules/licensing.md` and `.claude/rules/secrets-and-costs.md`. A hook blocks `.env` reads and credential-variable echoes.
6. **Honesty about tooling.** Nothing is "working" until it has run here. Each SKILL.md has a "Tooling status" section: keep it accurate. Never declare a video complete with a failed scene, a QC blocker, or no human review.
7. **Never publish.** Delivery ends at `output/final/<slug>/`.

Scoped rules load automatically when you work in their paths: `blender-python.md` (Blender scripts) and `media-tooling.md` (FFmpeg, audio, captions).

## Commands

All Python runs through the project venv (Python 3.13, matching Blender's bundled Python):

```bash
uv run scripts/pipeline/studio.py doctor                 # environment check (key presence only)
uv run scripts/pipeline/studio.py new <slug> --title "…" --duration 40 --aspect vertical --request "…" [--monetized]
uv run scripts/pipeline/studio.py status <slug>          # stages, gates, stale outputs, next steps
uv run scripts/pipeline/studio.py next <slug>            # runnable stages, awaiting gates, blockers
uv run scripts/pipeline/studio.py validate <slug> [--stage NAME]
uv run scripts/pipeline/studio.py validate-file <path> --schema <name>
uv run scripts/pipeline/studio.py stage <slug> <stage> start|done|fail|reset [--note "…"]
uv run scripts/pipeline/studio.py approve <slug> topic|script|storyboard|style|final --note "<user's words>"
uv run scripts/pipeline/studio.py request-changes <slug> <gate> --note "…"
uv run scripts/pipeline/studio.py report <slug> [--json]  # per-stage status, attempts and time
uv run scripts/pipeline/studio.py log <slug> "message"
uv run python -m unittest discover -s tests             # test suite
```

Blender headless: `/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python <script> -- <args>`. The Blender MCP (Blender Lab extension) needs Blender running with the add-on enabled. Use it for inspection and previews, and headless scripts for reproducible builds and renders.

## Layout

```
.claude/     skills/ (25) agents/ (5 subagents) rules/ settings.json (hooks)
config/      pipeline.json studio.json house-style.md render_presets.json voices.json audio.json script_rules.json …
schemas/     JSON Schemas (2020-12) for every stage document and library entry
templates/   stages/ (skeletons) library/ (studio-level docs) examples/demo-hammer-feather/ (validated sample)
research/    references/ transcripts/ analyses/ topic-backlog/ source-library/ (studio level)
analytics/   videos/ imports/ (manual YouTube Studio exports only)
assets/      characters/ environments/ objects/ animations/ textures/ sounds/ music/ fonts/ + registry.json
projects/    one folder per production: projects/<slug>/
scripts/     pipeline/ research/ qc/ captions/ blender/ audio/ rendering/ editing/
docs/        architecture/ decisions/ workflows/ installation/
output/      previews/ final/ reports/
tests/       unittest suite
```

## Machine facts (inspected 2026-12-12)

Apple M5 (10-core GPU), 24 GB RAM, macOS 27.2. Blender 5.2.2 LTS at `/Applications/Blender.app` (engine ids `BLENDER_EEVEE`, `CYCLES` with Metal, `BLENDER_WORKBENCH`). FFmpeg 9.1 **without libass/libfreetype**, so the `subtitles`/`drawtext` filters are unavailable and captions use a Blender-rendered overlay (`docs/decisions/0007`). yt-dlp is installed. Not installed: MakeHuman/MPFB, Kdenlive, Audacity, Ollama, Whisper. `ELEVENLABS_API_KEY` is not set yet. Full report: `docs/architecture/technical-assessment.md`.

## Build status (plan: `docs/architecture/overview.md` §8)

| Phase | Scope | Status |
|---|---|---|
| 1 | Machine inspection & architecture | done |
| 2 | Claude Code foundation (rules, skills, agents, hooks, schemas, CLI v2) | done |
| 3 | Research & storytelling tooling | not started |
| 4 | Storyboard & visual design tooling | not started |
| 5 | Blender automation | not started |
| 6 | ElevenLabs & sound | not started |
| 7 | Video editing | not started |
| 8 | Quality control | not started |
| 9 | First complete video ("What Happens If You Fall Into Jupiter?") | not started |
