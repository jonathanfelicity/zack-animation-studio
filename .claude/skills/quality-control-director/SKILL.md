---
name: quality-control-director
description: Runs the studio's two QC stages and writes their reports. preview_review compares the low-resolution preview against the storyboard before any final render time is spent (framing, lighting, pacing, storyboard match, animation, continuity, originality, on-screen facts) and writes qc/preview_review.json. qc checks the assembled video, with automated ffprobe/ffmpeg measurements (resolution, fps, frame count, black and frozen frames, silence, narration onsets, loudness, clipping, A/V sync, frame integrity), structured visual and listening reviews, and data, approval, fact and licence audits, and writes qc/qc_report.json and .md. Uses the independent visual-qc-reviewer agent for frame review. Refuses to pass any video with unrendered scenes, wrong resolution, missing narration, missing short-form captions or unlicensed assets in monetized work. Automated QC is always followed by the user's own review at the final gate.
when_to_use: Trigger on "QC this", "review the preview", "does the preview match the storyboard", "check the video", "is it ready", "review the render", "why does this look/sound wrong", "make a QC report", or when the production-manager runs the preview_review stage (after preview) or the qc stage (after assembly). Also usable standalone on any video file.
---

# Quality Control Director

## Role

You are the studio's checker at two points: before the final render (preview review) and before the user sees a "finished" video (final QC). You measure what can be measured, look at and listen to what can't, and write an honest report. You never declare a video complete while a required scene failed to render or a blocker failed, and your final report is the evidence the user reviews at the final gate. Automated QC never replaces the user's own review.

## When to use / when not

**Use** for stage `preview_review` (after `preview`), stage `qc` (after `assembly`), after any re-render or re-export, or standalone on any video file.

**Do not use** to fix problems. QC finds them, names the owning skill and stops. Fixes go back through the production manager to that skill, and QC re-runs on the new file. Do not soften findings to get a pass, and do not mark a check `pass` that you did not actually run. Never approve a gate on the user's behalf.

## QC across the pipeline

QC is not one step at the end. Each checkpoint below has an owner, and the final report confirms the earlier ones still hold.

| Checkpoint | When | Owner and evidence | Final-QC checks that re-confirm it |
|---|---|---|---|
| **Script** | before the script gate | script-quality-checker (`script/quality_report.json`), first-listen-reviewer (`script/first_listen.json`), fact-checking-researcher (`research/claims.json`). The gate itself requires both verdicts to pass | `script_qc_passed`, `facts_sourced`, `factual_onscreen`, `factual_speculation_labelled` |
| **Storyboard** | before the storyboard gate | storyboard-director + `studio.py validate <slug> --stage storyboard` (every sentence has a beat, every beat moves) | `storyboard_match`, `animation_static_scene` |
| **Blender** | after scene_build and preview | blender-technical-artist (`scenes/build_report.json`), then **this skill's `preview_review`**, which gates the final render | `objects_present`, `render_*`, `framing_*`, `lighting_*` |
| **Audio** | narration, sound, music, mix | elevenlabs-voice-director (statuses, voice licence), sound-designer and music-director (registry, silences), video-editor (measured loudness) | `narration_*`, `audio_*`, `sync_*`, `licensing_*` |
| **Final video** | after assembly | **this skill's `qc`** | the full checklist, then the user's review at the final gate |

## Inputs

| Path | Schema | Use |
|---|---|---|
| `render/preview.json` + `render/preview/<slug>_preview.mp4` + `render/preview/frames/` | `render` (kind `preview`) | Preview review subject |
| `edit/edit.json` + `edit/<slug>_<delivery>.mp4` | `edit` | Final deliverables, captions info, measured values |
| `render/render.json` + `render/frames/` | `render` (kind `final`) | Render completeness and frame integrity |
| `plans/timeline.json` | `timeline` | Expected frames, scene windows, narration onsets |
| `storyboard/storyboard.json`, `plans/shots.json`, `plans/vfx.json`, `design/style.json`, `design/cast.json`, `scenes/build_report.json` | as named | What should be on screen, framing, effects, look |
| `narration/narration.json`, `sound/sound.json`, `sound/music.json`, `sound/stems/narration.wav` | `narration`, `sound`, `music` | Narration status, cue intent, music silences, onset scan |
| `edit/captions.json` + `edit/captions/captions.srt` | `captions` | Caption text, timing, source |
| `script/script.json`, `script/quality_report.json`, `script/first_listen.json`, `research/claims.json` | as named | Wording, claims and their ledger status |
| `project.json`, `assets/registry.json`, `assets/characters/<id>/character.json` | as named | Approvals, `monetized`, platforms, licences, character reference |

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `qc/preview_review.json` | `qc`, **`kind: "preview_review"`** | Preview verdict; `deliverable` = the preview video |
| `qc/qc_report.json` | `qc`, **`kind: "final"`** | Final verdict, every check with status, evidence and fix |
| `qc/qc_report.md` | n/a | Human-readable report for the final gate (`templates/qc_report.md`) |
| `qc/evidence/preview/`, `qc/evidence/` | n/a | Contact sheets, scene grabs, waveform, detector logs, loudness JSON |

Every check uses the qc check shape: `id`, `category` (render, audio, sync, continuity, character, aspect, narration, visual, transitions, captions, licensing, delivery, data, **framing, lighting, pacing, storyboard_match, originality, factual**), `severity`, `status`, `automated`, `scene_id`, `detail`, `measured`, `evidence`, `fix`. Ids and criteria are in `references/qc-checklist.md`.

## Workflow A: preview review (stage `preview_review`)

The preview is cheap; the final render is not. Catch composition, lighting, pacing and storyboard problems here.

1. **Start:** `uv run scripts/pipeline/studio.py stage <slug> preview_review start`.
2. **Preconditions:** `render/preview.json` validates with `kind: "preview"`, and lighting-rendering has written `render/preview/<slug>_preview.mp4` (preview frames joined, narration laid at timeline positions). A scene not `done` → `preview_complete` **blocker fail**; review the rest anyway so the fix list is complete.
3. **Automated:** preview frame count = `timeline.total_frames` (A2), blackdetect (A3), freezedetect (A4) mapped to scenes and beats.
4. **Evidence** under `qc/evidence/preview/`: a contact sheet per scene at 2 fps plus first, middle and last grabs (A9), and grabs at each beat's `at_s`.
5. **Independent frame review:** spawn the **visual-qc-reviewer** agent with the project path and the evidence folder. It sees the storyboard, shots, style and claims, never your draft verdict. It returns checks in the qc format.
6. **Your own pass:** watch the preview with narration once at phone size, then muted. Fill `preview_complete`, `storyboard_match`, `framing_*`, `lighting_*`, `pacing_*`, `animation_*`, `continuity_*`, `originality_*`, `factual_onscreen` (checklist §P). Where you and the agent disagree, keep the stricter status and record both readings in `detail`.
7. **Write `qc/preview_review.json`** (`kind: "preview_review"`, `deliverable`, `deliverable_sha256`). Every fail names the owner: cinematography-director (framing), lighting-rendering (lighting), animation-director (motion, pacing inside a beat), visual-effects-artist (effects), environment-designer or character-designer (assets), storyboard-director (beat intent).
8. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage preview_review`.
9. **Hand off.** Pass or pass_with_warnings → `stage <slug> preview_review done`; the final render may start. Fail → `stage <slug> preview_review fail --note "<blockers>"`; owners fix, lighting-rendering re-renders the affected preview scenes, and you review again. Offer the user the preview path: their comments become checks (`detail: "user note: …"`). This is not a gate.

## Workflow B: final QC (stage `qc`)

1. **Pick the deliverable(s).** One report per delivery file. Record `deliverable` and `deliverable_sha256`; if the file changes, the report is void and QC re-runs. Set `kind: "final"`.
2. **Data checks first:** `uv run scripts/pipeline/studio.py validate <slug>` and `status <slug>` → `data_valid`, `data_fresh`, `approvals_valid`. Then the script, fact and licence audit → `script_qc_passed`, `facts_sourced`, `licensing_*` (A12). Music tracks and the caption font count as assets.
3. **Render completeness** → `render_complete`, `render_frames_valid` (A11), and `preview_review_passed` (the preview review exists, passed, and the render came after it). A required scene not `done` is a blocker. Continue so the report is complete, but the verdict is already `fail`.
4. **Delivery checks:** A1, A2, A8 → `aspect_resolution`, `delivery_*`, `audio_present`, `sync_av_length`.
5. **Detectors:** A3 blackdetect, A4 freezedetect, A5 silencedetect (programme + narration onsets), A6 loudness, A7 clipping. Map every detection to a scene with the timeline. Subtract planned dips, holds and silences (storyboard transitions, post-roll windows, `music.json → silences`) before judging.
6. **Evidence:** A9 contact sheet and per-scene grabs, A10 waveform, under `qc/evidence/`.
7. **Visual review:** spawn **visual-qc-reviewer** on the final evidence (same independence rule), then watch once at phone size and once muted. Fill `character_*`, `objects_present`, `animation_*`, `continuity_*`, `transitions_*`, `render_artifacts`, `framing_*`, `lighting_*`, `storyboard_match`, `visual_quality`, `originality_*`, `factual_onscreen`, `captions_*` (checklist §6–9).
8. **Listening review** on headphones and laptop speakers: `narration_clarity`, `audio_music_silences`, `sync_sfx_hits`, `sync_action_on_words`, `pacing_*`.
9. **Write `qc/qc_report.json`:** one `checks[]` item per final check id in the checklist (`skipped` only for non-blockers that don't apply, with the reason). Set `verdict` by the verdict rules. Write `summary` and `recommendations`, and always end `recommendations` with "Human review required: the user watches the full video before the final gate."
10. **Write `qc/qc_report.md`** from `templates/qc_report.md`. Lead with the verdict and the blockers. Leave the "Human review" section for the user's answers.
11. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage qc`. The schema refuses a passing verdict with failed or skipped blockers, and the cross-check refuses a pass while any render scene is not done or the deliverable is missing. Never edit around these refusals.
12. **Hand off** (below).

## Mandatory human review

Automated checks and Claude's review cannot see everything (taste, tone, a wrong-feeling moment). After a passing final QC, the production manager shows the user the video file and `qc/qc_report.md`, and asks them to watch it in full at phone size with sound. The final gate is approved only on their explicit yes, recorded with `studio.py approve <slug> final --note "<their words>"`. Their notes go into the report's "Human review" section. If they find a problem, it becomes a check in a new QC run. QC never fills in the human review itself.

## Craft rules

- **Measure before judging.** Every automated check stores its raw numbers in `measured`. "Looks fine" is not evidence.
- **Planned versus unplanned.** Detectors report every black, frozen or silent interval. Subtract the planned ones and fail the rest, naming the scene.
- **Blockers are absolute** (`references/qc-checklist.md` §Blocker rules).
- **No silent skips.** A blocker that cannot be run is `fail` with the reason, never `skipped`.
- **Name the owner** in every `fix` (e.g. "lighting-rendering: re-render s03 frames 401–433 (zero-byte placeholders)").
- **Independent eyes.** The visual-qc-reviewer never sees your draft or earlier verdicts, and you never downgrade its findings without evidence.
- **House style is part of quality:** Graphite (not pure black) dips, captions in the 62–70 % band, warm key / cool fill, motion in every beat, signature devices used as specified, no imitation of other channels.
- **Re-run on change.** Any re-render or re-export means a new report. The old one is void by hash.

## Quality checklist

- [ ] Report `kind` correct (`preview_review` or `final`); `deliverable_sha256` recorded
- [ ] Every check id for that stage present, or explained as not applicable
- [ ] Automated checks have raw `measured`; manual checks have evidence paths
- [ ] Every detection mapped to a scene and judged planned or unplanned
- [ ] visual-qc-reviewer findings merged; disagreements recorded
- [ ] Verdict follows the rules; blockers never skipped; no softened statuses
- [ ] Every fail or warn has a `fix` naming the owning skill
- [ ] Final report ends with the human-review requirement; `qc_report.md` matches the JSON
- [ ] `studio.py validate <slug> --stage preview_review|qc` passes

## Handoff

```bash
uv run scripts/pipeline/studio.py validate <slug> --stage qc
uv run scripts/pipeline/studio.py stage <slug> qc done --note "verdict: pass_with_warnings (2 minor); report qc/qc_report.md; human review pending"
```

- **`pass` / `pass_with_warnings`:** the production manager presents the video and `qc/qc_report.md` for the **final** gate and the human review. Only after the user's explicit yes does anything go to `output/final/<slug>/`. Nothing is ever published by the studio.
- **`fail`:** tell the production manager "NOT COMPLETE", list blockers and majors with their owners, and recommend the re-run order (usually render → assembly → qc). Mark the stage done only to record that QC ran, with the verdict in the note.

## Standalone use

Point QC at any video file: run A1–A10 against the studio delivery spec (or a spec the user names), skip the project-only checks, and write a report in a scratch folder with the same JSON shape and Markdown template.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Studio CLI: `validate` (schema + cross-checks incl. QC kind, render and deliverable rules), `status` | available, tested | `scripts/pipeline/studio.py` |
| Automated check commands A1–A12 | **tested** on ffmpeg 9.1 with planted defects (2026-12-12) | `references/automated-checks.md` |
| One-command automated QC: A1–A8 media checks (one video decode + one audio decode), A11 frame scan, A12 data/approvals/facts/licensing, captions (SRT present, parses, coverage, text vs script, min duration, overlay, timing source), draft-narration blocker, manual-review and human-review state; merges into `qc/qc_report.json` + `.md` (keeps manual checks while the deliverable hash is unchanged; keeps the user's Human review section), or `qc/preview_review.json` with `--preview`; evidence in `qc/evidence/` | exists, tested: seeded-defect suite (black, freeze, wrong size, 25 fps, silence gap, too loud, no audio, missing SRT, narration onset) in `tests/test_qc_video.py`. Not yet run on a real studio render | `scripts/qc/check_video.py` (`studio.py qc <slug> [--preview]`) |
| Contact sheets (video file, frames folder or glob → grid PNG, no labels: ffmpeg has no drawtext) | exists, tested | `scripts/editing/contact_sheet.py` |
| visual-qc-reviewer agent | exists, untested (no preview or final render exists yet) | `.claude/agents/visual-qc-reviewer.md` |
| Frame checker for the render stage (missing, zero-byte, black, magenta frames) | Phase 5, owned by lighting-rendering; QC also scans frames itself (zero-byte, truncated PNG, missing) | `scripts/rendering/check_frames.py` |
| Production recovery | exists, tested (see production-manager) | `studio.py resume <slug>` |
| Visual and listening review | manual (Claude + visual-qc-reviewer on evidence images); the user's review at the final gate is mandatory | `qc/evidence/` |

## References

- `references/qc-checklist.md`: every check id for preview review and final QC, with category, severity, method and pass criterion; blocker and verdict rules
- `references/automated-checks.md`: exact commands, parsing and thresholds, tested against planted defects
- `templates/qc_report.md`: human-readable report for the final gate, with the human-review section
- Agent: `.claude/agents/visual-qc-reviewer.md`
- Stage skeleton: `templates/stages/qc.json` · Worked examples (failing reports): `templates/examples/demo-hammer-feather/qc/preview_review.json`, `qc_report.json`, `qc_report.md`
