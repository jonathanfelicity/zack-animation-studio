# Hook Taxonomy

A hook has two independent axes, both recorded in `story/hooks.json`:

- **`category`**: what kind of curiosity it creates (`common.schema.json → hook_category`, shared with research and analytics so we can later learn which categories hold viewers).
- **`device`**: how the line is delivered (`story.schema.json → hook.type`). Formulas and first-second visuals for each device are in `story-director/references/hook-patterns.md`. This file adds new examples and the pairing guidance.

Every example line here was written for this studio. Treat them as patterns. Do not reuse them verbatim in productions, and never borrow lines from other channels.

## 1. Categories (what the viewer wants to know)

| Category | The itch it creates | Original example line | First frame |
|---|---|---|---|
| `hypothetical_scenario` | "What would actually happen?" | "Your elevator cable just snapped on the fortieth floor." | Car lurching downward, the indicator numbers falling fast |
| `unexpected_consequence` | "Wait, *that* is what it causes?" | "Swallow a magnet and nothing happens. Swallow two and it's an emergency." | Two small spheres rolling toward each other inside a translucent Cutaway Plane gut |
| `hidden_mechanism` | "How does that work inside?" | "Every time you blink, your eye cleans itself with a wiper." | Extreme close-up as an eyelid sweeps down over a glistening surface |
| `dangerous_situation` | "Would I survive that?" | "You have about two minutes before the ice gives way." | Ice surface creaking with hairline cracks spreading under a boot |
| `strange_discovery` | "Is that real?" | "There's a lake on this glacier that drains in a single afternoon." | Water swirling down a blue ice shaft, camera falling with it |
| `common_object_unusual` | "I use that every day and never knew." | "The holes in your pen cap are there to keep you breathing." | A pen cap tumbling in slow motion, a Measure Line snapping onto the hole |
| `body_mechanism` | "My body does *what*?" | "Right now your stomach is dissolving its own lining, and rebuilding it." | Cutaway Plane sliding through a stomach wall, cells peeling and regrowing |
| `misconception_reversal` | "But everyone says…" | "Lightning strikes the same place twice. Constantly." | A bolt hitting a tower top, then a second one, a Time Ticker reading T+00:01 |
| `before_after_reveal` | "How did it get from this to that?" | "This rock used to be the bottom of an ocean." | A mountain face, camera pushing in as water begins to rise around it |

Facts in these examples need checking before any production uses them. Each is plausible, but none has been through a claim ledger. That is the point: the ledger comes first.

## 2. Devices (how the line is told)

| Device | Shape | Original example | Pairs well with |
|---|---|---|---|
| `impossible_premise` | Treat an impossible act as real | "You just stepped onto the surface of the Sun." | `hypothetical_scenario` |
| `countdown` | The clock is already running | "Ninety seconds after the last drop of water, your body starts rationing." | `dangerous_situation`, `body_mechanism` |
| `in_medias_res` | Start at the peak, rewind later | "This is the second the dam starts to fail." | `unexpected_consequence`, `before_after_reveal` |
| `stakes` | Something the viewer owns is at risk | "Your phone battery is a tiny fire, held back by a sheet thinner than paper." | `hidden_mechanism`, `common_object_unusual` |
| `contradiction` | Two true facts that seem to clash | "The Moon is moving away from us, and it used to be much closer." | `misconception_reversal` |
| `scale_shock` | A number made physical | "Stack every human on Earth and you'd fit inside a small hill." | `strange_discovery` |
| `direct_question` | Ask, let the viewer guess | "Which falls faster: a bowling ball or a tennis ball?" | `misconception_reversal` |
| `false_assumption` | State the belief, then knock it | "You think the desert is the driest place on Earth. Not quite." | `misconception_reversal` |
| `consequence_first` | Show the result, withhold the cause | "This spoon melted in a cup of tea." | `unexpected_consequence`, `strange_discovery` |

## 3. Pairing rules

- **Shorts favour devices that move in frame 1:** `in_medias_res`, `consequence_first`, `impossible_premise`, `countdown`. A `direct_question` needs a strong moving image, or it reads as a quiz card.
- **`false_assumption` and `contradiction` use two short sentences.** Count both against the 12-word / 3 s budget, or make the second sentence the start of scene s01's next line.
- **`countdown` commits you** to a visible Time Ticker for the whole video (house device). Do not choose it unless the story is a timeline.
- **`scale_shock` needs a felt comparison** in the same breath. Raw numbers do not shock on first hearing.
- **One category per video.** If a candidate needs two categories to make sense, it is two videos.

## 4. Three candidates that count as "different"

For the same topic (falling into a gas giant), these differ on category, device *and* first frame:

| id | category | device | line | first frame |
|---|---|---|---|---|
| h1 | `hypothetical_scenario` | `impossible_premise` | "You just jumped into Jupiter. There's nothing to land on." | Theo free-falling feet-first through banded cloud tops |
| h2 | `misconception_reversal` | `false_assumption` | "You'd expect to hit the ground. Jupiter doesn't have one." | Camera diving straight down, the clouds never ending |
| h3 | `dangerous_situation` | `countdown` | "Twenty minutes into the fall, the pressure starts to win." | Time Ticker at T+00:00 and a suit visor beginning to fog |

h1 and h2 share a payoff idea (no surface) but differ in mechanism and image. This is acceptable, but drop one of them if the user wants maximum spread. These lines are illustrations: every fact in them still has to clear the ledger.
