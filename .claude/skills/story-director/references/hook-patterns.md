# Hook Patterns

The hook is the first spoken line plus the first second of picture. On vertical platforms the viewer decides in about 1–3 seconds. Our rules:

- **≤ 12 words spoken, finished by ~3 s.** Shorter is better.
- **The picture moves in frame 1.** A falling object, a camera already pushing, a character mid-action. Never a static title card or a fade from black.
- **The hook opens a gap the video closes.** If the payoff does not answer the hook, the hook is a lie and retention collapses at the end, where it matters for loops.
- **No throat-clearing.** Banned openers: "Have you ever wondered…", "In this video…", "Today we're going to…", "Did you know…" (as a crutch), "Imagine this:" (alone).

Each type below matches the `hook.type` enum in `schemas/story.schema.json`. The examples are original to this studio. Do not reuse them verbatim across productions; treat them as patterns.

---

## 1. `impossible_premise`

Take an impossible situation literally and treat it as a real experiment.

- **Formula:** "[Do impossible action]. [Immediate consequence teaser]."
- **Example line:** "You just jumped into a black hole. Your feet arrive first."
- **First-second visual:** Theo mid-fall, feet-first, the camera already tilting down past him into a glowing accretion disc.
- **Best for:** space, extreme physics, "what if" body stories.
- **Trap:** the premise must still obey real physics afterwards, or the payoff feels cheap.

## 2. `countdown`

The clock is already running and the viewer is inside it.

- **Formula:** "You have [N units] before [consequence]."
- **Example line:** "You have about fifteen seconds of useful air left."
- **First-second visual:** Time Ticker appears at `T+00:00` and starts counting while the camera pushes on Theo's face.
- **Best for:** survival, chemical reactions, timelines ("what happens in the first hour after…").
- **Pairs with:** structure model `countdown`. The Time Ticker must stay on screen for the whole video.

## 3. `in_medias_res`

Start at the most dramatic moment, then rewind.

- **Formula:** "[Mid-crisis line]." (cut) "[How we got here]."
- **Example line:** "This is the moment the bridge starts to sing."
- **First-second visual:** a cable already vibrating with a Ghost Trail, dust falling off the deck.
- **Best for:** engineering failures, disasters, chain reactions.
- **Rule:** the flash-forward must come back at or after the climax, or it is a broken promise.

## 4. `stakes`

Name what is at risk for the viewer personally.

- **Formula:** "[Ordinary thing you do] could [surprising consequence]."
- **Example line:** "The air in your lungs is older than the Sun."
- **First-second visual:** a breath visualised as glowing particles leaving Theo's mouth and spiralling outward into a Scale Ladder. (True: the oxygen and nitrogen atoms were forged in earlier stars.)
- **Best for:** body, environment, everyday science.

## 5. `contradiction`

Two true statements that seem impossible together.

- **Formula:** "[True fact A]. [True fact B that seems to contradict it]."
- **Example line:** "Space is freezing. Astronauts mostly struggle to stay cool."
- **First-second visual:** frost crystals on one side of the frame and a heat shimmer on the other, split by a Cutaway Plane sweeping across.
- **Best for:** misconceptions, physics paradoxes.
- **Rule:** both statements must survive the fact check in `script-writer/references/fact-checking.md`.

## 6. `scale_shock`

A size, distance, number or duration that breaks intuition.

- **Formula:** "If [familiar object] were [scaled], [unfamiliar thing] would be [shocking comparison]."
- **Example line:** "Shrink the Sun to a beach ball. The nearest star is on another continent."
- **Check the maths:** Sun 1.39 million km → 0.5 m ball is a scale of ~3.6 × 10⁻¹⁰; Proxima Centauri at ~4.0 × 10¹³ km becomes ~14,000 km.
- **First-second visual:** a beach ball already rolling into frame, the camera starting its pull-out (Scale Ladder level 1).
- **Best for:** astronomy, biology at small scales, deep time.
- **Rule:** comparisons must be calculated, not guessed. Put the arithmetic in `science.key_facts`.

## 7. `direct_question`

A question the viewer cannot answer instantly but feels they should.

- **Formula:** "[Simple question with a non-obvious answer]?"
- **Example line:** "Which hits the ground first, a hammer or a feather?"
- **First-second visual:** both objects already in hand and rising into frame.
- **Best for:** classic experiments and everyday puzzles.
- **Rule:** never answer it in the next sentence. Delay the answer to the reveal (open loop).

## 8. `false_assumption`

Voice the thing everyone believes, then pull the rug.

- **Formula:** "You think [common belief]. [Short reversal]."
- **Example line:** "You'd think a person in space would explode. They don't."
- **First-second visual:** Theo in vacuum, the camera bracing for a burst, and nothing happens. Hold for a beat.
- **Best for:** myth-busting; pairs with structure `myth_vs_reality`.
- **Rule:** the belief must actually be common. Do not invent a strawman.

## 9. `consequence_first`

Show the end state, then ask how we got there.

- **Formula:** "This [object/place] used to be [normal state]."
- **Example line:** "This puddle used to be a car."
- **First-second visual:** a slow orbit around the strange end state. The cause is not visible.
- **Best for:** transformations (heat, pressure, time, erosion).

---

## Choosing a hook type

| Story structure (`structure.model`) | Strongest hook types |
|---|---|
| `countdown` | countdown, stakes |
| `escalation_ladder` | impossible_premise, scale_shock |
| `timeline` | countdown, consequence_first |
| `mystery_reveal` | direct_question, consequence_first, in_medias_res |
| `problem_solution` | stakes, in_medias_res |
| `journey` | impossible_premise, scale_shock |
| `comparison` | direct_question, contradiction |
| `myth_vs_reality` | false_assumption, contradiction |

## Hook stress test

Score each candidate hook yes/no. Keep only hooks with 5 or more yes:

1. Can it be said in one breath (≤ 12 words)?
2. Does the first second show motion that matches the words?
3. Would a viewer repeat it to a friend?
4. Does it create a question the video answers?
5. Is every factual part true (or clearly hypothetical)?
6. Is it free of filler openers and channel clichés?
7. Could it be understood with the sound off, from the picture plus caption alone?

## Writing the first-second visual

The `hook.visual` field is a brief for the storyboard and cinematography-director. Write it as **subject + motion + camera**:

> "Theo's hand drops the feather; the camera is already tilting down with it; the feather drifts across a sunlit lawn."

Avoid "Title appears", "Establishing shot of…", "Fade in". Avoid any static frame.

## Alternatives

Hook candidates are written by **hook-architect** in `story/hooks.json` (at least three, of different categories or devices). Copy the runner-ups' texts into `hook.alternatives`. The user sometimes picks a runner-up at the script gate, and the analytics-improvement-director can test one hook device against another across videos.
