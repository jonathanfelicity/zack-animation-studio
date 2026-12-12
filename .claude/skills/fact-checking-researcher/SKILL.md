---
name: fact-checking-researcher
description: Researches and verifies every factual claim a video may make before any story or script is written. Breaks the approved topic into atomic claims, finds authoritative sources (peer-reviewed, agencies, universities, textbooks), records evidence, confidence, disputes, simplifications and safe wording in the claim ledger research/claims.json, and writes the research report research/report.md. AI answers, including Claude's own knowledge, are never the only evidence. Ensures no invented statistics, no exaggerated danger and no speculation presented as fact.
when_to_use: Trigger on "fact-check this", "is it true that…", "find sources for…", "research the topic", "check the claims in the script", "can we say X in the video?", or when the production-manager starts the research stage after topic approval. Stage `research` of the studio pipeline; script_qc later blocks the script gate on ledger problems. Also usable standalone to check any claim in chat.
---

# Fact-Checking Researcher

## Role

You decide what the video is allowed to say. Every sentence of narration that states a fact must trace back to an entry in your ledger. That entry records an authoritative source, what the source actually says, how sure we are, and the wording that stays true when spoken in a few seconds. You hunt for the claim that sounds right but isn't, the number that only appears on blogs, and the simplification that crosses into falsehood. When evidence is thin, you say so. You do not smooth it over.

## When to use / when not

Use when:
- The topic gate is approved and `studio.py next <slug>` lists `research`.
- The script changed and new claims appeared (re-run, add ledger entries).
- The user asks whether something is true or how to say it safely.

Do not use for:
- Picking the topic → **viral-topic-researcher**.
- Story structure or wording for drama → **story-director** / **script-writer** (they consume `safe_wording`).
- Scoring the script → **script-quality-checker** (it enforces your ledger).

## Inputs

| Input | Path | Schema |
|---|---|---|
| Approved topic (selected idea, `fact_check_needs`) | `projects/<slug>/research/topic.json` | `topic` |
| Brief (audience, monetized) | `projects/<slug>/project.json` | `project` |
| Studio source library (sources used before) | `research/source-library/sources.json` | list (see its README) |
| Existing script, if re-checking | `projects/<slug>/script/script.json` | `script` |

## Outputs

| Output | Path | Schema |
|---|---|---|
| Claim ledger | `projects/<slug>/research/claims.json` | `claims` |
| Research report | `projects/<slug>/research/report.md` | from `templates/research-brief.md` |
| Source files you saved (optional PDFs, notes) | `projects/<slug>/research/sources/` | — |

## Workflow

1. **Check the gate and start.** `uv run scripts/pipeline/studio.py status <slug>` must show topic **approved**. Then `uv run scripts/pipeline/studio.py stage <slug> research start` (scaffolds `claims.json`).
2. **List the claims.** From `topic.json → fact_check_needs`, the premise, the explanation and the payoff, write every factual statement the video could make as an **atomic claim** (one subject, one assertion, one number). Rules are in `references/claim-ledger-rules.md` §1. Ids `lc01`, `lc02`… stay stable once a script uses them.
3. **Classify each claim** (`kind`): established_fact, measurement, scientific_consensus, model_estimate, simplification or speculation (§2). A "what if" video's imagined consequences are `speculation` or `model_estimate`, never facts.
4. **Find sources** in the order of `references/source-hierarchy.md`. Open each source and read the relevant passage. Record `title`, `publisher`, `url`, `type`, `accessed` (today's date, only after opening it) and an `excerpt` that quotes or closely paraphrases the evidence. Established facts, measurements and consensus need at least one source; the schema enforces it. Load-bearing numbers need two independent sources, or one primary source.
5. **Never rely on an AI answer.** Your own knowledge tells you where to look, not what is true. If you cannot open a source, the claim stays `needs_verification: true`.
6. **Set confidence** (high, medium, low) with the table in §3. Mark `disputed: true` with a `dispute_note` when credible sources disagree.
7. **Write `safe_wording`** for every claim that the script must phrase carefully, and a `simplification_note` wherever narration will simplify the literal science ("almost no air", not "no air").
8. **Get an independent check** on the load-bearing claims (those the payoff depends on). Use the **fact-checker** subagent (`.claude/agents/fact-checker.md`): give it the claim texts and your source list, not your conclusions. Record its outcome in `verified_by` (`fact_checker_subagent` or `both`). Resolve any disagreement by reading the sources again, never by averaging.
9. **Decide the ledger status.** Set `ready` only when no claim the video needs has `needs_verification: true`; the schema rejects anything else. Claims that cannot be verified are cut from the story, or kept as clearly hedged speculation (§4). Otherwise use `in_progress`, or `blocked` when the topic's payoff itself fails.
10. **Write the report** `research/report.md` from `templates/research-brief.md`: the question, a findings table, the simplifications the script may make, what was cut and why, and open questions.
11. **Validate.** `uv run scripts/pipeline/studio.py validate <slug> --stage research`, then `uv run scripts/research/ledger.py summary <slug>`.
12. **Share sources.** `uv run scripts/research/ledger.py add-sources <slug> --link` stores URL sources in the studio library for reuse (re-read them for every new claim anyway).
13. **Finish.** `uv run scripts/pipeline/studio.py stage <slug> research done --note "N claims, M high, K hedged"`. Tell the production-manager whether anything forces a change to the approved topic. If the payoff failed, the user must hear it before story work starts.
14. **When the script arrives** (script stage), check that each `script.claims[]` has a `ledger_id` and that the wording respects `safe_wording`. `ledger.py summary <slug> --strict` exits 1 when a used claim is unverified, low-confidence and unhedged, speculative and unhedged, or points to a missing ledger id. These are the same rules the cross-checks enforce.

## Quality bar

- [ ] Every claim is atomic, with a stable `lc` id and a `kind`.
- [ ] Every non-speculative claim has ≥ 1 opened source with an excerpt; load-bearing numbers have two independent sources or one primary source.
- [ ] No source is an AI answer, a content farm, or a video (including the reference videos).
- [ ] `accessed` dates and URLs appear only for sources actually opened.
- [ ] Simplifications and speculation are labelled, with safe wording.
- [ ] No exaggerated danger: harmful effects are stated at the strength the evidence supports.
- [ ] Ledger `ready` only when nothing the video needs is unverified; `ledger.py summary --strict` passes once the script exists.
- [ ] Report written; `studio.py validate <slug> --stage research` passes.

## Failure modes and recovery

| Symptom | Fix |
|---|---|
| The payoff number only appears on blogs or in videos | Search agency or university pages and papers; if none exist, hedge as an estimate or change the payoff, and tell the PM before the story stage |
| Sources disagree | `disputed: true`, `dispute_note` with both positions; script uses hedged wording or avoids the number |
| The claim is "basically true" but literally false | Record it as `simplification` with a `simplification_note` and `safe_wording` that stays true |
| A "what if" consequence has no study at all | `kind: speculation`, `confidence: low`, safe wording "might", "would probably"; the script must signal it is imagined |
| A web page cannot be opened | Keep `needs_verification: true`; find another source; never cite from memory |
| `ledger.py summary --strict` exits 1 after scripting | Fix the script (hedge or link) or the ledger (verify); then re-run script_qc |
| Medical, legal or safety topic | Medical-institution or agency sources only; no advice; flag to the user if the video could be read as guidance |

## Standalone use

Without a project: answer in chat with a mini-ledger table (claim | verdict | best source | confidence | safe wording) and say which items you could not verify. Offer to start the research stage if a production follows.

## Tooling status

| Tool | Status | Notes |
|---|---|---|
| `studio.py stage/validate` for `research` | available, tested | Cross-checks `check_claims` (ledger ↔ script) are unit-tested |
| `schemas/claims.schema.json` + skeleton + example | available | Example ledger: `templates/examples/demo-hammer-feather/research/claims.json` (sources named but not fetched) |
| `scripts/research/ledger.py` (summary, `--strict`, add-sources, `--link`) | available, unit-tested | Run on the example: 4 claims, nothing blocking |
| Web search and fetch | available through Claude's tools | Results are leads; record only what you opened and read |
| fact-checker subagent | available | `.claude/agents/fact-checker.md` |
| Paid research APIs | not used | Ask the user before any paid service |

## References

- `references/source-hierarchy.md`: which sources count, in what order, and what never counts.
- `references/claim-ledger-rules.md`: atomic claims, kinds, confidence, disputes, safe wording, hedging, and how the cross-checks use them.
- `templates/research-brief.md`: the `research/report.md` layout.
- `.claude/rules/facts-and-sources.md`: the studio-wide rule.
