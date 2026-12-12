# Maintaining the studio

Procedures for changing the studio itself, as opposed to producing a video. Run the full suite after each one:

```bash
uv run python -m unittest discover -s tests
uv run scripts/pipeline/studio.py validate templates/examples/demo-hammer-feather
```

## Change a stage document's schema

1. Edit `schemas/<name>.schema.json` (JSON Schema 2020-12. Shared pieces live in `common.schema.json`).
2. Update the skeleton in `templates/stages/<name>.json` and the example document in `templates/examples/demo-hammer-feather/`.
3. If the change involves references between documents (ids, timings, hashes), add a check in `scripts/pipeline/studio_core/crosscheck.py` and a test in `tests/test_project.py`.
4. Update the owning skill's SKILL.md and references so it writes the new field.
5. Run the suite.

The validate-on-write hook catches a skeleton or example you forgot to update the moment it is touched.

## Add or change a pipeline stage

1. Edit `config/pipeline.json`: the stage, its `depends_on`, `outputs` (schema, path, optional `key`), `requires_gates` and `skill`, plus `display_order`. For a new gate, add it under `gates` with `artifact`, `produced_by` and optional `requires_stages`, `verdict_checks` and `not_required_when`.
2. Add the schema and skeleton (above).
3. Update `tests/test_project.py` (lifecycle) and the stage tables in `production-manager/references/pipeline.md`, `docs/architecture/overview.md` and `CLAUDE.md`.

## Add a skill

1. Create `.claude/skills/<name>/SKILL.md` with frontmatter `name` (equal to the folder name), `description` and `when_to_use` (≤1,536 characters combined).
2. The body needs a workflow, inputs and outputs, quality bar and a **Tooling status** section (`exists, tested` / `exists, untested` / `planned Phase N`). No empty or placeholder skills.
3. Put long material in `references/`, document skeletons in `templates/`, and scripts under `scripts/<domain>/`.
4. If it owns a stage, set that stage's `skill` in `config/pipeline.json`.

## Add a subagent

Create `.claude/agents/<name>.md` (frontmatter `name`, `description`, `tools`, optional `model`). Use one only where an isolated context changes the result: cold review, independent verification or parallel analysis. Restrict `tools` to what it needs.

## Add a dependency

Follow `.claude/rules/secrets-and-costs.md`:
1. Inspect what is installed (`studio.py doctor`).
2. Write `docs/decisions/NNNN-<name>.md` (purpose, licence, size, alternatives).
3. Ask the user, then install.

Python packages go into the project venv via `uv add`. Blender add-ons and system software need explicit approval.

## Studio research loop

| Task | Skill | Writes |
|---|---|---|
| Analyse a reference Short | reference-video-analyst (+ reference-analyst subagents in parallel) | `research/analyses/refNNNN.json`, `research/transcripts/` |
| Keep the idea list | viral-topic-researcher | `research/topic-backlog/backlog.json` |
| Import published-video performance | analytics-improvement-director | `analytics/videos/<slug>.json` |

Lessons from these feed the topic, hook and script skills. Measured, estimated and assumed observations stay separate (`basis` field).

## Recovering a stuck production

`studio.py status <slug>` shows failed and stale stages, and `production-manager/references/recovery.md` maps each failure to its fix. Two rules apply throughout:
- Never mark a stage `done` to get past a refusal: the refusal is the diagnosis.
- Renders resume frame by frame. Delete zero-byte placeholder frames first.
