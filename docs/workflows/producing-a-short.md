# Producing a Short: what happens and when you are asked

This is the operator's view of one production. The production-manager skill drives it, and its `references/` folder holds the machine detail (stage table, recovery, delivery).

## 0. Ask

> Make a 40-second vertical Short: what happens if you fall into Jupiter?

Claude creates the project (`studio.py new jupiter-fall --duration 40 --aspect vertical …`) and shows `studio.py status jupiter-fall`.

## 1. Topic ⛔ (you approve)

The viral-topic-researcher produces 3–6 candidate angles in `research/topic.json`. Each has:
- a premise, hook, curiosity question, explanation, payoff and visual concept,
- fact-check needs and similar existing videos (with how ours differs),
- 10 criterion scores.

The scores rank the ideas against each other. They are **not** view predictions. The backlog check prevents repeating an earlier video.

**You see:** the shortlist and a recommendation. **You say:** "approve t0003", "go with the second but make it about Saturn", or "none of these".

## 2. Research, story, script (no gate yet)

- **fact-checking-researcher** builds the claim ledger (`research/claims.json`). Every number and mechanism gets a source, a confidence and a kind (fact, measurement, model estimate, simplification, speculation). A script claim that points at a missing, unverified or unhedged low-confidence ledger entry is a validation error, so the script stage cannot finish until the ledger backs it.
- **story-director** and **hook-architect** write the story spine and at least 3 hooks.
- **script-writer** writes at least 2 script variants. Script claims link to ledger entries.

## 3. Script ⛔ (you approve)

Before you are asked, two checks must pass:
- **script_qc:** the deterministic checker (sentence length, filler, greetings, TTS-unfriendly numbers, unsupported facts) plus an independent critic's 8-criterion rubric.
- **first_listen:** a subagent hears the script cold, sentence by sentence, and must understand and picture each one.

**You see:** the chosen script, the variant scores and the reviewer notes. An approval is bound to that exact text, so editing it afterwards voids the approval.

## 4. Storyboard ⛔ and style ⛔\* (you approve)

- **storyboard-director:** one scene per script segment and one beat per sentence, with shot ids, timings, palette, assets and a contact sheet.
- **visual-style-director:** confirms the house style (Diorama Realism). You are asked only for a new style or a major change. Otherwise the gate is recorded as not required.

## 5. Narration: the first spend

**elevenlabs-voice-director** states the character count and estimated cost and waits for your yes. It then generates narration with timestamps. Measured durations become `plans/timeline.json`, the timing lock everything else follows.

## 6. Build (no gates)

The 3D build runs in this order:
1. Characters, environments, shots, animation, VFX and lighting plans.
2. Blender scene build.
3. A low-resolution preview.
4. **preview_review** by the QC director, who checks framing, readability, storyboard match and pacing on contact sheets.
5. The final render.

In parallel, sound, music and captions are planned and built against the same timeline. You are only interrupted if something needs a decision (a licence question, a missing asset or a failed scene that cannot be retried).

## 7. Final ⛔ (you approve)

**video-editor** assembles the MP4. **quality-control-director** then runs the QC checks:
- technical, automated by `studio.py qc <slug>`: resolution, fps, frame count, codec and faststart, loudness and true peak, black/freeze frames, unexpected silence, narration onsets, caption file and timing, missing or broken render frames,
- content: facts versus ledger (automated), originality and storyboard match (Claude and the visual-qc-reviewer on contact sheets),
- licences (automated from `assets/registry.json`).

The QC report is `qc/qc_report.md` (data in `qc/qc_report.json`, evidence in `qc/evidence/`). It ends with a blank **Human review** section for your notes.

**You see:** the video, the QC report and the time/cost report (`studio.py report <slug> --full`, written to `output/reports/<slug>.md`). **You say:** "approved", or the changes you want. The approval is bound to the QC report's hash: if the video or report changes afterwards, it has to be approved again.

### Delivery

After your approval Claude runs `studio.py deliver <slug>`. It refuses unless the final gate is approved, QC is done with a passing verdict and no blocker, and the MP4 is the exact file QC measured (same sha256). It then copies to `output/final/<slug>/`:
- the MP4(s) and the `.srt`,
- `CREDITS.md` (attribution lines for your video description),
- the QC report, the production report and the research pack (claim ledger, research report, topic),
- `production_data/` (every stage document),
- `manifest.json` with the sha256 and size of every file.

A second delivery refuses unless you ask for `--replace`, which keeps the old folder as `<slug>.previous-<time>`. **Nothing is uploaded or published.** That step is yours.

## Recovering from an interruption

If a session ends mid-production, a render crashes, or a stage fails, run `studio.py resume <slug>` (or ask Claude to resume). It reads the project without changing it and lists:
- stages left running or failed, and stale outputs,
- renders with missing, zero-byte or corrupt frames, with the exact `render_scene.py` command to re-render each scene,
- narration or edit outputs that are missing,
- what can run next and which gates are waiting for you.

Resume never marks a stage done. Each stage is restarted and finished through its own skill, so validation still runs.

## Changing your mind

Say what to change at any point. Claude records it with `studio.py request-changes <slug> <gate> --note "…"`, revises, and asks again. Editing an approved artifact voids its approval and marks downstream stages stale. `studio.py status` shows exactly what must be redone.

## After publishing (optional)

Export the video's analytics from YouTube Studio and ask Claude to import them:
- The **analytics-improvement-director** records them in `analytics/videos/<slug>.json`.
- It writes lessons for the topic and hook skills.

Public view counts alone are never treated as retention data.
