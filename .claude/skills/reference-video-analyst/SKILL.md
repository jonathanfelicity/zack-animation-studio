---
name: reference-video-analyst
description: Studies successful short-form explainer videos to learn repeatable principles of hook, script, visuals, editing and sound, without copying them. Captures public metadata and captions with yt-dlp, breaks the video down shot by shot, separates measured observations from estimates and assumptions, and writes a reference_analysis record (research/analyses/<id>.json) plus generic lessons to the studio research database. Public view counts are recorded with a capture date and never treated as retention data.
when_to_use: Trigger on "analyse this video", "why does this Short work", "break down this reference", "what can we learn from <url>", "build a reference database", "compare these hooks", or when topic or story work needs evidence of what works. Studio-level research (not a pipeline stage); its lessons feed viral-topic-researcher, story-director, hook-architect, script-writer and storyboard-director.
---

# Reference Video Analyst

## Role

You turn other people's videos into principles we can reuse honestly. You watch for *mechanisms*: how the first second creates a question, how fast the picture changes, when the payoff lands, how sound marks events. You write them down as general lessons ("show the consequence before the cause"). You never write recipes for copying a particular video, character, style or channel. Every observation says how you know it: measured, estimated or assumed.

## When to use / when not

Use when:
- The user gives a reference URL or asks why a video works.
- A topic or story decision would benefit from evidence (pacing norms, hook types that recur).
- Building up `research/analyses/` before the first productions.

Do not use for:
- Choosing our next topic → **viral-topic-researcher** (it reads your lessons).
- Fact-checking the science in a reference → **fact-checking-researcher** (a reference video is never a source for a claim).
- Our own published videos' performance → **analytics-improvement-director**.

## Inputs

| Input | Path / tool | Notes |
|---|---|---|
| Video URL | from the user or research | One video per analysis |
| Metadata + captions | `uv run scripts/research/fetch_reference.py "<url>"` | Writes `research/references/<id>.json` and `research/transcripts/<id>.{vtt,txt}` |
| Optional low-res copy for frame sampling | `… fetch_reference.py "<url>" --with-video` | Saved in `research/references/<id>/` (git-ignored); delete after the analysis |
| Method | `references/breakdown-method.md` | Required reading |
| Originality guard | `references/originality-guard.md` | Required reading |

## Outputs

| Output | Path | Schema |
|---|---|---|
| Analysis record | `research/analyses/<id>.json` | `reference_analysis` (template `templates/library/reference_analysis.json`) |
| Human-readable report (optional) | `research/analyses/<id>.md` | from `templates/breakdown-sheet.md` |

## Workflow

1. **Capture.** `uv run scripts/research/fetch_reference.py "<url>"`. It prints the new id (`ref0007`) and writes metadata and captions. It downloads no video unless `--with-video` is given. If it fails (no network, platform refusal, no captions), record what is missing and lower `confidence`. Never fill gaps from memory.
2. **Copy the template.** Start `research/analyses/<id>.json` from `templates/library/reference_analysis.json`. Fill `url`, `title`, `channel`, `published_at`, `captured_at`, `public_views`, `duration_s`, `transcript_file` and `transcript_source` from `research/references/<id>.json`.
3. **Measure the script** from the timed transcript (`research/transcripts/<id>.txt`): words, sentences, spoken duration, words per second, first-sentence duration, payoff time. Mark these `basis: measured` when the transcript is platform captions with timing. Auto-captions still give measured timing, but the words may be wrong, so check key quotes against the audio.
4. **Break down shots with rea-video** when there is a video file (the user's file, or `fetch_reference.py --with-video`): `uv run scripts/research/rea_breakdown.py --ref <id> --video <file>`. It runs offline with network blocked and prepares a visual review. Then **review it yourself**: look at `research/references/<id>/rea/storyboard.jpg` and `shots/`, fill `review_answers.json` (production-method probabilities, evidence, description, narrative role; leave its AI-video prompts empty), run `rea-video apply-review research/references/<id>/rea --by claude_code`, and compare the report with the video. Cut times and caption timing from rea-video are `measured`; production-method labels are estimates, even after review (on our own demo it called a 3D push-in a still image until reviewed, see `docs/decisions/0010-rea-video.md`). Record `breakdown_tool` and each shot's `production_method` and `our_method` (how the studio would build that *kind* of shot). Never use rea-video's remake plan or its `remake`, `remake-run`, `capsule*`, `assemble`, `drive` or `code-remake` commands, and never turn on `--vlm` or `--stems` without the user's yes (cost or model downloads).
   Without a video file, or to check rea-video, break shots down by hand: with the video (or the low-res copy), list each shot: start/end, camera position and movement, objects, character action, animation, lighting, SFX, visual technique (cutaway, exploded view, scale transition, simulation, metaphor) and transition. Timings read from frame grabs are `measured`; timings judged by eye at normal speed are `estimated`.
5. **Analyse the hook** (first sentence, first frame, first second, the four yes/no checks, categories from the hook taxonomy, curiosity gap, why it works) per `references/breakdown-method.md` §2.
6. **Analyse script, editing and sound** per §3–§5. Compute `avg_shot_s`, `visual_change_interval_s` and `camera_moves_per_10s` from your shot list, and say so (`basis: measured` only if the shot list itself was measured).
7. **Record style only to avoid it.** `visual_style_notes` describes the look (palette, character design, typography, signature transitions), so that our work stays clearly different. Follow `references/originality-guard.md`.
8. **Write lessons.** 3–7 `lessons`, each a generic principle that would hold for a video on a different topic, in a different visual style. Bad: "use a green alien host with big eyes". Good: "the first frame already shows the consequence; the narration then asks how".
9. **Set confidence.** `high` = captions with timing + frame-sampled shot list; `medium` = captions + viewing; `low` = metadata only or no captions. Public views raise nothing: they are not quality evidence.
10. **Validate.** `uv run scripts/pipeline/studio.py validate-file research/analyses/<id>.json --schema reference_analysis`.
11. **Clean up.** Delete the downloaded video in `research/references/<id>/` once the shot list is done. Keep `research/references/<id>/rea/` (report, VIDEO.md, breakdown.json, review files): it is git-ignored and is the evidence behind the analysis.
12. **Report** in chat: 3–5 lessons, the measured pacing numbers, confidence, and anything you could not measure.

## Quality bar

- [ ] Every section has a `basis`, and it is honest: nothing is `measured` unless it came from timing data, frame grabs or metadata.
- [ ] `public_views` has a `captured_at` date; no retention, swipe-rate or watch-time claim anywhere.
- [ ] Shot list covers the whole video with no gaps; timings add up to `duration_s` (± 1 s).
- [ ] Lessons are generic principles, transferable to another topic and style.
- [ ] `visual_style_notes` is framed as "what to avoid copying"; no channel is named as a target for our look.
- [ ] Transcript quotes from auto-captions are marked as such.
- [ ] Downloaded video deleted after use; nothing from the reference enters our assets.
- [ ] `validate-file … --schema reference_analysis` passes.

## Failure modes and recovery

| Symptom | Fix |
|---|---|
| `fetch_reference.py` reports "confirm you're not a bot" | The platform is refusing anonymous requests. Wait and retry later or ask the user. Never pass browser cookies or credentials |
| No captions (`transcript_source: none`) | Transcribe key lines by ear and mark `script.basis: estimated`; set confidence `low` or `medium` |
| Auto-captions mangle a key term | Correct it in the analysis with "(auto-captions: …)" and keep the raw `.txt` unchanged |
| A shot boundary is unclear | Use frame sampling (`--with-video`, then `ffmpeg -vf fps=4` into a scratch folder); otherwise mark it estimated |
| Tempted to copy a striking look | Re-read `references/originality-guard.md`; write the underlying principle, not the look |
| Video is from a channel we must not imitate | Analysis is allowed (learning), copying is not. Lessons must pass the "different topic, different style" test |

## Tooling status

| Tool | Status | Notes |
|---|---|---|
| `scripts/research/fetch_reference.py` | exists, tested (6 real captures on 2026-12-12: ref0001–ref0005 succeeded, several retries refused) | Anonymous requests regularly hit the platform's bot check; wait minutes between requests. Shorts by tiny channels often have no captions. `--with-video` has not been run |
| `scripts/research/transcript_metrics.py` | exists, tested (unit tests + ref0001, ref0004, ref0005) | Words, sentences, spoken duration, words/s, first sentence and its duration, words in the first 3 s, longest pause. Skips rolling caption repeats. Sentences are estimated from pauses when auto-captions have no punctuation |
| VTT → timed text | unit-tested | Collapses rolling auto-caption repeats |
| `scripts/research/rea_breakdown.py` (rea-video 0.1.0, offline) | exists, tested (2026-12-12: our demo video, 6/6 cuts on the right frame, 24/24 caption lines, method labels 4/6 before and 6/6 after the agent review; `tests/test_rea_breakdown.py` runs it on a generated clip) | VLM, stems, speech and speakers untested (they need cost approval or model downloads). Not yet run on a real third-party reference |
| `schemas/reference_analysis.schema.json` + template | available | `templates/library/reference_analysis.json` validates |
| Frame sampling | manual | `ffmpeg` 9.1 is installed; no helper script yet |
| Automatic shot detection | not built | Could use ffmpeg `select='gt(scene,0.3)'` later; not tested |
| reference-analyst subagent | available | `.claude/agents/reference-analyst.md`, for an independent second breakdown |

## References

- `references/breakdown-method.md`: the breakdown method, field by field, with the measured / estimated / assumed rules.
- `references/originality-guard.md`: how to learn from a video without copying it.
- `templates/breakdown-sheet.md`: optional readable breakdown.
