# Pipeline Reference (v2)

Source of truth: `config/pipeline.json`. This document explains the reasoning behind the graph and gives planning numbers.

## Stage graph

```
brief → topic ⛔topic → research → story (+hooks) → script ─┬─ script_qc ──┐
                                                            └─ first_listen ┴─ ⛔script
  → storyboard ⛔storyboard → style ⛔style (only if approval_required)
       ├─ narration (timing lock) ─┬─ shots ─────┐
       ├─ characters ──────────────┤  animation ─┤
       └─ environments ────────────┤  vfx ───────┼─ scene_build → preview → preview_review → render ─┐
                                   │  lighting ──┘                                                    │
                                   ├─ sound ─────────────────────────────────────────────────────────┤
                                   ├─ music ─────────────────────────────────────────────────────────┼─ assembly → qc ⛔final → final
                                   └─ captions ──────────────────────────────────────────────────────┘
```

| Stage | Depends on | Gate needed | Owner |
|---|---|---|---|
| topic | brief | | viral-topic-researcher |
| research | topic | topic | fact-checking-researcher |
| story | research | | story-director (+ hook-architect) |
| script | story | | script-writer |
| script_qc | script, research | | script-quality-checker |
| first_listen | script | | first-listen-reviewer |
| storyboard | script_qc, first_listen | script | storyboard-director |
| style | storyboard | storyboard | visual-style-director |
| narration | storyboard | storyboard | elevenlabs-voice-director |
| characters, environments | storyboard, style | storyboard, style | character-designer, environment-designer |
| shots | storyboard, narration, environments | | cinematography-director |
| animation | storyboard, narration, characters | | animation-director |
| vfx | storyboard, narration, environments | | visual-effects-artist |
| lighting | storyboard, environments, style | | lighting-rendering |
| scene_build | characters, environments, shots, animation, vfx, lighting | | blender-technical-artist |
| preview | scene_build | | lighting-rendering |
| preview_review | preview | | quality-control-director |
| sound, music | storyboard, narration | | sound-designer, music-director |
| captions | narration, style | | caption-designer |
| render | preview_review | | lighting-rendering |
| assembly | render, narration, sound, music, captions | | video-editor |
| qc | assembly | | quality-control-director |
| final | qc | final | production-manager |

### Why the script gate needs two automated passes first
`script_qc` measures the script (length, banned phrases, unhedged claims, numbers a voice will misread). `first_listen` checks whether a listener who hears it once understands it. The script gate refuses approval unless both reports pass **and** were made for the current `script.json` (their `script_hash` must match). A rewrite therefore always repeats both checks.

### Why narration comes before animation
Animation, cameras, VFX, captions and sound cues are timed to the narration. Measured audio is the only reliable clock, because TTS speed varies with voice, punctuation and model. `plans/timeline.json` is built from the measured durations plus pre/post roll, and every later plan uses scene-local seconds inside those lengths. Animating to estimates and then time-stretching audio produces drift and unnatural speech.

### Why there is a preview render
A low-resolution preview (EEVEE, 50%) costs minutes and catches framing, readability and storyboard drift before hours of final rendering. `preview_review` must pass before `render` can start.

### Why the JSON plans come before the Blender build
Every craft skill writes a plan, and the build turns all of them into a scene in one deterministic pass. The result is reproducible (delete `.blend` files and rebuild), reviewable (plans diff), and recoverable (a crash loses build time, never decisions).

## Planning numbers

### Scene counts and lengths
| Target | Scenes | Typical scene | Words (≈155 wpm) |
|---|---|---|---|
| 20–30 s | 3–5 | 4–7 s | 50–80 |
| 30–45 s | 4–7 | 4–8 s | 80–115 |
| 60 s | 7–10 | 5–8 s | 145–160 |

Longer formats (up to 900 s) are allowed by the schema but outside the Shorts focus. Plan them at 6–12 s per scene.

### Render budget (planning assumptions; replace with measured `avg_frame_s` after Phase 5)
Frames = seconds × 30. A 40 s short is 1,200 frames.

| Preset | Assumed time per 1080×1920 frame on M5 | 40 s short |
|---|---|---|
| workbench_layout (50%) | < 0.2 s | < 4 min |
| eevee_preview (50%) | ~0.5–1 s | ~10–20 min |
| eevee_final (100%) | ~2–6 s | ~40 min–2 h |
| cycles_final (100%) | ~20–90 s | many hours, so use per scene only |

### Disk
PNG 1080×1920 8-bit is about 2–5 MB per frame, so 1,200 frames take about 3–6 GB. Delete `render/frames/` only after the final approval.

### ElevenLabs characters
Cost scales with characters sent (about words × 6). A 40 s script is roughly 600–700 characters per full generation. Budget 1.5× for scene retakes. Record actual usage in `logs/costs.jsonl`.

## Approval gates
| Gate | Artifact hashed | Preconditions enforced by `studio.py approve` | Blocks |
|---|---|---|---|
| topic | research/topic.json | topic stage done | research and everything after |
| script | script/script.json | script, script_qc and first_listen cleanly done; both verdicts pass or pass_with_warnings | storyboard and everything after |
| storyboard | storyboard/storyboard.json | storyboard done | style, narration, design |
| style | design/style.json | style done. Not required when `approval_required` is false | characters, environments |
| final | qc/qc_report.json | qc done, verdict pass or pass_with_warnings | final delivery |

## Stage state machine
```
Pending ──start──▶ Running ──done──▶ Completed ──(gate artifact, not yet approved)──▶ Requires approval
   ▲                  │                  │
   └─────reset────────┴──fail──▶ Failed  └─(upstream output changes)─▶ Completed + "stale" flag
```
Internally the statuses are `pending`, `in_progress`, `done`, `failed` and `skipped`. `done` records sha256 hashes of the stage's outputs and of the upstream outputs it consumed, plus `started_at`/`finished_at` for the time report. `status` recomputes staleness on every call, so it can never drift from the files.
