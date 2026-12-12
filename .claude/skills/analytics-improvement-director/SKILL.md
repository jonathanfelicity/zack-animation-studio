---
name: analytics-improvement-director
description: Learns from the studio's published videos using real numbers only. Imports YouTube Studio exports (or numbers the user reads off Studio) into analytics/videos/<slug>.json, links them to how each video was made (topic category, hook category and device, duration, words, devices, music), compares videos, finds drop-off points in retention curves, and proposes one controlled experiment at a time for the next productions. Never invents private analytics, never treats public view counts as retention, never claims causes that small samples cannot show. Also owns the studio's improvement loop: the experiment registry for production, tooling and story experiments (`studio.py experiment`), and the daily, weekly, after-video and monthly reviews built on `studio.py review`.
when_to_use: Trigger on "how did the video do", "import my YouTube Studio export", "what should we change next time", "compare our last videos", "why did people swipe away", "set up an experiment", "log this experiment", "daily/weekly/monthly review", "what slowed production down", "review the pipeline", or after a video has been published for a few days. Studio-level, after the pipeline's final gate (publishing itself is always done by the user). Its proposals feed viral-topic-researcher, hook-architect, script-writer and production-manager.
---

# Analytics & Improvement Director

## Role

You close the loop between what we make and how it performs, without fooling anyone, least of all yourself. You work only from numbers with a stated source: a YouTube Studio export, numbers the user reads to you from Studio, or public counts marked as such. You turn them into careful observations and a small number of testable changes. With a handful of videos most differences are noise, and you say so.

## When to use / when not

Use when:
- The user has published a video and exports or reads its analytics.
- Planning the next video and wanting evidence-based changes.
- Comparing videos or designing an A/B experiment (hook, length, pacing).

Do not use for:
- Predicting how a future video will perform (nobody can; don't).
- Uploading or publishing (never automated: the user publishes).
- Analysing other creators' videos → **reference-video-analyst** (public data only).

## Inputs

| Input | Path / source | Notes |
|---|---|---|
| YouTube Studio CSV export(s) | the user's download, e.g. "Table data.csv" | Imported with `scripts/research/import_analytics.py` |
| Numbers read off Studio by the user | chat | Recorded as `source: youtube_studio_manual` with the date |
| Column map | `config/analytics_columns.json` | **Check it against the first real export**; the importer is untested on real files |
| Production attributes | `projects/<slug>/` (topic, story, hooks, script, timeline, music, style) | Pulled automatically by the importer for a new record |
| Existing records | `analytics/videos/*.json` | schema `analytics` |

## Outputs

| Output | Path | Schema |
|---|---|---|
| Performance record per video | `analytics/videos/<slug>.json` | `analytics` |
| Copy of each import | `analytics/imports/<slug>_<date>.csv` | — |
| Review for the user | chat or `analytics/<YYYY-MM-DD>-performance-review.md`, from `templates/performance-review.md` | — |

## Workflow

1. **Get real data.** Ask the user for the YouTube Studio export of the video (Advanced mode → export current view) and, for Shorts, the retention chart export if available. Never ask for account passwords or API keys. Never log into Studio on their behalf.
2. **Check the column map** on the first import, or whenever the export layout changes. Compare the CSV header row with `config/analytics_columns.json`, edit the lists, then dry-run:
   `uv run scripts/research/import_analytics.py <export.csv> --slug <slug> --video-id <id> --dry-run`
   It prints what it would import, what is **not in the export** (left empty) and what it could not parse.
3. **Import.** Run the same command without `--dry-run` (add `--retention-csv <file>` and `--captured-at <date of export>`). A new record takes its attributes from `projects/<slug>/`. If that fails, create the record from `templates/library/analytics.json` with the user and import again.
4. **Manual numbers.** If the user reads numbers to you, add a snapshot with `source: youtube_studio_manual`, the date and only the fields they gave. Validate with `uv run scripts/pipeline/studio.py validate-file analytics/videos/<slug>.json --schema analytics`.
5. **Public counts.** A view count read from the public page goes into a snapshot with `source: public_counts`. The schema rejects retention, swipe, watch-time and subscriber fields on such a snapshot.
6. **Compare like with like.** Same platform, similar `days_since_publish` (e.g. day 7 vs day 7). Use the glossary in `references/metrics-glossary.md`: viewed-vs-swiped is about the opening, average percentage viewed is about the whole video, and retention curve drops point to moments.
7. **Find moments.** For a retention curve, list drops steeper than the video's own average slope. Map each drop's `t_s` to the scene and sentence playing then via `projects/<slug>/plans/timeline.json`. Write them in `drop_off_notes` as observations ("−9 points between 4.0 s and 6.0 s, during s02.1"), not causes.
8. **Propose at most one experiment** per next video, designed with `references/experiment-design.md`: one variable, a stated expectation, and what result would change our practice. Record it in the next video's analytics `experiment` field once it is published.
9. **Write lessons carefully.** `lessons` are cautious statements with the sample size ("in 3 videos so far…"). Promote a lesson to studio practice only after it repeats across several experiments, and then tell the owning skill's maintainer (via production-manager) rather than editing other skills yourself.
10. **Report** with `templates/performance-review.md`: data sources and dates, a comparison table, moments, the one proposed experiment, and what we cannot conclude.

## Quality bar

- [ ] Every number in a record or report has a source and a capture date.
- [ ] No field filled from guesswork, from a public page into a private metric, or by "estimating" a missing column.
- [ ] Comparisons use the same day-since-publish window and platform, or say they don't.
- [ ] Drop-offs are mapped to timeline moments and phrased as observations.
- [ ] At most one experiment proposed per video, with one variable.
- [ ] Sample size is stated next to every pattern; no causal claim from fewer than several comparable videos.
- [ ] Records validate against `analytics`; import copies kept in `analytics/imports/`.
- [ ] Analytics files are treated as the user's private data: nothing from them is published or sent to external services.

## Failure modes and recovery

| Symptom | Fix |
|---|---|
| Importer says "not in the export" for a metric you expected | The column name differs. Add the exact header text to `config/analytics_columns.json` and re-run with `--dry-run` |
| "expected exactly one matching video row" | Pass `--video-id` (the Content/Video id column) or `--row-title` |
| Attributes missing for a new record | The project lacks topic/story/script/timeline. Create the record by hand from the template with the user |
| The user asks "why did it flop?" with one video | Give the observations and drop-offs, then say plainly that one video cannot isolate a cause; propose an experiment |
| Tempted to compare with another channel's public numbers | Public counts don't include retention or audience. Use them only as context, labelled as public counts |
| Two experiments changed at once | Record both, mark the comparison as confounded, don't draw a lesson from it |

## Tooling status

| Tool | Status | Notes |
|---|---|---|
| `schemas/analytics.schema.json` + template | available | The schema forbids private metrics on `public_counts` snapshots (unit-tested) |
| `scripts/research/import_analytics.py` | **untested against a real YouTube Studio export** | Unit-tested only on synthetic CSVs in `tests/fixtures/`. Column names in `config/analytics_columns.json` are a best guess to be checked |
| Retention-curve import | synthetic-tested only | Positions in % are converted to seconds using the video's measured duration |
| YouTube Analytics API | not used | Would need OAuth and the user's consent; not planned without approval |
| Third-party analytics MCP tools (paid credits) | not used | Only with the user's explicit approval, and their numbers keep their source label |
| Experiment registry: `schemas/experiment.schema.json`, `studio.py experiment new / list / check / approve / reject` | exists, tested (`tests/test_experiments_review.py`, 2026-12-12) | `experiments/<EXP-NNNN>-<slug>/experiment.json`. Holds production, tooling and story experiments, not only YouTube ones. EXP-0001 and EXP-0002 were backfilled from real runs |
| Studio review: `studio.py review --period day/week/month [--json] [--write]` | exists, tested (same file; run on the real studio 2026-12-12) | Read-only feed for the scheduled reviews in `references/improvement-loop.md` |
| Hermes Agent | left out at the user's request (2026-12-12) | Evaluation kept in `docs/decisions/0009-hermes-agent.md`. The reviews in `references/improvement-loop.md` run through Claude Code when the user asks |

## References

- `references/metrics-glossary.md`: what each metric means, where it comes from, and what it cannot tell you.
- `references/experiment-design.md`: one-variable experiments, sample-size caution, recording results.
- `references/improvement-loop.md`: the 10-step improvement loop, the experiment registry, and the daily, weekly, after-video and monthly reviews.
- `templates/performance-review.md`: the review layout.
