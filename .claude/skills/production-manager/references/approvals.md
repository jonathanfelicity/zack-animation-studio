# Approval Gates

Five decisions belong to the user: the **topic**, the **final script**, the **storyboard**, the **visual style** (only for a new style or a major change), and the **final video**. Everything else is the studio's job and needs no sign-off, including every Blender operation. Publishing is never the studio's job.

## Protocol
1. Finish and validate the producing stage (`studio.py stage <slug> <stage> done` must succeed). `status` then shows it as **Requires approval**, and `next` prints `approve:<gate>` only when every precondition holds.
2. Present the review with [templates/approval-request.md](../templates/approval-request.md). The user should be able to decide in under two minutes.
3. End the message with the explicit question and **stop**. Do not start the next stage in the same turn.
4. Interpret the reply:
   | User says | Action |
   |---|---|
   | Clear yes ("approved", "go", "perfect, continue") | `studio.py approve <slug> <gate> --note "<their words>"`, then continue |
   | Yes with small, fully specified edits | Apply them, re-run the stage's `done` (and for the script, script_qc + first_listen again), show the diff in one or two lines, then approve |
   | Changes ("make the hook scarier") | `studio.py request-changes <slug> <gate> --note "<their words>"`, revise, present again |
   | Unclear or off-topic | Ask again in one line. Do not approve |
5. Approval stores the artifact's sha256. Any later edit voids it, and `status` shows `void`.

## Preconditions (`studio.py approve` refuses otherwise)
- The producing stage is cleanly done: no "edited since done", "stale" or "output missing" flags.
- Script gate: `script_qc` and `first_listen` are cleanly done and both verdicts are `pass` or `pass_with_warnings`. Their `script_hash` must match the current script, which the cross-check enforces.
- Final gate: the QC verdict is `pass` or `pass_with_warnings`, and the QC schema forbids that verdict while any blocker check failed or was skipped.
- Style gate: when `design/style.json` has `approval_required: false` (deviation none or minor), the gate reports `not_required` and nothing waits for it. A major deviation or a new style forces `approval_required: true` (schema rule).

## What to show at each gate

### Topic gate
- The 3–5 shortlisted ideas: working title, one-sentence premise, hook, payoff, visual concept
- The score table with a plain caveat that scores rank ideas and do not predict views
- Similar existing videos and how ours differs; originality concerns
- Fact-check needs and difficulty
- The recommended pick and why

### Script gate
- The selected script as it will be spoken, sentence by sentence, with the estimated duration
- The hook options considered (from `story/hooks.json`) and why this one was chosen
- Variant comparison: rubric totals from `script/quality_report.json`
- Script QC flags (each one fixed, or the reason it was kept)
- First-listen result: the listener's one-sentence summary and any sentence that confused them
- Claims and their ledger confidence. State plainly anything hedged, simplified or speculative

### Storyboard gate
- One card per scene: narration, beat-by-beat visuals, camera, transition, required assets
- Contact sheet links when available
- Total estimated duration against the target
- Assets to create or source and their licence status
- What happens next and what it costs: narration characters (credits) and the preview/final render presets

### Style gate (only when required)
- How this look differs from `config/house-style.md` and why
- Palette, lighting mood, intensity arc, signature devices, caption style
- Look-dev stills when the tooling exists; until then, a written description, stated as such
- The originality check

### Final gate
- Path to the video, plus duration, resolution, fps, integrated loudness and true peak
- QC verdict with every warning explained in plain words, and the preview-review outcome
- Licence summary and the attribution lines for the description
- What will be copied to `output/final/<slug>/`
- A reminder that uploading is theirs to do. The studio never publishes

## Monetized projects
If `brief.monetized` is true, the final gate message must say whether every asset and the voice are cleared for commercial use. If anything is `unknown` or `not_allowed`, the final gate cannot be approved. Say what needs replacing.
