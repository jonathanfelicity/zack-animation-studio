# Script Rubric

Eight criteria, each scored 1–5, for a maximum of 40. They come from the studio brief: hook strength, clarity, curiosity, story progression, visualizability, factual accuracy, payoff, natural narration. The `script-critic` subagent scores them; the quality checker records them in `script/quality_report.json → rubric`.

Score the script **as heard**: once, at about 2.6 words per second, with no rereading. Quote the sentence id that costs each point.

## 1. Anchors

### hook_strength (first sentence + first frame)

| 5 | Opens a specific gap in ≤ 12 words; the viewer has a wrong guess ready; the line implies a moving image. |
|---|---|
| 4 | Strong gap, slightly long or slightly generic image. |
| 3 | Interesting but could be skipped without losing anything. |
| 2 | Starts with setup, context or a greeting-like line. |
| 1 | No hook: a title, a definition or "In this video…". |

### clarity

| 5 | Every sentence understood on one hearing; one idea each; pronouns unambiguous. |
|---|---|
| 4 | One sentence needs a beat of thought. |
| 3 | Two or three sentences are dense or ambiguous. |
| 2 | A listener would lose the thread once. |
| 1 | Hard to follow throughout. |

### curiosity

| 5 | Each section raises the next question before answering the last; the answer is held until the reveal. |
|---|---|
| 4 | Pull is good, but one section answers before asking. |
| 3 | Curiosity is front-loaded; the middle explains without pull. |
| 2 | Everything is stated in order with no gaps. |
| 1 | The hook's question is answered in the first seconds. |

### story_progression

| 5 | Every sentence moves forward (new place, scale, time or stakes); no restating; the ending follows the payoff immediately. |
|---|---|
| 4 | One sentence restates or stalls. |
| 3 | A noticeable detour or a summary after the payoff. |
| 2 | Order is shuffled or repetitive. |
| 1 | A list of facts with no through-line. |

### visualizability

| 5 | Every sentence names something that can be shown moving; abstract ideas map to house devices. |
|---|---|
| 4 | One sentence is abstract but a device rescues it. |
| 3 | Two or more sentences would need text on screen or a character just standing there. |
| 2 | Mostly abstract explanation. |
| 1 | Cannot be storyboarded without rewriting. |

### factual_accuracy

| 5 | Every claim links to a high- or medium-confidence ledger entry; simplifications are honest and hedged where the ledger says so. |
|---|---|
| 4 | All sourced; one wording is slightly firmer than the ledger's `safe_wording`. |
| 3 | One medium-confidence fact stated as certain, or one sentence states a fact no claim covers. |
| 2 | An unsourced or unverified claim. Also caps the score at 2 when something is invented. |
| 1 | A false or misleading statement. |

### payoff

| 5 | Answers the hook exactly, with a surprising but true reframe, and lands on the final sentence. |
|---|---|
| 4 | Answers the hook well; the reframe is mild. |
| 3 | Answers it, then keeps talking, or the answer is weaker than the hook promised. |
| 2 | Answers a different question than the hook asked. |
| 1 | No answer. |

### natural_narration

| 5 | Sounds spoken: contractions, varied rhythm, no banned phrasing, nothing a voice would trip on. |
|---|---|
| 4 | One stiff sentence or a mildly repeated opener. |
| 3 | Several read-not-spoken sentences, or minor filler. |
| 2 | Obvious AI tics or lecture tone. |
| 1 | Unspeakable or robotic. |

## 2. Recording

```json
"rubric": {"hook_strength": 4, "clarity": 5, "curiosity": 4, "story_progression": 4,
           "visualizability": 5, "factual_accuracy": 5, "payoff": 4, "natural_narration": 4}
```

A report the checker created from scratch carries a placeholder rubric of all 1s with `scored_by: checker_only`. That is not a score. The verdict stays `fail` until the critic's scores are entered and `scored_by` becomes `checker_and_script_critic`.

## 3. Comparing variants

Write at least two complete variants when the topic allows (script-writer). Record each in `variants[]`:

```json
{"id": "v1", "total": 35, "notes": "stronger hook, flatter middle", "selected": true}
```

Selection order:
1. Exclude any variant with a blocker flag (run the checker with `--script` on each).
2. Highest total.
3. Tie, or within 1 point: higher factual_accuracy, then payoff, then clarity.
4. A variant that is 2 or more points lower on factual_accuracy never wins on style.

Sometimes the best script is a merge (v1's hook + v2's middle). In that case it becomes a new variant, gets checked and scored again, and is recorded as such.

## 4. Verdict rules

| Verdict | When |
|---|---|
| `fail` | Any blocker flag (the schema forbids anything else), or factual_accuracy ≤ 3, or payoff ≤ 2, or any criterion = 1, or the total < 26 |
| `pass_with_warnings` | No blockers; every criterion ≥ 3; and either the total is 26–31, major flags remain that are explained in `summary`, or minor flags need a later follow-up (e.g. confirm a year's pronunciation in the voice test) |
| `pass` | No blockers or unexplained majors; every criterion ≥ 4; total ≥ 32 |

These thresholds are studio judgement, not measured predictors of performance. Revisit them once analytics from published videos exist.
