# Improvement loop and scheduled reviews

How the studio gets better from one production to the next. The same procedure is followed by Claude Code (on request) and by Hermes Agent (on a schedule, once it is installed; see `docs/decisions/0009-hermes-agent.md`). YouTube-only experiments follow `experiment-design.md` as well.

## 1. The loop

| Step | What to do | Where it goes |
|---|---|---|
| 1. Research | Look for a technique, tool, workflow or model that could help. Read the source itself (docs, repo, licence, release date), not a summary of it | notes in the experiment's `existing_workflow` / `proposed_alternative`, or a decision record |
| 2. Hypothesise | State a measurable expectation: what changes, by how much, how it will be measured | `studio.py experiment new --title … --area … --hypothesis … --variable … --existing … --alternative …` |
| 3. Experiment | Run the change on a controlled sample: a scratch copy, a test project or a single scene. Change one major variable; if more changed, say so in `variable` and `limitations` | status `running`; tools with versions |
| 4. Measure | Record time (`production_time`), render time (`render_time`), money and credits (`costs`), plus any other numbers in `metrics` with `how`. Mark each `measured`, `estimated` or `assumed`. Quality notes go in `quality` as `measured` (a check with a number or pass/fail) or `subjective` (someone's judgement), with `by` | status `measured`; evidence files under the experiment folder |
| 5. Document | Write `results` (measured facts first) and `limitations`. Keep evidence (logs, renders, contact sheets) inside the studio and list the paths | `evidence` |
| 6. Learn | Draft the reusable change: a skill edit, a script change, a config default. Do not apply it to `main` yet | a branch, or a draft in the experiment folder |
| 7. Review | Run `studio.py experiment check`. Is it reliable enough? One run is never enough to replace a working workflow; repeat it on a comparable project (`runs` ≥ 2) | `recommendation.decision` + `rationale`; status `concluded` |
| 8. Approve | Significant changes need the user's explicit yes: toolchain, working skills, installs, spending, deletions. Ask in chat; record their words with `studio.py experiment approve|reject <id> --note "…"`. Never record approval for them | `approval` |
| 9. Implement | Claude Code merges the reviewed change, runs the test suite, updates the owning skill's "Tooling status", and links the experiment from the decision record or skill | `related` |
| 10. Repeat | The next video's review picks up what changed | next review |

Rules:
- Newer, more sophisticated or vendor-promoted is not evidence. Only the comparison against the current method counts.
- Never edit the only working version of a skill. Work on a branch or a copy; git keeps the history.
- A rejected or abandoned experiment stays in the registry with its reason. That is knowledge too.

## 2. Scheduled reviews

Each review starts from the data feed, then adds judgement. Every claim in a review names its source (a review line, a log, an experiment, a QC report). Never invent numbers. YouTube numbers come only from `analytics/videos/*.json` imports.

| When | Data | Questions to answer | Output |
|---|---|---|---|
| Daily | `uv run scripts/pipeline/studio.py review --period day` | What ran? What failed, and was it recovered (`studio.py resume <slug>`)? Which render or stage was slowest? Which experiments are open with no progress? | Five lines or fewer; "nothing happened" is a valid report |
| Weekly | `review --period week --write`, `experiment list`, analytics imports from the week | The strongest and weakest production decisions of the week, with evidence. New tools or techniques worth testing (read their sources first). **Three** concrete, testable proposals, each as a draft experiment. Skills whose "Tooling status" or instructions no longer match what ran | `output/reports/reviews/<date>_week.md` + proposals |
| After every video | `studio.py report <slug> --full`, `qc/qc_report.json`, the human review notes, `review --since <project start>` | Production time against earlier projects (same measured basis). Script and visual quality observations, marked subjective. Reusable assets created (characters, environments, props, clips). Lessons for the next video, at most three | lessons in the project's production report; experiments updated |
| Monthly | `review --period month --write`, every concluded experiment, costs | Is the pipeline faster, cheaper or better than a month ago, by the numbers? Toolchain against viable alternatives (read their current releases and licences). Costs per video. At most one major workflow recommendation, as an experiment that needs approval | `output/reports/reviews/<date>_month.md` |

## 3. What reviews must not do

- Change `main`, install anything, spend credits, delete files or publish. Propose instead.
- Treat public view counts as retention, or infer private analytics.
- Report a tool as working before it has run here.
- Send project files, analytics or credentials to any service the user has not approved.
