# Concept Evaluation

Score every concept before committing. The six keys go into `story.json → concept_scores` (integers 1–5). Pitches use the same scorecard (`templates/concept-pitch.md`).

## The scorecard

| Key | Question it answers |
|---|---|
| `curiosity` | Would someone stop scrolling to know the answer? |
| `visual_potential` | Can the core idea be *seen* changing on screen? |
| `scientific_grounding` | Do we have solid, sourceable facts for the payoff? |
| `emotional_stakes` | Does the viewer feel something (danger, awe, disgust, relief)? |
| `feasibility` | Can our Blender pipeline build it within the duration's budget? |
| `originality` | Is our angle different from the obvious version of this topic? |

## Rubric

### curiosity
| Score | Meaning |
|---|---|
| 5 | Counter-intuitive answer *and* a question people already ask ("Which falls first?") |
| 4 | Strong question with a surprising answer |
| 3 | Interesting but predictable answer |
| 2 | Only interesting to people already into the subject |
| 1 | Answer obvious from the title |

### visual_potential
| Score | Meaning |
|---|---|
| 5 | The idea *is* a visual event (falling, exploding, shrinking, transforming) and supports two or more house devices |
| 4 | Clear visual metaphors exist for every beat |
| 3 | Some beats need diagrams or labels to make sense |
| 2 | Mostly abstract; visuals would be decoration |
| 1 | Talking-head content; nothing to show |

### scientific_grounding
| Score | Meaning |
|---|---|
| 5 | Payoff backed by primary sources (agency, peer-reviewed or textbook consensus) |
| 4 | Consensus facts with minor estimates (clearly hedged) |
| 3 | Payoff relies on reasonable extrapolation, stated as such |
| 2 | Contested facts or one weak source |
| 1 | Payoff is myth, speculation presented as fact, or unverifiable |

### emotional_stakes
| Score | Meaning |
|---|---|
| 5 | The viewer imagines it happening to them (body, survival, home) |
| 4 | Awe or fear at scale |
| 3 | Mild surprise |
| 2 | Purely intellectual |
| 1 | No reason to care |

### feasibility (for our pipeline)
| Score | Meaning |
|---|---|
| 5 | All scenes tier A (procedural bpy) or existing library assets |
| 4 | One tier B asset (Mixamo clip, new library prop) |
| 3 | Several tier B assets, or one simple tier C asset |
| 2 | A hero tier C asset (new detailed character or creature) or heavy simulation (fluid, destruction) |
| 1 | Needs things we cannot build reliably (photoreal crowds, large fluid sims, realistic faces up close) |

Tiers are defined in `storyboard-director/references/scene-rules.md`. Budget guide: 30 s → feasibility ≥ 4; 60 s → ≥ 3; long-form → ≥ 3 with a plan for any tier C.

### originality
| Score | Meaning |
|---|---|
| 5 | Fresh topic, or a familiar topic with an angle we have not seen (new comparison, new POV, new consequence) |
| 4 | Familiar topic, distinctive structure or device use |
| 3 | Familiar topic, competent treatment |
| 2 | Same angle as many existing videos |
| 1 | Imitates a specific existing video, channel format or character |

## Decision rules

- **Go:** total ≥ 22 / 30 and no key below 3.
- **Revise:** total 18–21, or one key at 2. Fix the weak key (new angle, simpler build) and rescore.
- **Kill:** any key at 1, or total < 18.

## Kill criteria (automatic, regardless of score)

Kill or reframe the concept if any of these are true:

1. **The payoff is false or unsupported.** If we cannot source the answer at medium confidence or better, the video does not exist.
2. **It needs a real person's likeness** (a celebrity, politician or identifiable private person) as a character. Historical events use anonymous, unbadged figures.
3. **It imitates a specific existing video or channel format.** That includes title patterns, recurring characters, signature intros or catchphrases.
4. **It gives harmful instructions.** Weapons, drugs, dangerous stunts presented as doable ("you can try this at home"), self-harm methods. Hypothetical danger is fine; replicable how-to is not.
5. **It depends on graphic injury** to land. Reframe with the Cutaway Plane, a silhouette or a consequence-off-screen.
6. **It medically advises.** "What happens if you stop eating" is explainable; "how to fast safely" is advice we do not give.
7. **It is unbuildable in the duration budget** (feasibility 1) with no simpler visual equivalent.

## Originality checks

Before scoring originality, answer in writing (in the pitch):

- **The obvious version:** one line describing how most videos on this topic go.
- **Our angle:** what we do differently. A different POV (the object's POV, the Time Ticker), a different scale, a different question, or a consequence nobody shows.
- **Our device:** which house device carries the key moment.

Angle generators:
- **Flip the subject:** not "what happens to you on Jupiter" but "what happens to Jupiter's clouds when you fall through them".
- **Flip the scale:** zoom in to atoms or out to the solar system at the key moment.
- **Flip the clock:** the same event at 1 second, 1 hour, 1 year (countdown or timeline).
- **Flip the expectation:** start from the myth (`false_assumption`).
- **Make it personal:** put Theo into the situation and use the body as the measuring instrument.

## Scoring example (demo-hammer-feather)

| Key | Score | Why |
|---|---|---|
| curiosity | 4 | Everyone has a gut answer, and the Moon result is surprising |
| visual_potential | 5 | Falling objects, Ghost Trail, Earth/Moon contrast |
| scientific_grounding | 5 | Apollo 15 demonstration plus textbook physics |
| emotional_stakes | 3 | Awe rather than danger |
| feasibility | 5 | All procedural: lawn, moon terrain, hammer, feather, one simple astronaut |
| originality | 3 | Classic demonstration; our angle is the Earth/Moon split and the side-by-side Ghost Trails |
| **Total** | **25** | Go |
