# Topic scoring model

Ten criteria, each scored 1–5. The total (max 50) **ranks candidates within one shortlist**. It is not a forecast. Topic choice is one factor among many (hook, pacing, timing, platform behaviour, luck), and no rubric can say how a video will perform. Never write "this will go viral", "high view potential" or similar.

Two criteria are inverted so that a higher score is always better:
- `similarity_to_existing`: 5 = very different from what already exists.
- `production_complexity`: 5 = simplest to build.

## Anchors

### 1. curiosity: does the question demand an answer?
| 1 | 3 | 5 |
|---|---|---|
| A statement nobody asked about ("Volcanoes are hot") | A reasonable question with a guessable answer | A question people ask out loud, whose answer they genuinely don't know ("What would you feel falling into Jupiter?") |

### 2. visual_potential: can 3D show it better than words?
| 1 | 3 | 5 |
|---|---|---|
| Mostly abstract (statistics, policy) | Some strong images, some talking-over-objects | Every beat is a visible event: motion, scale change, cutaway, transformation |

### 3. originality: is our angle new?
| 1 | 3 | 5 |
|---|---|---|
| The same question, framing and payoff as many existing videos | Known topic, partly fresh angle | A question or payoff we have not seen framed this way |

### 4. story_potential: is there a journey?
| 1 | 3 | 5 |
|---|---|---|
| A single fact | Setup → answer | Escalation with a turn or reversal and a payoff that reframes the opening |

### 5. simplicity: can a viewer follow it on one listen?
| 1 | 3 | 5 |
|---|---|---|
| Needs several concepts explained first | One concept needs a short setup | One mechanism, explainable in 2–3 spoken sentences |

### 6. factual_reliability: can every load-bearing claim be sourced?
| 1 | 3 | 5 |
|---|---|---|
| Payoff rests on a myth, a disputed claim or a single unsourced number | Core is sound, some details need hedging | Every load-bearing claim has agency, university, textbook or peer-reviewed support |

### 7. payoff_surprise: does the answer land?
| 1 | 3 | 5 |
|---|---|---|
| The answer is what everyone expects | Mildly surprising | The answer overturns the viewer's guess, or reveals a hidden mechanism they will repeat to friends |

### 8. source_availability: how much evidence exists?
| 1 | 3 | 5 |
|---|---|---|
| Only blogs, forums or AI answers | One or two solid sources | Several independent authoritative sources, with figures we can quote |

### 9. similarity_to_existing (inverted): how close are existing videos?
| 1 | 3 | 5 |
|---|---|---|
| Many near-identical videos already exist (check the backlog and similar_videos) | Some overlap in topic, different question or payoff | Nothing close found (state how you searched) |

### 10. production_complexity (inverted): how hard is the build?
| 1 | 3 | 5 |
|---|---|---|
| Several new hero assets, simulation-heavy, many locations | One new asset or one heavy effect | Procedural geometry, library characters and environments, one or two locations |

## Kill rules (drop the candidate whatever its total)

- factual_reliability ≤ 2 and the payoff depends on that claim.
- The idea only works by exaggerating danger, presenting speculation as fact, or showing realistic gore.
- It needs a real person's likeness, a brand or a logo to make sense.
- It reproduces another creator's specific video (same question, framing and payoff), even re-worded.
- It is a duplicate of a `published` or `in_production` backlog idea with no new angle.

## Tie-breaks (in order)

1. Higher factual_reliability.
2. Lower production complexity (higher score) for the first videos of a series, while the pipeline is still being proven.
3. Higher curiosity.
4. The user's stated preference beats all of the above.

## Writing the numbers

- `scores` holds the ten integers; `total` is their sum.
- In `notes`, give one line per criterion below 3 explaining the score.
- If similar_videos was not searched, cap `similarity_to_existing` at 3 and say so. Unknown is not the same as unique.
