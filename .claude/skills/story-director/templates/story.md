<!--
Readable story document. Copy to projects/<slug>/story/story.md and fill it from story/story.json and story/hooks.json.
There is no story gate: the production-manager shows this to the user together with the script at the script gate.
Keep it scannable in about two minutes.
Write in plain language. No schema field names, no jargon.
-->

# {title}

**Story** · {duration_target_s} s · {aspect} · revision {revision} · {date}

> **Logline:** {logline}

**The question this video answers:** {central_concept}

---

## Opening (first 3 seconds)

**Narrator:** "{hook.text}"

**On screen:** {hook.visual}

*Other hooks considered (story/hooks.json):* {each runner-up: text, category, its main weakness}

## How the story unfolds

Structure: **{structure.model, in plain words, e.g. "mystery → reveal"}**

| # | What happens on screen | Why it's there | Tension |
|---|---|---|---|
| 1 | {scene_progression[0].visual_idea} | {purpose in plain words} | {tension as ▮ bars, e.g. ▮▮▮▯▯▯▯▯▯▯} |
| 2 | … | … | … |

**Climax:** {climax.description}. On screen: {climax.visual}

**Ending:** {ending.description}

**Last line:** "{ending.final_line}"

## Draft narration

> {narration_draft, split into short paragraphs per beat}

*About {word_count} words ≈ {seconds} s at our narration pace. The script-writer turns this into the timed script you approve at the script gate.*

## Facts we rely on

| Fact | Source | Confidence |
|---|---|---|
| {science.key_facts[i].fact} | {ledger id → publisher, title} | {high / medium / low} |

**Where we simplify or imagine:** {science.dramatic_licence as bullets, or "Nothing, everything shown is real."}

**Still uncertain:** {science.uncertainties, or "None."}

## Production notes

- **Characters:** {who appears; note anything new we'd need to build}
- **Places:** {environments}
- **Build risk:** {feasibility.risk}. {feasibility.notes}
- **Signature visuals used:** {house devices, e.g. Ghost Trail, Measure Line}

## Concept score

| Curiosity | Visuals | Science | Stakes | Feasibility | Originality | Total |
|---|---|---|---|---|---|---|
| {n}/5 | {n}/5 | {n}/5 | {n}/5 | {n}/5 | {n}/5 | {sum}/30 |

---

### Feedback

This document is not approved on its own. The user approves the story together with the script at the **script gate**, after script QC and the first-listen test pass. Feedback recorded there with `studio.py request-changes <slug> script --note "…"` comes back to the story-director when it concerns the hook, arc or payoff.
