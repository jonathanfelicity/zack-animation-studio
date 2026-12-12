# Fact-Checking

Our videos are entertaining *and* true. A false fact in a 60 s short is seen by everyone who watches, so it costs more than a weak hook. This reference defines how claims are recorded, sourced, hedged and labelled.

## 1. The claims model (`script.json → claims[]`)

```json
{
  "id": "c01",
  "text": "Apollo 15 commander David Scott dropped a hammer and a falcon feather on the Moon in 1971; they landed together.",
  "sentence_ids": ["s03.1", "s03.2"],
  "source": "NASA, Apollo 15 mission records / Apollo Lunar Surface Journal",
  "confidence": "high",
  "hedged": false,
  "ledger_id": "lc01"
}
```

**The claim ledger is the evidence; the script claim is the link.** Sources, excerpts, confidence, disputes and safe wording live in `research/claims.json` (fact-checking-researcher). Each script claim points to its ledger entry with `ledger_id`. Its `confidence` and `source` repeat the ledger for readability and must not contradict it. A fact that is not in the ledger does not go in the script: ask the researcher to add and verify it, or cut the sentence. `studio.py validate` and `scripts/qc/check_script.py` both block unknown, unverified, low-confidence-unhedged and speculative-unhedged links.

Rules:
- **What counts as a claim:** any statement about the real world that could be wrong. Includes numbers, dates, mechanisms ("air pushes back"), comparisons ("far more than") and causal statements. Hypotheticals do not count when they are clearly framed as hypotheticals ("If you could stand there…").
- **One claim may cover several sentences**, and one sentence may carry several claims.
- **`text` is the precise claim**, more exact than the narration. Narration simplifies; the claim records what we actually assert.
- **Every factual sentence must appear in at least one claim's `sentence_ids`.** The script checker flags sentences with numbers, quantities, records or studies that no claim covers (`claim_not_in_ledger`), and the independent critic scores factual accuracy.

## 2. Source tiers

| Tier | Examples | Supports confidence |
|---|---|---|
| 1 Primary / authoritative | NASA, ESA, NOAA, USGS, WHO, national academies, peer-reviewed papers, mission records | high |
| 2 Consensus references | University textbooks, Encyclopaedia Britannica, review articles, museum science pages | high (for textbook-level facts), medium for specific numbers |
| 3 Quality journalism and science outreach | Major science desks, institutional blogs, well-sourced explainer articles | medium (cross-check numbers with tier 1–2) |
| 4 General web | Wikipedia (use for its citations, not as the source), forums, videos | low; follow the citation to a higher tier |
| ✗ Never a source | Other explainer videos, AI-generated text, social posts, "fact" listicles | — |

`source` names the publisher and document (add a URL when you have one). Do not invent URLs. If you only remember the fact and cannot point to a source, confidence is at most **medium** and the claim is flagged for checking.

## 3. Confidence levels

| Level | Meaning | Narration rule |
|---|---|---|
| `high` | Tier 1–2 source; widely agreed; numbers stable | State plainly |
| `medium` | Agreed in principle, but the number or detail varies by source or condition | Round and hedge ("about", "roughly", "up to") |
| `low` | Estimates, models, extrapolations, contested | Hedge explicitly ("scientists think", "one estimate says") **or cut** |

Payoff facts (the answer to the hook) must be **high**. If the payoff is only medium, the story-director must reframe it as a hypothetical.

## 4. Hedging language

Use the lightest hedge that is honest:

| Situation | Hedge |
|---|---|
| Rounded number | "about", "roughly", "nearly", "more than" |
| Range in sources | "somewhere between X and Y", "up to" |
| Model or estimate | "scientists estimate", "models suggest" |
| Plausible but unproven | "probably", "likely", "the leading idea is" |
| Hypothetical scenario | "If you could…", "In theory…", "Assuming you survived that long…" |

Set `hedged: true` on the claim when the narration uses one of these. Never stack hedges ("might possibly perhaps").

## 5. Dramatic licence

"What would happen if…" stories bend reality on purpose (no one can fall into Jupiter and narrate it). Be explicit:

1. **List every licence** in `story.science.dramatic_licence` (story-director) and keep it in sync if the script adds one.
2. **Frame it in the narration** at least once: "Pretend your suit could take it…", "Let's say you survive the entry…".
3. **Never let licence leak into fact.** After the hypothetical premise, the consequences shown must follow real physics and biology, or be clearly marked as unknown.
4. **On-screen simplifications** (a stylised astronaut, compressed time, exaggerated scale) are fine without narration, provided the narration doesn't contradict them.

## 6. Red-flag topics (extra care)

| Topic | Rule |
|---|---|
| Medical / bodily harm | Describe effects in general terms, no dosage or methods, no advice. Graphic outcomes shown non-graphically (Cutaway Plane, silhouette). |
| Survival "hacks" | Never imply a dangerous action is safe to try. |
| Disasters with real victims | Respectful tone, no spectacle of real deaths, anonymised figures, verified numbers only. |
| Historical people | Name only if the fact needs it; no invented quotes or thoughts; no likeness on screen. |
| Contested science (diet, climate numbers, cosmology frontiers) | State the consensus; label disagreement; avoid single-study claims. |
| Records and superlatives ("the biggest", "the first") | Must have a tier 1–2 source; otherwise soften ("one of the biggest"). |
| Numbers that "everyone knows" | Check them anyway. Popular figures are often wrong or outdated. |

## 7. Checking procedure (per script)

1. Highlight every factual sentence; make sure each is in a claim.
2. For each claim: find its ledger entry (`ledger_id`), copy the confidence, and use the ledger's `safe_wording`; hedge where the entry is low, disputed, a model estimate or speculation.
3. Recompute every derived number (scale comparisons, times, speeds) and write the arithmetic in the story's `science.key_facts` or in a claim note in `meta.notes`.
4. Read the narration once *as a sceptic*: where would a knowledgeable viewer comment "that's wrong"? Fix or hedge it.
5. List any hedged or low-confidence claim in the handoff to the production manager. The user sees it at the script gate (in the quality summary).
6. Run `uv run scripts/qc/check_script.py <slug> --script <variant>` and clear every ledger flag.

## 8. Example claims set (demo-hammer-feather)

| id | Ledger | Claim | Sentences | Source | Conf. |
|---|---|---|---|---|---|
| c01 | lc01 | Apollo 15's David Scott dropped a hammer and a falcon feather on the Moon in 1971; they landed together | s03.1, s03.2 | NASA Apollo 15 records | high |
| c02 | lc02 | Without air resistance, all objects fall with the same acceleration regardless of mass | s04.1 | Physics textbook consensus (equivalence of gravitational and inertial mass) | high |
| c03 | lc03 | The Moon has no substantial atmosphere | s03.1 | NASA Moon fact sheet | high |
| c04 | lc04 | On Earth, air resistance slows a feather far more than a hammer | s02.2 | Physics textbook consensus (drag vs weight) | high |

Note how s04.1 "Gravity pulls on everything the same way" simplifies c02. The claim text holds the precise statement (same *acceleration*), and the narration simplification is acceptable because it is not misleading at this level.
