# Experiment design

A small channel produces few videos, and each one differs in topic, timing and luck. Experiments let us learn anyway, slowly and honestly.

## One variable at a time

Pick **one** production variable per experiment and keep everything else as close to the studio defaults as possible.

| Variable | Recorded in `attributes` as | Typical metric to watch |
|---|---|---|
| Hook category or device | `hook_category`, `hook_device`, `hook_text` | `viewed_vs_swiped_pct`, first 3 s of the retention curve |
| Opening visual (motion in frame 1 vs not) | `opening_visual` | `viewed_vs_swiped_pct` |
| Length | `duration_s`, `script_words` | `avg_pct_viewed`, end-of-video drop |
| Pace (words per second) | `script_words` ÷ `duration_s` | Curve slope through the middle |
| Music approach | `music_approach` | Curve around music drop-outs |
| Signature devices | `signature_devices` | Bumps (rewatches) at those moments |

Topic is the biggest confounder: when testing a hook, compare videos in the same `topic_category` where possible.

## Writing the experiment

Record in the next published video's `experiment` field:

> "Hook test: consequence_first device vs this studio's default direct_question. Expect higher viewed-vs-swiped. Compare at day 7 with t0004 and t0005 (same category). Change practice only if the difference repeats in at least two more pairs."

Every experiment states:
1. **The variable** and its two values.
2. **The comparison** (which earlier videos, at which day).
3. **The expectation**, written before the result.
4. **The decision rule**: what result, repeated how often, would change studio practice.

## Small-n caution

- With fewer than ~5 comparable videos per variant, treat every difference as a hint, not a finding.
- Differences of a few percentage points between two single videos are well within normal video-to-video variation. Do not report them as effects.
- Look for **repeated direction**: the same variant winning in several independent pairs is more convincing than one large win.
- Never stack changes. If two variables changed, the comparison is confounded: record it, and draw no lesson.
- Report sample size with every pattern: "In 3 of 4 pairs so far…".

## A/B testing on the platform

If the platform offers built-in tests (e.g. title or thumbnail tests), the user runs them in Studio. Record the user-reported outcome as a manual snapshot note in `lessons`, with the date and the platform's own wording. Never claim a winner the platform did not report.

## Feeding back

When a lesson holds across several experiments, the production-manager passes it to the owning skill's maintainer (hook-architect, script-writer, …) as a proposed change to their references. This skill does not edit other skills directly.
