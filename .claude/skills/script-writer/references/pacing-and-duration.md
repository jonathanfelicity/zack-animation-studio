# Pacing and Duration

## 1. Narration rate

The house default is **155 words per minute** (`config/studio.json → defaults.words_per_minute`). That is about 2.6 words per second, a relaxed documentary pace that stays clear on phone speakers.

| `voice_direction.pace` | wpm to use | Typical use |
|---|---|---|
| `slow` | 145 | Awe, reflection, long-form endings |
| `measured` | 155 | Default explainer |
| `brisk` | 165 | Shorts, countdowns, escalation |
| `fast` | 170 | Only for short bursts inside brisk videos; never a whole 3 min+ video |

ElevenLabs voices vary: the same text can come out 5–15% faster or slower depending on voice, model and `speed`. The estimate is a planning number. The real timing lock comes from measured audio in the narration stage (`plans/timeline.json`). Never tune `speed` to force a script into a duration. Cut words instead.

## 2. Budgets per target duration

The video adds scene roll (silence before and after each scene's narration: pre 0.25 s + post 0.35 s = **0.6 s per scene**), and sentence pauses add more time. The **speech** budget is therefore less than the running time.

| Target | Scenes (segments) | Roll total | Pause budget | Speech time | Words @155 | Words @165 | Tolerance |
|---|---|---|---|---|---|---|---|
| 30 s | 4–5 | 2.4–3.0 s | 1.0–1.5 s | ~25.5–26.5 s | 66–70 | 70–75 | ±15% (25.5–34.5 s) |
| 60 s | 7–10 | 4.2–6.0 s | 2–3 s | ~51–53 s | 132–140 | 140–150 | ±10% (54–66 s) |
| 180 s | 16–22 | 10–13 s | 6–9 s | ~158–164 s | 410–425 | 435–450 | ±10% |
| 300 s | 24–32 | 14–19 s | 10–14 s | ~267–276 s | 690–715 | 735–760 | ±10% |
| 600 s | 45–60 | 27–36 s | 20–28 s | ~536–553 s | 1385–1430 | 1475–1520 | ±10% |

Rules of thumb:
- Shorts: aim for the low end of the scene count. Fewer, stronger scenes read better on a phone.
- Long-form: scenes are 8–15 s. Longer scenes need two or more camera shots.
- If the story's `narration_draft` is more than 20% over budget, cut whole ideas before trimming words.

## 3. Sentence and segment lengths

| Unit | Target | Hard limit |
|---|---|---|
| Hook sentence | 6–12 words | 12 |
| Average sentence | 8–14 words | — |
| Any sentence | — | 22 words (schema max is 240 characters) |
| Sentences per segment (shorts) | 2–3 | 4 |
| Sentences per segment (long-form) | 2–5 | 6 |
| Segment duration (shorts) | 4–10 s | 3–12 s |
| Segment duration (long-form) | 8–15 s | 6–20 s |

Rhythm: alternate lengths. Use a short punch (3–6 words) after a long setup, and never three long sentences in a row.

> "Air pushes back on it far more than on the hammer. **The feather loses.**"

## 4. Computing estimates (the formula `scripts/qc/check_script.py` uses)

```
words(sentence)      = len(text.split())                       # whitespace split, as written
word_count(segment)  = Σ words(sentence)
speech_s(segment)    = word_count(segment) / words_per_minute × 60
pauses_s(segment)    = Σ pause_after_s over the segment's sentences
estimated_duration_s(segment) = round(speech_s + pauses_s, 2)

word_count(script)   = Σ word_count(segment)
estimated_duration_s(script) = round( Σ estimated_duration_s(segment)
                                     + n_segments × (pre_roll_s + post_roll_s), 2 )
                     # pre/post roll from config/studio.json defaults (0.25 + 0.35)
```

The script total therefore predicts the *running time of the video*, not only the speech.

### Worked example (demo-hammer-feather, brisk = 165 wpm)

| Segment | Words | Speech s | Pauses s | Estimate s |
|---|---|---|---|---|
| s01 | 16 | 5.82 | 0.25 | 6.07 |
| s02 | 16 | 5.82 | 0.30 | 6.12 |
| s03 | 27 | 9.82 | 0.35 | 10.17 |
| s04 | 16 | 5.82 | 0.35 | 6.17 |
| **Σ** | **75** | | | **28.53** |
| + roll 4 × 0.6 | | | | **30.93 s** |

Target 30 s ±15%, so it passes. (The illustrative measured timeline came out at 28.8 s because the voice read faster than 165 wpm. That gap is normal.)

## 5. Spoken length of written tokens

Word counts use written words, but some tokens take longer to say. Adjust the budget when a segment contains many of them:

| Written | Spoken | Counts as | Add |
|---|---|---|---|
| `1971` | "nineteen seventy-one" | 1 | +0.6 s |
| `9.8` | "nine point eight" | 1 | +0.5 s |
| `−180 °C` | "minus a hundred and eighty degrees" | 2 | +1.2 s |
| `NASA` | "NASA" (acronym) | 1 | 0 |
| `km/h` | avoid; write "kilometres an hour" | — | — |

If a segment has three or more such tokens, add the extra seconds to `pause_after_s` of the last sentence or trim words. Better: write numbers in their spoken form (see `voice-and-style.md` §5).

## 6. Pause budgeting

| Moment | `pause_after_s` |
|---|---|
| Between ordinary sentences | 0.2–0.35 |
| After the hook question | 0.25–0.4 (don't kill momentum) |
| Before a reveal or payoff line | 0.5–0.8 |
| After the final line | 0 (post-roll handles it) |
| Long-form chapter break | 0.8–1.2 |

Pause totals should stay under ~6% of running time in shorts and ~5% in long-form. More reads as sluggish.

How pauses reach the voice: ElevenLabs takes pacing cues from punctuation (full stops, commas, em dashes, ellipses). Its exact break-tag support depends on the model: verify in the narration phase (Phase 6) before relying on it. Our pipeline enforces longer pauses by splitting audio per segment and adding scene pre/post roll in the timeline, so `pause_after_s` inside a segment is a *direction* to the voice director and the punctuation, not a guarantee.

## 7. Cutting to time

When over budget, cut in this order:

1. Whole sentences that restate the previous one.
2. Throat-clearing ("Now,", "So,", "Basically,", "Here's the thing:").
3. Hedges stacked on hedges ("might possibly perhaps"); keep one.
4. Adjectives that the picture already shows ("the tiny little feather").
5. A whole beat. Escalate to the story-director if that changes structure.

When under budget, add in this order:
1. A felt comparison for an existing number.
2. A `post_roll`-style breath before the payoff (pause, not words).
3. One more escalation detail with a visual. Never filler.
