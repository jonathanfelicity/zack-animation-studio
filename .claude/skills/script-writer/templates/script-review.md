<!--
Script review sheet. Copy to projects/<slug>/script/script-review.md and fill it from script/script.json.
For the production manager or user to scan wording, timing and facts in one place.
-->

# Script review: {title}

Revision {revision} · target {target_duration_s} s · {words_per_minute} wpm ({pace}) · {word_count} words · **est. {estimated_duration_s} s** ({delta:+.1f} s vs target, tolerance ±{10|15}%)

Voice direction: {persona} · pace {pace} · energy {energy}. {notes}

## Segments

| Scene | Purpose | Narration | Words | Est. s | Claims |
|---|---|---|---|---|---|
| s01 | hook | {s01.1 text} / {s01.2 text} | {n} | {n.nn} | — |
| s02 | setup | … | … | … | c04 |
| … | | | | | |
| **Total** | | | **{word_count}** | **{Σ} + roll {n×0.6} = {estimated_duration_s}** | |

## Sentence detail

| Sentence | Text | Words | Emphasis | Pause after | Delivery | On screen |
|---|---|---|---|---|---|---|
| s01.1 | {text} | {n} | {words} | {s} | {note} | {visual_hint} |

## Claims

| id | Ledger | Claim | Sentences | Source | Confidence | Hedged |
|---|---|---|---|---|---|---|
| c01 | {lc01} | {text} | {ids} | {source} | {high/medium/low} | {yes/no} |

**Unlinked, low-confidence or hedged:** {list, or "None"}

## Pronunciations

| Term | Sent to voice as |
|---|---|
| {term} | {say_as} |

## Changes from the story and selected hook

{Hook or ending wording changes, beats merged or split, and the reason. Or "None."}

## Checks

- [ ] Every sentence ≤ 22 words; hook ≤ 12
- [ ] Every sentence has an on-screen visual
- [ ] Banned-phrase scan clean
- [ ] Numbers and units written TTS-safe
- [ ] All factual sentences covered by claims
- [ ] Estimate within tolerance
