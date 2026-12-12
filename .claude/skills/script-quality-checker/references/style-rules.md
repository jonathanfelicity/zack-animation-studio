# Style Rules (automated checks)

What `scripts/qc/check_script.py` flags, with severities from `config/script_rules.json → severity` and the fix for each. The phrase lists live in `config/script_rules.json`. Change them there, never in code, and only when a rule is wrong for every project.

Severity meaning: **blocker** forces `verdict: fail` (schema-enforced). **major** must be fixed or explained in the report summary. **minor** is a nudge.

## 1. Greetings and calls to action: `greeting_or_cta` (blocker)

The video starts on the hook and ends right after the payoff (story-director rule). Flagged anywhere in the narration: "hey guys", "welcome back", "in this video", "today we're going to", "subscribe", "comment below", "follow for part…", "link in bio", "thanks for watching" and the like.

Fix: delete. Never replace a CTA with a softer one.

## 2. Banned phrasing: `banned_phrase` (major)

From `script-writer/references/voice-and-style.md` §3:

- **Openers:** "Have you ever wondered", "Imagine a world", "Let's dive in", and sentence-initial "Did you know", "Ever wondered", "Picture this", "Welcome to".
- **AI tics:** "delve", "tapestry", "testament to", "it's important to note", "plays a crucial role", "unlock the secrets", "the world of", "embark on".
- **Summaries:** "to recap", "in conclusion".
- **Picture narration:** "here we see", "as you can see".
- **Hype:** insane, crazy, mind-blowing, unbelievable, shocking, epic, "you won't believe".

Fix: rewrite with a concrete subject and verb. Before/after pairs are in voice-and-style.md §4.

## 3. Filler: `filler` (minor)

"basically", "actually", "literally", "essentially", "kind of", "sort of", "you know", "pretty much", and throat-clearing openers "So,", "Now,", "Well,", "Okay,".

Fix: delete; the sentence works without it. Cutting filler is also the first move when a script runs long.

## 4. Sentence length: `too_long`

| Case | Severity |
|---|---|
| First sentence (the hook) > 12 words | major |
| Any sentence > 22 words (house hard limit) | major |
| Any sentence 19–22 words | minor |

Fix: split at the second idea ("and", "which", "because"). One breath, one idea. The average should stay at 8–14 words. The checker reports `avg_sentence_words` and `max_sentence_words`.

## 5. Repeated transitions: `repeated_transition`

| Case | Severity |
|---|---|
| Two consecutive sentences start with the same connective ("But… But…") | minor |
| A third sentence starts with the same connective anywhere | minor |
| A once-per-video phrase ("And that's when it gets strange", "Here's the thing") used twice | major |

Fix: drop the connective and let the picture carry the link, or vary it.

## 6. Numbers, units and symbols: `number_not_tts_friendly`

The narration is read by a voice engine (voice-and-style.md §5).

| Case | Severity |
|---|---|
| A year (1000–2099) | minor: years stay digits, but check the take; resolved by a `pronunciations` entry for that year |
| Other digits, decimals (9.8), thousands separators (3,500), abbreviated units (km, m/s, kg) | major |
| Symbols % ° × / & ~ + − = < > | major |
| Written abbreviations e.g., i.e., etc., vs. | minor |

Fix: write the spoken form: "nine point eight", "about three and a half thousand", "kilometres an hour", "percent", "minus a hundred and eighty degrees".

## 7. Facts and the ledger: `claim_not_in_ledger`, `claim_unverified`, `unhedged_low_confidence`

| Case | Rule | Severity |
|---|---|---|
| Script has claims but `research/claims.json` does not exist | claim_not_in_ledger | major |
| A claim has no `ledger_id` | claim_not_in_ledger | major |
| `ledger_id` is not in the ledger | claim_not_in_ledger | blocker |
| Ledger entry still `needs_verification` | claim_unverified | blocker |
| A sentence states a number, quantity, record or study but no claim covers it (and it isn't framed as hypothetical) | claim_not_in_ledger | major |
| Low-confidence claim not hedged | unhedged_low_confidence | blocker |
| Ledger entry is `speculation` or `model_estimate`, not hedged | unhedged_low_confidence | blocker |
| Ledger entry is `disputed`, not hedged | unhedged_low_confidence | major |
| Claim marked `hedged: true` but its sentences contain no hedge word | unhedged_low_confidence | major |

`metrics.unsupported_claim_sentences` counts the uncovered fact sentences. Hedge words and hypothetical markers are listed in `config/script_rules.json`. Detection is keyword-based: it catches numbers and obvious fact markers, not every factual statement. The critic's factual_accuracy score covers the rest.

Fix: link the ledger entry, verify it, hedge in the spoken words ("scientists think", "about", "if you could…"), or cut.

## 8. Passive without an agent: `passive_unclear_subject` (minor)

A form of "be" + past participle with no "by …" after it ("the feather is slowed"). This is a regex heuristic: it misses some passives and flags some adjectives.

Fix: put the actor first ("air slows the feather").

## 9. No planned image: `abstract_no_visual`

| Case | Severity |
|---|---|
| Sentence has no `visual_hint` (automated) | minor |
| Sentence has a hint but nothing a viewer could actually see (reviewer judgement) | set by the reviewer, kept across checker runs |

Fix: give the sentence a visible event, or cut it.

## 10. Reviewer-only rules

The checker never sets these, and preserves them when it re-runs: `jargon_unexplained` (a term a 13-year-old wouldn't know, with no on-screen device) and `duplicate_idea` (a sentence that restates an earlier one).

## 11. One idea per sentence

There is no automated rule for this. The `too_long` limits and the first-listen test catch most violations. Reviewers flag the rest as `duplicate_idea` or note them in the summary.
