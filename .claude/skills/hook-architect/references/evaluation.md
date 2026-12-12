# Hook Evaluation

Each candidate in `story/hooks.json` is scored 1–5 on four criteria (`scores`). Scores are judgements made with these anchors. They rank candidates for this video; they do not predict views, and must never be reported as if they do.

## 1. Scoring anchors

### clarity: can a first-time listener follow it instantly?

| Score | Anchor |
|---|---|
| 5 | One image, one subject, everyday words, ≤ 10 words. Understood on one hearing. |
| 4 | Clear, but 11–12 words or one slightly abstract word. |
| 3 | Needs the picture to make sense, or has two clauses. |
| 2 | A listener would need to hear it twice; contains jargon or a number without context. |
| 1 | Confusing, ambiguous subject, or depends on knowledge the audience lacks. |

### curiosity: how strongly does it demand the next sentence?

| Score | Anchor |
|---|---|
| 5 | Opens a specific, personal gap ("so what *does* happen?"), and the viewer has a wrong guess ready. |
| 4 | Clear gap, but the viewer may half-know the answer. |
| 3 | Interesting statement, weak pull; could end there without frustration. |
| 2 | Generic ("Space is amazing"); no question forms. |
| 1 | Answers itself. |

### visual_strength: how good is the first-frame image it allows?

| Score | Anchor |
|---|---|
| 5 | A single striking moving image that tells the premise without words (a falling elevator car). |
| 4 | Strong image, but needs a second shot to read. |
| 3 | Serviceable image (character reacting, object rotating). |
| 2 | Mostly abstract; needs text or a diagram. |
| 1 | No image beyond a talking character or a title card. |

### honesty: does the video actually pay this off, without exaggeration?

| Score | Anchor |
|---|---|
| 5 | The payoff answers the hook exactly, with high-confidence ledger facts; nothing is overstated. |
| 4 | Pays off fully; a mild simplification is disclosed in the narration. |
| 3 | Pays off partly, or leans on a medium-confidence fact stated too firmly. |
| 2 | Promises more drama or certainty than the facts allow. |
| 1 | Bait: the video never answers it, or it misrepresents the science. |

**Rule:** a candidate with honesty < 4 is never selected, whatever its total. Fix it or drop it.

## 2. The revealed / withheld test

For every candidate, fill in:

- **Revealed:** what the viewer now knows (the premise, the object, the situation).
- **Withheld:** what they need to know next.

Then check:

1. **The withheld item is what the payoff delivers.** If the payoff answers a different question, the hook is mis-aimed: change the hook or the story.
2. **Nothing essential is revealed too early.** If the hook states the answer ("…and they land together"), it scores ≤ 2 on curiosity.
3. **The withheld item is concrete.** "What happens next" is too vague. "Whether you hit a surface" works.

Example (demo-hammer-feather, h1): revealed is "the experiment"; withheld is "that the obvious answer flips on the Moon"; the payoff is the Moon drop, so it passes.

## 3. Curiosity mechanisms (vocabulary for `curiosity_mechanism`)

Name the mechanism plainly, in one sentence. Common ones:

- **Prediction bait:** invites a guess that the video will overturn.
- **Personal threat:** the viewer imagines it happening to them.
- **Impossible image:** something they have never seen and want explained.
- **Violated expectation:** a familiar object behaving wrongly.
- **Ticking clock:** time pressure creates suspense.
- **Scale vertigo:** a size or number that feels unreal.
- **Hidden inside:** the promise to see what is normally invisible.

## 4. Weakness (be honest)

Every hook has one. Typical weaknesses to name:

- The expected answer is obvious, so the second line must turn fast.
- It spends the payoff.
- It relies on a number that is hard to hear.
- It sounds like clickbait if the reveal comes late.
- Its first frame is expensive to build (tier C).
- It only works with the picture (fails audio-only, which is fine for video but bad for previews).

## 5. Tie-breaks and selection

1. Discard honesty < 4.
2. Highest total (clarity + curiosity + visual_strength + honesty, max 20).
3. Tie: higher clarity wins, then higher visual_strength, then cheaper first frame.
4. Name the runner-up in `rationale` as the A/B alternative.

The user's choice overrides the scores. Record it in `rationale` ("user chose h2 over recommended h1: prefers the contradiction").
