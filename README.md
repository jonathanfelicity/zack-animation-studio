# AI 3D Shorts Studio

A Claude Code production studio for original, cinematic 3D explainer Shorts ("What happens if you fall into Jupiter?"). It runs locally on free tools: **Blender** for scenes, animation and rendering, **FFmpeg** for assembly, **yt-dlp** for public reference research, and **ElevenLabs** (paid, metered) for all audio: narration, sound effects and music.

You ask for a video in plain language. Claude, acting as production manager, then works through each stage. Each stage is a skill:

1. Finds and scores a topic.
2. Builds a sourced claim ledger.
3. Writes hooks and script variants.
4. Machine-checks the script and gives it a cold "first listen".
5. Storyboards every sentence.
6. Designs the world.
7. Generates the voice and locks timing to it.
8. Builds and animates Blender scenes from JSON plans.
9. Previews and renders.
10. Mixes sound and music, captions, assembles and quality-checks.

It stops for your approval at five checkpoints: **topic**, **script**, **storyboard**, **visual style** (only for a new style or a major change) and **final video**. It never publishes anything.

> **Status (2026-12-12): Phases 1–8 built and tested on this machine; Phase 9 (the Jupiter video) is waiting at its first approval gate.**
>
> **Proven end to end** on a 4-scene demo (with the earlier draft voice and procedural sound, both now switched off): draft narration → measured timeline → headless Blender build from JSON → preview and final EEVEE renders (resumable, recovered from a hard kill) → procedural SFX/music and mix (−14 LUFS) → caption overlay + SRT → 1080×1920 H.264 MP4 → automated QC. 257 unit tests pass.
>
> **Not done yet:**
> - Real ElevenLabs audio. All audio is ElevenLabs by your instruction, and the narration, sound-effect and music tools are built and tested offline. The key now reads the plan (`grant`), models and voices, but no voice is chosen, the grant plan's commercial terms are unverified, and no credits have been spent.
> - MPFB/Mixamo character import. Characters are procedural for now.
> - The Jupiter production itself.
>
> The demo video is a pipeline test, not a deliverable: it uses the non-commercial macOS draft voice, so QC blocks it.

## Requirements

| Tool | Needed for | This machine (2026-12-12) |
|---|---|---|
| macOS on Apple Silicon | everything | M5, 24 GB ✓ |
| [uv](https://docs.astral.sh/uv/) | Python env | 0.12.5 ✓ |
| Python 3.13 (uv-managed) | pipeline CLI, tools | ✓ (matches Blender's bundled Python) |
| Blender 5.x | scenes, animation, rendering | 5.2.2 LTS ✓ |
| Blender MCP extension (Blender Lab) | live inspection by Claude | ✓ |
| FFmpeg + ffprobe | assembly, QC | 9.1 ✓ (no libass/libfreetype, see [Captions](#captions)) |
| yt-dlp | reference metadata and captions | ✓ |
| ElevenLabs account + API key | all audio: narration, sound effects, music (paid plan needed for music and commercial use) | key set; reads work since 2026-12-12 (plan `grant`, 33.01M credits/period); commercial use of the grant plan unverified |
| macOS `say` | not used: narration is always ElevenLabs (the draft tool is disabled) | — |
| MPFB (MakeHuman for Blender) | optional human characters | not installed, ask first |
| Mixamo (free Adobe account, web) | optional rigs and motion clips | manual download |

Run `uv run scripts/pipeline/studio.py doctor` at any time. It only reads, and reports whether an API key is set without showing it.

Step-by-step setup: [docs/installation/setup.md](docs/installation/setup.md).

## Quick start

```bash
uv sync
uv run scripts/pipeline/studio.py doctor
uv run python -m unittest discover -s tests
uv run scripts/pipeline/studio.py validate templates/examples/demo-hammer-feather
```

Then open Claude Code in this folder and ask:

> Make a 40-second vertical Short: what happens if you fall into Jupiter?

## CLI

```bash
uv run scripts/pipeline/studio.py new <slug> --title "…" --duration 40 --aspect vertical --request "…" [--monetized]
uv run scripts/pipeline/studio.py status <slug>           # stages (Pending/Running/Completed/Failed/Requires approval), gates, stale outputs
uv run scripts/pipeline/studio.py next <slug>             # runnable stages, gates awaiting you, blockers
uv run scripts/pipeline/studio.py validate <slug> [--stage NAME]   # schemas + cross-document checks
uv run scripts/pipeline/studio.py validate-file <file> --schema <name>
uv run scripts/pipeline/studio.py stage <slug> <stage> start|done|fail|reset [--note …]
uv run scripts/pipeline/studio.py approve <slug> topic|script|storyboard|style|final --note "…"
uv run scripts/pipeline/studio.py request-changes <slug> <gate> --note "…"
uv run scripts/pipeline/studio.py report <slug> [--json] [--full]  # time, attempts and billed costs per stage
uv run scripts/pipeline/studio.py script-stats <slug>     # words, per-segment spoken estimate, readability (read-only)
uv run scripts/pipeline/studio.py qc <slug> [--preview]   # automated video QC → qc/qc_report.json + .md
uv run scripts/pipeline/studio.py resume <slug>           # diagnose interrupted work, print recovery commands (changes nothing)
uv run scripts/pipeline/studio.py deliver <slug>          # copy approved deliverables to output/final/<slug>/ (never uploads)
uv run scripts/pipeline/studio.py log <slug> "message"
```

Domain tools have their own CLIs and READMEs:

| Folder | Tools |
|---|---|
| `scripts/research/` | reference fetch (yt-dlp), transcript metrics, topic backlog, claim ledger, analytics import |
| `scripts/qc/` | script checker, first-listen packet, video QC checks |
| `scripts/storyboard/` | storyboard markdown, contact-sheet grid, style sheet |
| `scripts/blender/` | headless scene build from the JSON plans, scene inspection, blocking renders |
| `scripts/audio/` | ElevenLabs narration, sound effects and music (all dry run by default), voice listing, timeline, mix (the macOS draft voice and procedural synth are disabled) |
| `scripts/plans/` | re-time plans after the narration timing changes |
| `scripts/rendering/` | resumable per-scene render runner, frame checks, benchmarks |
| `scripts/captions/` | caption builder, Blender caption overlay |
| `scripts/editing/` | FFmpeg assembly, contact sheets |

## How it works

```
brief → topic ⛔ → research → story (+hooks) → script → script_qc + first_listen → ⛔ script
→ storyboard ⛔ → style ⛔* → narration (timing lock) → characters · environments
→ shots · animation · vfx · lighting → scene_build → preview → preview_review → render
→ sound · music · captions → assembly → qc → final ⛔ → output/final/<slug>/
```

- **Story quality comes before spending.** The topic, facts, hook, script, first listen and storyboard are settled before any ElevenLabs credits or render hours are spent.
- **Every stage writes JSON** validated against `schemas/`. `.blend` files, frames, audio and videos are build artefacts that can be regenerated from the plans.
- **Narration comes before animation.** Measured audio timing (`plans/timeline.json`) drives cuts, actions, VFX, sound and captions. Nothing is stretched afterwards.
- **Approvals are bound to content.** An approval stores the artifact's sha256, so editing the artifact voids it. Downstream stages are flagged stale from recorded input hashes.
- **Gates have preconditions.** The script gate needs a passing script check and first listen. The final gate needs a passing QC report.
- **Recovery is built in.** Stage state lives in `project.json`, renders resume frame by frame, and failures are logged with what to re-run.

### Skills (`.claude/skills/`, 25)

| Group | Skills |
|---|---|
| Research | viral-topic-researcher · reference-video-analyst · fact-checking-researcher · analytics-improvement-director |
| Story | story-director · hook-architect · script-writer · script-quality-checker · first-listen-reviewer |
| Visual design | storyboard-director · visual-style-director · character-designer · environment-designer |
| 3D production | blender-technical-artist · cinematography-director · animation-director · visual-effects-artist · lighting-rendering |
| Audio | elevenlabs-voice-director · sound-designer · music-director |
| Finishing | caption-designer · video-editor · quality-control-director |
| Orchestration | production-manager |

### Subagents (`.claude/agents/`)

| Agent | Why it runs in its own context |
|---|---|
| first-listen-listener | hears the script cold, without research or story notes |
| fact-checker | re-verifies claims from sources without the writer's reasoning |
| script-critic | scores script variants without the writer's attachment |
| reference-analyst | analyses one reference video per agent, in parallel |
| visual-qc-reviewer | reviews frames and contact sheets against the storyboard with fresh eyes |

### Hooks and rules

`.claude/settings.json` registers two hooks:
- **After every Write/Edit**, the JSON file is validated against its schema, and errors go straight back to Claude.
- **Before Read/Edit/Write/Grep/Bash**, any access to `.env` files, expansion of credential variables or dump of the environment is refused.

`.claude/rules/` holds the standing rules: originality, facts and sources, secrets/costs/installs, licensing, approvals and honesty, plus path-scoped rules for JSON data, Blender Python and media tooling.

### Folder map

```
CLAUDE.md, README.md        project instructions / this file
.claude/                    skills/ agents/ rules/ settings.json
config/                     pipeline graph, studio defaults, house style, render presets, voices, audio targets, script rules
schemas/                    JSON Schemas for every stage document and library entry
templates/                  stages/ (skeletons) · library/ (studio-level docs) · examples/demo-hammer-feather/
research/                   studio-level reference analyses, transcripts, topic backlog, source library
analytics/                  manual YouTube Studio imports per published video
assets/                     characters/ environments/ objects/ animations/ textures/ sounds/ music/ fonts/ + registry.json
projects/<slug>/            one folder per production
scripts/                    pipeline/ research/ qc/ captions/ blender/ audio/ rendering/ editing/
docs/                       architecture/ decisions/ workflows/ installation/
output/                     previews/ final/ reports/
tests/                      unittest suite
```

## Visual identity

[`config/house-style.md`](config/house-style.md) defines the look:
- **Diorama Realism** with the Ember Orange / Deep Teal palette.
- **Theo**, the studio's original protagonist.
- **Signature devices:** Cutaway Plane, Scale Ladder, Ghost Trail, Time Ticker and Measure Line.

It is deliberately original. The studio works in a popular genre but does not copy any channel's characters, branding, scripts or style. The brand name stays "WORKING TITLE" until you choose one in `config/studio.json`.

## Captions

This machine's FFmpeg has no `libass`/`libfreetype`, so FFmpeg cannot draw text. Captions are instead:
- built from the narration alignment (`scripts/captions/`),
- rendered as a transparent overlay in house typography and composited with FFmpeg's `overlay` filter,
- shipped with an `.srt` sidecar and a soft `mov_text` track.

See [decisions/0007](docs/decisions/0007-captions-without-libass.md).

## Costs, licences, publishing

- **ElevenLabs** is the only planned paid service, used for all audio (narration, sound effects, music). Credits are estimated and approved before every billed run, and each billed call is logged to `projects/<slug>/logs/costs.jsonl`.
- **No paid AI video generation.** This includes credit-metered MCP generators, unless you ask for a specific use.
- **Licences are registered before use.** Every third-party file goes into `assets/registry.json` first. Monetized projects need `commercial_use: "allowed"` on every asset, voice and plan.
- **Nothing is uploaded or published.** Delivery ends at `output/final/<slug>/`.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Machine inspection & architecture ([assessment](docs/architecture/technical-assessment.md), [plan](docs/architecture/overview.md)) | ✅ done |
| 2 | Claude Code foundation: rules, 25 skills, 5 agents, hooks, pipeline v2, schemas, CLI, tests | ✅ done |
| 3 | Research & storytelling: reference analysis on real Shorts, topic shortlist, ledger, script checks | ✅ tooling; 3 Shorts analysed, Jupiter shortlist made. Ledger + script wait for the topic gate |
| 4 | Storyboard & visual design: boards, style sheets, contact sheets | ✅ done |
| 5 | Blender automation: build framework, cameras, environments, characters, animation, VFX, lighting, resumable renders | ✅ done (procedural characters; MPFB/Mixamo import not built) |
| 6 | ElevenLabs & sound: TTS with timestamps, ElevenLabs SFX and music, timeline lock, cost tracking, mixing | ◐ tooling tested offline; live ElevenLabs runs wait for key scopes, a voice and cost approval |
| 7 | Video editing: FFmpeg assembly, transitions, caption overlay, exports | ✅ done |
| 8 | Quality control: automated checks, preview review, resume, delivery, time/cost report | ✅ done |
| 9 | First complete video: "What Happens If You Fall Into Jupiter?" (30–45 s) | ⏸ on hold at your request; parked at the topic gate |
