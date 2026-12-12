<!--
Script-gate summary for the user. Fill from script/quality_report.json, script/first_listen.json and script/script.json.
The production manager shows this together with the full narration. Keep it to one screen.
-->

# Script check: {title} (revision {revision})

**Script QC:** {verdict} · rubric {total}/40 (scored by the independent critic) · {blockers} blocker, {majors} major, {minors} minor flags
**First listen:** {first_listen verdict} · listener's summary: "{understood_summary}"
**Length:** {words} words · est. {estimated_duration_s} s (target {target_duration_s} s) · first sentence {first_sentence_words} words ({first_sentence_s} s) · reading grade about {readability_grade}

## Narration

> {s01.1} {s01.2}
> {s02.1} …
> …

## Scores

| Hook | Clarity | Curiosity | Progression | Visual | Facts | Payoff | Natural |
|---|---|---|---|---|---|---|---|
| {n} | {n} | {n} | {n} | {n} | {n} | {n} | {n} |

{If variants: "Compared {k} variants: v1 {total}, v2 {total}. Selected {id} because {reason}."}

## Still open

| Sentence | Flag | Why it's acceptable / what changes |
|---|---|---|
| {s03.1} | {number_not_tts_friendly · minor} | {Year read as digits; checked in the voice test} |

## Facts used

{n} claims, all linked to the ledger ({high} high, {medium} medium confidence). Hedged: {list or "none"}.

---

Approve this script? Once you approve it, the storyboard and all asset work are built on it. Reply **approve**, or tell me what to change.
