---
name: script-quality-checker
description: Quality gate for narration scripts. It runs the deterministic checker (scripts/qc/check_script.py), which measures words, sentence lengths, first-sentence time, estimated duration, readability and unsupported facts. The checker flags greetings and calls to action, banned AI phrasing, filler, long sentences, repeated transitions, TTS-unfriendly numbers, passive sentences without an agent, and claims missing from or unfit for the claim ledger. The skill then has the independent script-critic subagent score the 8-criterion rubric (hook strength, clarity, curiosity, story progression, visualizability, factual accuracy, payoff, natural narration), compares variants, and sets the verdict in script/quality_report.json. The script gate cannot be approved without a passing report.
when_to_use: Trigger on "check this script", "score the script", "is this narration good enough", "compare the two script versions", "why did script QC fail", or when the production-manager runs the script_qc stage after the script stage. Also usable standalone on pasted narration (chat answer, no files).
---

# Script Quality Checker

## Purpose

You stop weak or untrue scripts before anyone spends credits or render time on them. Half of the job is mechanical and repeatable: the checker script measures and flags. The other half is judgement: an independent critic scores the rubric. You combine both into `script/quality_report.json`, whose verdict is one of the two preconditions of the **script gate** (the other is first-listen-reviewer).

## Inputs

| Input | Path | Schema |
|---|---|---|
| Selected script | `projects/<slug>/script/script.json` | `script` |
| Variants (when the topic allowed two or more) | `projects/<slug>/script/variants/*.json` | `script` (with `variant_of`) |
| Claim ledger | `projects/<slug>/research/claims.json` | `claims` |
| Story (concept, hook, payoff) | `projects/<slug>/story/story.json`, `story/hooks.json` | `story`, `hooks` |
| Rules and phrase lists | `config/script_rules.json` | — |

## Outputs

| Output | Path | Schema |
|---|---|---|
| Quality report | `projects/<slug>/script/quality_report.json` | `script_quality` |
| Summary for the user (at the script gate) | chat, from `templates/quality-summary.md` | — |

## Workflow

1. **Start.** `uv run scripts/pipeline/studio.py stage <slug> script_qc start`. This scaffolds a placeholder report if none exists; the checker replaces it.
2. **Check every variant first** (prints only, writes nothing):
   `uv run scripts/qc/check_script.py <slug> --script script/variants/<id>.json`
   Note blocker and major counts per variant.
3. **Independent scoring.** Spawn the `script-critic` subagent (Agent tool, `subagent_type: script-critic`) with the project folder path and the list of script files. It reads the variants, story, ledger and `references/rubric.md`, never your notes or the report, and returns JSON rubric scores with evidence. Do not score the rubric yourself and then "confirm" it with the critic; the critic goes first.
4. **Select.** With the writer (script-writer), pick the variant with the best rubric total and no blocker flags (rubric.md §3 tie-breaks). The selected one is copied to `script/script.json` with `variant_of` set. If it changes, re-run step 2 on it.
5. **Run the checker on the selected script** (writes and merges the report):
   `uv run scripts/qc/check_script.py <slug>`
   It recomputes `metrics`, `flags` and `script_hash`, keeps any existing `rubric`, `variants`, `scored_by` and reviewer-only flags, and forces `verdict: fail` while a blocker flag exists. Exit code 2 means blockers remain.
6. **Fill the judgement fields** in `script/quality_report.json`:
   - `rubric`: the critic's scores for the selected script.
   - `variants`: one entry per variant (`id`, `total`, `notes`, `selected`).
   - `scored_by`: `checker_and_script_critic`.
   - Reviewer-only flags the checker cannot detect: `abstract_no_visual` (sentence has a hint but no real image), `jargon_unexplained`, `duplicate_idea`. They survive later checker runs.
   - `verdict` (rules in `references/rubric.md` §4) and a 2–4 sentence `summary`.
   Bump `meta.revision`.
7. **Re-run the checker** after any edit to `script.json`. If the script changed, the checker resets the verdict to `fail` and warns that the rubric is from an earlier version: re-score the changed parts and set the verdict again.
8. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage script_qc`. `script_quality_stale` means the report was made for a different version of `script.json`: re-run step 5.
9. **Finish:** `uv run scripts/pipeline/studio.py stage <slug> script_qc done --note "verdict X, rubric N/40, B blockers"`.
10. **Fail path.** On `fail`, send the flags and the critic's `best_fix` to script-writer. The script stage is reworked (`studio.py stage <slug> script reset`, then start again), and script_qc runs again. Never edit the narration yourself to make it pass.

The script gate opens only when `script_qc` and `first_listen` are both cleanly done with passing verdicts. The production manager presents the gate with `templates/quality-summary.md`. Never run `studio.py approve` without the user's explicit yes.

## Quality bar

- [ ] Report `script_hash` equals the current `script.json` (no `script_quality_stale`).
- [ ] No blocker flags; every major flag either fixed or explained in `summary`.
- [ ] Rubric from the critic, not self-scored; `scored_by: checker_and_script_critic`.
- [ ] factual_accuracy ≥ 4 and payoff ≥ 3, or the verdict is `fail` (rubric.md §4).
- [ ] Variants compared when two or more exist; the selected one is marked.
- [ ] `summary` names the weakest sentence and why it is still acceptable (or not).

## Failure modes and recovery

| Problem | Fix |
|---|---|
| Checker exit 1 "not a valid script" | Script-writer fixes `script.json` against the schema first (`studio.py validate <slug> --stage script`) |
| Checker says the ledger is invalid | Fact-checking-researcher fixes `research/claims.json` (`validate --stage research`) |
| `claim_not_in_ledger` blocker (unknown or unverified `ledger_id`) | Link the right entry, verify it (fact-checker), or cut the sentence |
| `unhedged_low_confidence` blocker | Hedge in the spoken words and set `hedged: true`, or cut |
| `greeting_or_cta` blocker | Delete the greeting or CTA; the video starts on the hook and ends after the payoff |
| Year flagged (minor) | Usually fine; if the voice test misreads it, add a pronunciation |
| False-positive passive or filler flag | Leave it (minor) and say so in `summary`; edit `config/script_rules.json` only if the rule is wrong for every project |
| Critic and checker disagree | Both are recorded. The verdict follows the stricter of the two, and the summary says why |
| Report written by hand drifts from the checker | Re-run the checker; it is the source for `metrics` and automated `flags` |

## Standalone use

For pasted narration, judge it in chat with the rubric and style rules. The checker needs a project, so for a quick check create a scratch project with `studio.py new` or answer from the rules by hand, and say which you did.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Automated checker (metrics, flags, merge, verdict guard) | available, tested (`tests/test_script_checker.py`) | `scripts/qc/check_script.py` |
| `studio.py script-stats <slug> [--script variant.json] [--json]` | exists, tested (`tests/test_script_stats.py`) | Read-only numbers (words, per-segment spoken estimate, readability) for comparing variants; writes nothing |
| Rules and phrase lists | available | `config/script_rules.json` |
| Independent critic subagent | defined; quality depends on the model run | `.claude/agents/script-critic.md` |
| `script_quality` schema + cross-checks (`script_quality_stale`, unknown sentence ids) | available, tested | `schemas/script_quality.schema.json` |
| Readability | Flesch–Kincaid grade with a heuristic syllable counter, approximate (±1 grade) | in the checker |
| Passive-voice detection | regex heuristic, minor severity only; expect false positives and misses | in the checker |
| Pronunciation check against real audio | not available here; happens at narration (elevenlabs-voice-director) | — |

## References

- `references/rubric.md`: the 8 criteria with 1–5 anchors, variant comparison, verdict rules.
- `references/style-rules.md`: what each automated rule catches, its severity, and how to fix it.
- `templates/quality-summary.md`: what the user sees at the script gate.
- `.claude/skills/script-writer/references/voice-and-style.md`: the house voice the rules enforce.
