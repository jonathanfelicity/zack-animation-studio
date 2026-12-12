# Claim ledger rules

The ledger is `projects/<slug>/research/claims.json` (`schemas/claims.schema.json`). The script links to it through `script.claims[].ledger_id`.

## 1. Atomic claims

One claim = one subject + one assertion (+ one number at most).

| Not atomic | Atomic |
|---|---|
| "Jupiter is a gas giant with no surface and crushing pressure that would kill you in minutes." | lc01 "Jupiter has no solid surface at its visible cloud tops." · lc02 "Atmospheric pressure in Jupiter rises with depth to many thousands of bar." · lc03 "A human would die quickly at those pressures." |

Ids are `lc01`… and never reused or renumbered once a script references them. A withdrawn claim stays in the ledger with a note in `safe_wording` ("do not use"), or is removed only before scripting.

## 2. Kinds

| `kind` | Meaning | Narration rule |
|---|---|---|
| `established_fact` | Documented event or uncontested fact | May be stated plainly |
| `measurement` | A measured value | State with units; round honestly ("about") |
| `scientific_consensus` | Accepted science, textbook level | May be stated plainly; simplify only via `safe_wording` |
| `model_estimate` | Output of models or calculations, not directly measured | **Must be hedged**: "scientists estimate", "roughly", "models suggest" |
| `simplification` | A deliberately simplified statement of something more complex | Use the `safe_wording`; record what is simplified in `simplification_note` |
| `speculation` | Imagined or hypothetical consequence ("what if") | **Must be hedged and signalled as imagined**: "would probably", "if you could survive…" |

## 3. Confidence

| `confidence` | When |
|---|---|
| high | Tier 1–3 sources agree; for numbers, two independent sources or a primary source |
| medium | One good source, or good sources with small disagreements, or a single recent study |
| low | Indirect evidence, extrapolation, or only tier 4–5 sources |

`disputed: true` (with `dispute_note`) when credible sources disagree on the substance, regardless of confidence.

`needs_verification: true` until every source behind the claim has been opened and read. A ledger cannot be `status: ready` while any claim has it (schema rule). Drop claims the video will not use before setting `ready`, or move them to `unresolved_questions`.

## 4. Hedging and the cross-checks

`studio.py validate` (`check_claims`) and `scripts/research/ledger.py summary --strict` apply these rules to every script claim:

| Situation | Result |
|---|---|
| Script claim has no `ledger_id` while a ledger exists | warning |
| `ledger_id` points to a missing ledger entry | **error** |
| Used ledger entry has `needs_verification: true` | **error** |
| Used entry is `confidence: low` and the script claim is not `hedged: true` | **error** |
| Used entry is `speculation` or `model_estimate` and not hedged | **error** |
| Used entry is `disputed` and not hedged | warning (hedge it or explain why not) |

`hedged: true` in the script must be true in the spoken words. A hedge is "about", "roughly", "scientists think", "models suggest", "probably", "if…, then…". A hedge in the JSON with confident wording in the narration is a QC failure.

## 5. Safe wording

Write `safe_wording` when the plain statement would overstate:
- Precision: "about 1,000 km" rather than "998.6 km" unless the precision matters.
- Absolutes: "almost no air" (the Moon has a very thin exosphere) rather than "no air".
- Danger: say what happens at the strength the evidence supports. No "instantly", "certain death" or "the deadliest" unless sourced.
- Causation: "is linked to" when the evidence is correlational.

## 6. Verification record

`verified_by`: `researcher` (you read the sources), `fact_checker_subagent` (the independent subagent confirmed it) or `both`. Load-bearing claims should be `both`. The subagent receives claim texts and source pointers, not your conclusions, so its check is not anchored on yours.

## 7. Example

`templates/examples/demo-hammer-feather/research/claims.json`: four claims, `ready`, with simplification notes on "gravity pulls the same way" (equal acceleration, not equal force) and "almost no air". Its sources are named but were not fetched for the fixture, so they carry no URLs or access dates.
