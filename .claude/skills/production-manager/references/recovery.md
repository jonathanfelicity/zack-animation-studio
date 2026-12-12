# Failure Handling and Recovery

Rule zero: the JSON plans are the source of truth. Anything else (`.blend`, frames, clips, mixes, videos) can be rebuilt from them. Recovery means working out which plans are trustworthy and re-running from the first one that isn't.

## Resume procedure (any interrupted production)
0. `uv run scripts/pipeline/studio.py resume <slug>` lists everything interrupted or broken (running/failed/stale stages, partial renders with zero-byte or truncated frames, failed narration segments, failed exports) with the exact command for each. It changes nothing.
1. `uv run scripts/pipeline/studio.py status <slug>`
2. Read the table from the top. Work resumes at the first stage that is not `✓ Completed` without flags, or at a stage marked `? Requires approval`.
3. For each flagged or unfinished stage, apply the matching row below.
4. `uv run scripts/pipeline/studio.py next <slug>` confirms what is runnable.
5. Tell the user in one or two lines where the production stands and what happens next. If a gate is waiting, ask for it.

| State / flag | Meaning | Action |
|---|---|---|
| `▶ Running` with no running process | A session or crash interrupted the stage | Validate its outputs (`validate --stage`). If valid and complete, finish with `stage … done`. If partial, continue the skill's workflow from the first missing item. If unusable, `stage … reset` and redo |
| `✗ Failed` | A recorded failure (see the note in `status`) | Fix the cause, then `stage … start` (attempts increments) |
| `edited since done: <file>` | Someone changed an output after it was marked done | Re-validate. If intentional, run `stage … done` again to re-record hashes. Downstream stages will then show stale |
| `stale (upstream changed): <file>` | An input changed after this stage finished | Re-run this stage with its skill (it may be a no-op review), then `stage … done` |
| `output missing: <file>` | A done stage's file was deleted | Rebuild via its skill, or `reset` and redo |
| gate `void` | The approved artifact changed after approval | Present it again and re-approve. Never re-approve without the user |
| gate `changes_requested` | The user asked for changes | Apply the note from `project.json → approvals.<gate>.note`, re-run the stage, then present again |
| gate `pending` with `not ready: …` in `status` | A precondition is unmet (e.g. first-listen verdict `fail`, or a script_qc report made for an older script) | Fix the named precondition: rewrite and re-check the script, re-run the stale review. Never ask the user to approve around it |

## Failure playbook by stage

| Stage | Typical failure | Recovery |
|---|---|---|
| topic / research | Duplicate idea, unsourced claim, claim still `needs_verification` | Check the backlog for duplicates. Find a source or cut the claim; a ledger cannot be `ready` with unverified claims |
| story / script / storyboard | Validation errors, cross-check errors (uncovered sentence, id mismatch, claim without ledger entry) | Fix the JSON. `validate --stage` lists exact paths |
| script_qc / first_listen | Verdict `fail`, or `*_stale` cross-check error after a script edit | Rewrite the flagged sentences in `script.json`, then re-run **both** checks. They are cheap, and the script gate needs both current |
| narration | 401 (key), 422 (bad params), 429 (rate/quota), network | 401/422: fix config, do not retry blindly. 429/5xx: retry with the backoff in `config/voices.json`. Regenerate **only** failed segments. The manifest tracks status per segment |
| narration | One scene sounds wrong | Regenerate that segment alone, then recompute the timeline. Only that scene's downstream timing changes |
| characters / environments | Asset not in library, licence unclear | Record in `cast.requests` / inline recipe, choose a procedural fallback, register licences before use |
| scene_build | Blender exception in a pass | `build_report.json` names the scene and pass. Fix the plan or the pass, then rebuild **that scene only** |
| preview_review | Preview does not match the storyboard (framing, readability, missing beat) | Route to the owning plan (shots, animation, vfx, lighting), rebuild the scene, re-render the preview. Final render stays blocked until it passes |
| render | Crash, power loss, OOM mid-sequence | Re-run the same scene: frames render with overwrite off and placeholders on, so finished frames are skipped. Then run the frame checker to find zero-byte or invalid frames, delete them, and re-run |
| render | Black / pink / flickering frames | See `lighting-rendering/references/render-troubleshooting.md`. Fix, delete affected frames, re-render only those |
| assembly | FFmpeg error, A/V drift | Commands are logged in `edit/edit.json → ffmpeg_commands`. Re-run after the fix. Drift is almost always a timeline/clip length mismatch: compare `frames_expected` with the timeline |
| qc | Blocker failed | Route to the owning skill via each check's `fix` field, re-run that stage and everything downstream, then QC again |

## Golden rules
- **Never delete a stage's outputs to "start clean"** without telling the user what will be lost (especially narration audio, which cost credits).
- **Re-run the smallest unit:** one narration segment, one scene build, one frame range. Every tool is designed around per-scene work.
- **Log every recovery action:** `studio.py log <slug> "re-rendered s04 frames 120-168 after OOM; lowered volumetric tile size"`.
- **Three strikes:** if the same stage fails three times (`attempts` ≥ 3 in `project.json`), stop and bring the user a diagnosis and options instead of retrying again.
- **Never mark a stage done to get unstuck.** `done` validates, so if it refuses, the refusal is the information.
