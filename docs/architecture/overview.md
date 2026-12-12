# Architecture and Implementation Plan

## 1. Principles

1. **One coherent 3D world per video.** The pipeline plans a single continuous space with a camera journey through it, not a stack of unrelated renders.
2. **Story quality gates come before spending.** Topic, facts, hook, script, first-listen and storyboard are settled before any narration credits or render hours are spent.
3. **JSON plans are the source of truth.** Every stage writes a schema-validated document. `.blend` files, frames, audio and videos are build artefacts regenerated from the plans.
4. **Measured timing drives everything.** Narration is generated after the script and storyboard are approved. Its character-level alignment becomes the timing lock (`plans/timeline.json`) for camera cuts, actions, sound and captions.
5. **Human approval at creative checkpoints only:** topic, script, storyboard, visual style (new or major change) and final video. Routine technical work runs automatically.
6. **Local-first, free by default.** The only unavoidable spend is ElevenLabs characters, always estimated before use.
7. **Honest tooling.** Each skill states what is implemented and tested. Nothing is presented as working before it has run on this machine.

## 2. Layers

```
┌───────────────────────────────────────────────────────────────────────────┐
│ Claude Code                                                               │
│  CLAUDE.md (core rules) · .claude/rules/ (scoped rules)                   │
│  .claude/skills/ (25 craft workflows) · .claude/agents/ (independent      │
│  reviewers/researchers) · .claude/settings.json (hooks: validate JSON on  │
│  write, block secret reads) · MCP (Blender Lab MCP for live inspection)   │
├───────────────────────────────────────────────────────────────────────────┤
│ Pipeline CLI  scripts/pipeline/studio.py                                  │
│  project state machine · stage graph (config/pipeline.json) · gates with  │
│  artifact hashes · schema + cross-document validation · logs · doctor     │
├───────────────────────────────────────────────────────────────────────────┤
│ Domain tools (Python, run by uv or by Blender's Python)                   │
│  scripts/research · scripts/blender · scripts/audio · scripts/rendering   │
│  scripts/editing · scripts/captions · scripts/qc                          │
├───────────────────────────────────────────────────────────────────────────┤
│ Engines   Blender 5.2 (headless + MCP) · FFmpeg 9.1 · ElevenLabs API      │
│           yt-dlp (public reference metadata/captions)                     │
├───────────────────────────────────────────────────────────────────────────┤
│ Data   config/*.json · schemas/*.schema.json · research/ · assets/ +      │
│        registry.json · projects/<slug>/ · analytics/ · output/            │
└───────────────────────────────────────────────────────────────────────────┘
```

## 3. Production pipeline (v2)

```
brief → topic ⛔ → research (claim ledger) → story (+hooks) → script → script_qc ┐
                                                                     first_listen ┴→ ⛔ script
→ storyboard ⛔ → style ⛔* → narration (timing lock) ─┬→ shots ──────┐
                 characters ───────────────────────────┼→ animation ──┤
                 environments ─────────────────────────┼→ vfx ────────┼→ scene_build → preview → preview_review → render ─┐
                                                       └→ lighting ───┘                                                    │
                                     sound · music · captions ─────────────────────────────────────────────────────────────┴→ assembly → qc → final ⛔
```
⛔ = human approval. ⛔* = the style gate applies only when the project introduces a new style or a major change. Otherwise it is recorded as not required.

| # | Stage | Skill | Output |
|---|---|---|---|
| 0 | brief | production-manager | project.json |
| 1 | topic | viral-topic-researcher | research/topic.json ⛔ topic |
| 2 | research | fact-checking-researcher | research/claims.json, research/report.md |
| 3 | story | story-director (+ hook-architect) | story/story.json, story/hooks.json, story.md |
| 4 | script | script-writer | script/script.json (+ script/variants/) |
| 5 | script_qc | script-quality-checker | script/quality_report.json |
| 6 | first_listen | first-listen-reviewer | script/first_listen.json ⛔ script |
| 7 | storyboard | storyboard-director | storyboard/storyboard.json, .md ⛔ storyboard |
| 8 | style | visual-style-director | design/style.json ⛔* style |
| 9 | narration | elevenlabs-voice-director | narration/narration.json, plans/timeline.json |
| 10 | characters | character-designer | design/cast.json |
| 11 | environments | environment-designer | design/environments.json |
| 12 | shots | cinematography-director | plans/shots.json |
| 13 | animation | animation-director | plans/animation.json |
| 14 | vfx | visual-effects-artist | plans/vfx.json |
| 15 | lighting | lighting-rendering | plans/lighting.json |
| 16 | scene_build | blender-technical-artist | scenes/*.blend, scenes/build_report.json |
| 17 | preview | lighting-rendering | render/preview.json (low-res) |
| 18 | preview_review | quality-control-director | qc/preview_review.json |
| 19 | sound | sound-designer | sound/sound.json |
| 20 | music | music-director | sound/music.json |
| 21 | render | lighting-rendering | render/render.json |
| 22 | captions | caption-designer | edit/captions.json + SRT |
| 23 | assembly | video-editor | edit/edit.json + MP4 |
| 24 | qc | quality-control-director | qc/qc_report.json + .md ⛔ final |
| 25 | final | production-manager | output/final/<slug>/ |

Post-publication (studio level, not a stage): **analytics-improvement-director** imports YouTube Studio exports into `analytics/` and feeds recommendations back into the topic and hook skills. **reference-video-analyst** maintains `research/analyses/`.

**Why narration is not at the end** (your brief listed it at stage 8): the brief also requires narration alignment to drive camera changes, character actions, captions and transitions. That is only possible if the audio exists before animation. The script is human-approved by then, so the credits are not wasted on drafts. See [decisions/0002](../decisions/0002-narration-before-animation.md).

## 4. Skills (25)

| Group | Skills |
|---|---|
| Research | viral-topic-researcher · reference-video-analyst · fact-checking-researcher · analytics-improvement-director |
| Story | story-director · hook-architect · script-writer · script-quality-checker · first-listen-reviewer |
| Visual design | storyboard-director · visual-style-director · character-designer · environment-designer |
| 3D production | blender-technical-artist · cinematography-director · animation-director · visual-effects-artist · lighting-rendering |
| Audio | elevenlabs-voice-director · sound-designer · music-director |
| Finishing | caption-designer · video-editor · quality-control-director |
| Orchestration | production-manager |

`lighting-rendering` is one more than the 24 suggested. Lighting and resumable rendering on a 24 GB Apple Silicon machine is a specialty that does not fit cleanly inside the Blender technical artist (see [decisions/0005](../decisions/0005-skill-set.md)).

## 5. Subagents (`.claude/agents/`)
Used only where an independent context improves the result:

| Agent | Why independent |
|---|---|
| first-listen-listener | Hears the script cold, with no access to research or story notes, so it cannot "fill in" what the writer meant |
| fact-checker | Re-verifies claims from sources without seeing the writer's reasoning |
| script-critic | Scores script variants without the writer's attachment |
| reference-analyst | Analyses one reference video per agent, in parallel, keeping transcripts out of the main context |
| visual-qc-reviewer | Reviews frames and contact sheets against the storyboard with fresh eyes |

## 6. Hooks (deterministic automation)
- **PostToolUse on Write/Edit** (`scripts/pipeline/hooks/validate_on_write.py`): any edited JSON under `projects/`, `templates/`, `research/`, `analytics/` or `assets/` is validated against its schema. Errors are returned to Claude immediately. Cross-document checks stay in `studio.py validate`.
- **PreToolUse on Read/Edit/Write/Grep/Bash/NotebookEdit** (`scripts/pipeline/hooks/guard_env.py`): touching `.env` files, expanding credential-named variables (`$…_API_KEY`, `$…_TOKEN`, `$…_SECRET`) and dumping the environment (`env`, `printenv`, `export -p`, `set`) are refused.
- Both are covered by `tests/test_hooks.py`.

## 7. Folder layout

```
CLAUDE.md, README.md, .env.example, .gitignore, pyproject.toml
.claude/  skills/ agents/ rules/ settings.json
config/   pipeline.json studio.json house-style.md render_presets.json voices.json audio.json
schemas/  one JSON Schema per document type
docs/     architecture/ workflows/ installation/ decisions/
research/ references/ transcripts/ analyses/ topic-backlog/ source-library/
analytics/ published-video performance records (manual YouTube Studio imports)
assets/   characters/ environments/ objects/ animations/ textures/ sounds/ music/ fonts/ registry.json
templates/ stages/ (skeletons) examples/ (validated sample production)
scripts/  pipeline/ research/ blender/ audio/ rendering/ editing/ captions/ qc/
projects/<slug>/ per-video: research, claims, script, reviews, storyboard, design, plans, scenes, narration, sound, render, edit, qc, logs
output/   previews/ final/ reports/
tests/
```
Differences from the suggested layout, with reasons, are in [decisions/0003](../decisions/0003-config-format-and-layout.md). Config stays JSON because neither Python here has PyYAML. Domain code lives under `scripts/<domain>/` (entry point + library side by side), because Blender's Python imports it by path.

## 8. Implementation plan

| Phase | Scope | Exit test |
|---|---|---|
| **1 Machine inspection & architecture** | Technical assessment, this document, decision records | Docs reviewed; `doctor` passes the core checks ✅ |
| **2 Claude Code foundation** | CLAUDE.md + rules, 25 skills, 5 subagents, hooks, configs, pipeline v2, 32 schemas, studio CLI v2, example production, tests | Unit tests green; hooks fire; example validates with 0 errors |
| **3 Research & storytelling** | yt-dlp reference fetcher + transcript metrics, reference analysis workflow, topic backlog + duplicate check, claim ledger checks, automated script checker, first-listen protocol, `script-stats` | Analyse 3 real reference Shorts; produce a topic shortlist, claim ledger and script that pass the checkers |
| **4 Storyboard & visual design** | `render-md` boards, style sheets, character/environment specs, blocking-render contact sheets | A storyboard contact sheet rendered from a real plan |
| **5 Blender automation** | Build framework (passes), camera rig library, materials, procedural environments, characters (MPFB/Mixamo import), animation recipes, VFX recipes, lighting presets, resumable render runner, MCP inspection | One scene built and previewed headless from JSON with zero manual steps |
| **6 ElevenLabs & sound** | TTS client with timestamps, voice listing, cost tracking, timeline lock, SFX/music placement, mixing | Real narration for a test script; timeline generated; mix within loudness spec |
| **7 Video editing** | FFmpeg assembly, transitions, captions overlay + SRT, exports, previews | A 1080×1920 H.264 MP4 assembled from real renders |
| **8 Quality control** | Automated ffprobe/ffmpeg checks, preview review, final validation, `resume`, `deliver`, cost/time report | QC catches seeded defects; resume recovers a killed render |
| **9 First complete video** | "What happens if you fall into Jupiter?", 30–45 s, every stage end to end | Final MP4 + research, ledger, script review, storyboard, .blend, narration, sound, QC, time and cost report |

Every phase ends with tests run on this machine, documented limitations and a report before the next phase starts.

**Status on 2026-12-12.**

| Phase | Status |
|---|---|
| 1–2 | ✅ done |
| 3 | Tooling ✅. Three real Shorts analysed (captions only) and the Jupiter shortlist made; the claim ledger and script wait for the topic gate. |
| 4 | ✅ Blocking contact sheet rendered from the demo plan. |
| 5 | ✅ All 4 demo scenes built and previewed headless from JSON. Characters are procedural (Theo, the astronaut); MPFB/Mixamo import is not built. |
| 6 | Tooling ✅ (tested offline with a scripted HTTP client). All audio is ElevenLabs: narration, sound effects and music; the macOS `say` voice and procedural synth are disabled by config. The timeline was locked to measured draft audio and the mix hit −14.04 LUFS / −1.79 dBTP before that switch. No billed ElevenLabs call has run yet. Free reads work since 2026-12-12 (plan `grant`, 12 models, 23 voices); no voice is chosen, the grant plan's commercial terms are unverified, and no cost is approved. |
| 7 | ✅ 1080×1920 H.264 MP4 from real EEVEE renders. |
| 8 | ✅ Seeded defects caught; a hard-killed final render was diagnosed and recovered. Final QC and `deliver` block the draft-voice demo. |
| 9 | ⏸ On hold at the user's request (2026-12-12). `projects/jupiter-fall` is parked at the topic gate. |
