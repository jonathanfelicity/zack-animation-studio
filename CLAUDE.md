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

**All audio is ElevenLabs** (user's instruction, 2026-12-12): narration, sound effects and music, including previews and tests. Never use the macOS `say` draft voice or procedural synth audio; both are disabled in `config/voices.json` / `config/audio.json`. Each billed run still needs the user's yes on the estimate. If ElevenLabs is blocked, stop and ask. Narration runs right after the storyboard gate, in parallel with the style stage. Characters and environments wait for the style gate. Animation, cameras, VFX, sound and captions are timed to the *measured* audio in `plans/timeline.json`. Never animate to estimated durations and stretch audio afterwards.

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
uv run scripts/pipeline/studio.py report <slug> [--json] [--full]  # per-stage status, attempts, time, costs
uv run scripts/pipeline/studio.py script-stats <slug>    # words and spoken estimates (read-only)
uv run scripts/pipeline/studio.py qc <slug> [--preview]  # automated video QC
uv run scripts/pipeline/studio.py resume <slug>          # diagnose interrupted work (changes nothing)
uv run scripts/pipeline/studio.py deliver <slug>         # copy deliverables to output/final/<slug>/ (final gate first)
uv run scripts/pipeline/studio.py log <slug> "message"
uv run scripts/pipeline/studio.py review --period day|week|month [--json] [--write]   # studio-wide failures, bottlenecks, costs, open experiments (read-only)
uv run scripts/pipeline/studio.py experiment new|list|check|approve|reject …        # experiment registry: experiments/<EXP-NNNN>-<slug>/
uv run python -m unittest discover -s tests             # test suite
```

Production tools (each folder has a README):

```bash
Blender --background --factory-startup --python-exit-code 1 --python scripts/blender/build_scene.py -- --project <slug> --all
uv run scripts/blender/build_character.py --id <id> [--no-renders]   # reusable character asset from character.json → build (MPFB 2 + Rigify)
uv run scripts/research/rea_breakdown.py --ref <refNNNN> --video <file>          # rea-video shot breakdown, offline (then visual review + apply-review)
uv run scripts/audio/elevenlabs_tts.py --project <slug>            # dry run: characters + credits; --check-account (free reads); --confirm-cost to bill
uv run scripts/audio/timeline.py --project <slug>                  # measured audio → plans/timeline.json
uv run scripts/plans/retime.py --project <slug> [--dry-run]        # re-anchor plans after the timing changed
uv run scripts/audio/elevenlabs_sfx.py --project <slug>          # dry run: credits per cue; --confirm-cost to bill
uv run scripts/audio/elevenlabs_music.py --project <slug>        # dry run: credits for the bed; --confirm-cost to bill
uv run scripts/audio/mix.py --project <slug>
uv run scripts/captions/build_captions.py --project <slug> && uv run scripts/captions/render_overlay.py --project <slug>
uv run scripts/rendering/render_scene.py --project <slug> --all --kind preview|final   # resumable
uv run scripts/rendering/check_frames.py --project <slug> --kind preview|final
uv run scripts/editing/assemble.py --project <slug> [--preview]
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
experiments/ <EXP-NNNN>-<slug>/experiment.json + evidence (improvement loop: analytics-improvement-director/references/improvement-loop.md)
assets/      characters/ environments/ objects/ animations/ textures/ sounds/ music/ fonts/ + registry.json
projects/    one folder per production: projects/<slug>/
scripts/     pipeline/ research/ qc/ captions/ blender/ audio/ rendering/ editing/
docs/        architecture/ decisions/ workflows/ installation/
output/      previews/ final/ reports/
tests/       unittest suite
```

## Machine facts (inspected 2026-12-12)

Apple M5 (10-core GPU), 24 GB RAM, macOS 27.2. Blender 5.2.2 LTS at `/Applications/Blender.app` (engine ids `BLENDER_EEVEE`, `CYCLES` with Metal, `BLENDER_WORKBENCH`). FFmpeg 9.1 **without libass/libfreetype**, so the `subtitles`/`drawtext` filters are unavailable and captions use a Blender-rendered overlay (`docs/decisions/0007`). yt-dlp is installed. Character tools installed 2026-12-12 with the user's approval: MPFB 2.0.18 + CC0 asset packs (primary generator), CharMorph 0.4.0 + Vitruvian (alternative, 1.2 GB, no adapter), and the Quaternius UAL1 Standard clips (CC0). Rigify 0.6.10 is bundled; enable it explicitly under `--factory-startup` (`docs/decisions/0008`). rea-video 0.1.0 (uv tool + Claude Code plugin) is installed and used for analysis only, offline (`docs/decisions/0010`). Not installed: MakeHuman standalone, Kdenlive, Audacity, Ollama, Whisper. `ELEVENLABS_API_KEY` is set; the user widened its permissions in the ElevenLabs dashboard on 2026-12-12 (Voices: Read, Models: Access, User: Access; Text to Speech, Sound Effects and Music Generation were already allowed). Free reads now work: plan `grant` (active, annual, 33,010,000 credits per period), 12 models, 23 voices. `grant` is not a published plan, so commercial use stays `unknown` until its own terms are read. The macOS `say` draft voice is disabled: narration is always ElevenLabs. Full report: `docs/architecture/technical-assessment.md`.

## Build status (plan: `docs/architecture/overview.md` §8)

| Phase | Scope | Status |
|---|---|---|
| 1 | Machine inspection & architecture | done |
| 2 | Claude Code foundation (rules, skills, agents, hooks, schemas, CLI v2) | done |
| 3 | Research & storytelling tooling | built and tested; 3 real reference Shorts analysed (captions only), Jupiter topic shortlist made. Ledger + script wait for the topic gate |
| 4 | Storyboard & visual design tooling | done: render-md boards, style sheet, blocking contact sheet rendered from the demo plan |
| 5 | Blender automation | done: 4 demo scenes built + previewed headless from JSON, no manual steps. Character asset pipeline (MPFB 2 + Rigify, `scripts/blender/build_character.py`) built and tested on Theo 2026-12-12 → `assets/characters/theo/theo.blend`. Scene builds load it through `scripts/blender/characters/library_asset.py` (tested in `tests/test_blender_build.py`). The astronaut is still procedural. The demo video was remade with it on 2026-12-12 (s01–s02 re-rendered, same audio), awaiting the user's review. Pose recipes are not mapped to the Rigify rig. Mixamo map untested |
| 6 | ElevenLabs & sound | done: ElevenLabs narration, sound effects and music ran live on the demo (2026-12-12, voice George, 1,704 credits), then timeline, retime, mix, captions, render and assembly. The `grant` plan's commercial terms are unverified, so monetized delivery is blocked |
| 7 | Video editing | done: 1080×1920 H.264 MP4 assembled from real EEVEE renders of the demo (24.6 s, −14.0 LUFS, caption overlay + mov_text + SRT) |
| 8 | Quality control | done: seeded defects caught (tests); a hard-killed final render diagnosed by `resume` and finished; final QC and `deliver` correctly refuse the draft-voice demo |
| 10 | Improvement loop (Hermes Agent request, 2026-12-12) | experiment registry + `studio.py review` built and tested; Hermes Agent **proposed, not installed** (`docs/decisions/0009-hermes-agent.md`): needs the user's yes to install, a model provider and a Telegram bot. The GitHub repo is public |
| 9 | First complete video ("What Happens If You Fall Into Jupiter?") | on hold at the user's request (2026-12-12): no new video until they ask. `projects/jupiter-fall` is parked at the topic gate |
