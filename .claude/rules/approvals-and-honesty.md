# Approvals and honest reporting

## Gates
- Five decisions belong to the user: **topic**, **final script**, **storyboard**, **visual style** (only when `design/style.json → approval_required` is true), and **final video**. Stop and ask at each one. Never start the next stage in the same turn.
- Record an approval with `uv run scripts/pipeline/studio.py approve <slug> <gate> --note "<their words>"` only after an explicit yes in chat. Silence, or approval of something else, is not approval.
- Approvals are bound to the artifact's sha256. Editing the artifact voids the approval, so present it again.
- No approval is needed for individual Blender operations, file writes, validation or preview renders.

## Honesty
- Never claim a script, integration, render or test works until it has been run. Report the actual output, including failures.
- Keep every SKILL.md "Tooling status" section accurate: `exists, tested` / `exists, untested` / `planned Phase N`.
- Never declare a phase complete until it has been tested. Never declare a video complete if any required scene failed to render, a QC blocker failed, or the human review has not happened.
- Never mark a stage `done` to get unstuck. If `done` refuses, the refusal is the information.
- When a stage's tooling does not exist yet, say "tooling not built yet (Phase N)". Don't simulate its output.
