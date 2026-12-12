# Voice and Style

## 1. The narrator persona

From `config/house-style.md` §10: **curious, warm, slightly conspiratorial**. Picture a friend who just learned something wild and can't wait to show you, not a teacher, not a hype-man.

| Is | Is not |
|---|---|
| Curious ("Here's what nobody expects.") | Lecturing ("It is important to understand that…") |
| Warm ("You'd feel it before you saw it.") | Cold-academic ("The subject experiences…") |
| Confident about facts, honest about unknowns | Hedging everything or overclaiming |
| Playful with understatement | Sarcastic, edgy, mocking the viewer |
| Vivid and concrete | Hype ("INSANE", "mind-blowing", "you won't believe") |

## 2. Rewrite rules (apply in order)

1. **One idea per sentence.** Split at "and", "which", "while" when two ideas are joined.
2. **Subject → verb → picture.** Put the actor first and the action early. "The feather drifts." not "Drifting slowly is the feather."
3. **Second person.** Put the viewer in it: "you", "your". Theo is "you" on screen unless the story says otherwise.
4. **Present tense for on-screen action**, past tense only for history (1971).
5. **Contractions everywhere they sound natural**: it's, you'd, doesn't, there's.
6. **Concrete nouns, strong verbs.** Replace "experiences a significant increase in temperature" with "heats up fast", then make it felt: "hot enough to melt lead".
7. **Cut words the picture shows.** If the shot shows a red planet, don't say "this red planet".
8. **Numbers get a felt comparison** (see §5).
9. **End sentences on the important word.** "What stops the feather is air." beats "Air is what stops the feather."
10. **Vary rhythm.** A long setup gets a short punch.

## 3. Banned phrases and patterns

These read as machine-written or filler. Never use them in narration:

**Openers and transitions**
- "Have you ever wondered…", "Did you know…" (as an opener), "Imagine a world…"
- "In this video…", "Today we're going to…", "Let's dive in", "Let's explore", "Without further ado"
- "Buckle up", "Strap in", "Here's the kicker", "But wait, there's more"
- "In today's world", "In the realm of", "When it comes to"

**AI tics**
- "delve", "tapestry", "testament to", "a symphony of", "intricate dance"
- "It's important to note that", "It's worth mentioning", "Interestingly,"
- "plays a crucial/pivotal/vital role", "navigate the complexities"
- "Not only… but also…" (as a crutch), "unlock the secrets", "unravel the mysteries"
- "a fascinating journey", "embark on", "the world of X"

**Structures**
- Rhetorical triplets for rhythm's sake ("fast, fierce and fearless").
- Stacked rhetorical questions (more than one question in a row).
- "X? Y. Z." mini-catechisms repeated through the script.
- Summaries ("So, to recap…", "In conclusion…").
- Calls to action ("Subscribe", "Comment below", "Follow for part 2").
- Describing the picture ("Here we see…", "As you can see…").

**Hype words**
- insane, crazy, mind-blowing, unbelievable, shocking (as an adjective), epic, literally (as an intensifier)

Allowed once per video at most: "And that's when it gets strange." / "Here's the thing." Choose one, and never in back-to-back productions.

## 4. Before / after

| Before | After | Why |
|---|---|---|
| "Have you ever wondered what would happen if you dropped a hammer and a feather?" | "Drop a hammer and a feather at the same time." | Command beats question opener; ≤ 12 words; puts the viewer in action |
| "It's important to note that air resistance plays a crucial role in this phenomenon." | "Air pushes back on it far more than on the hammer." | Kills AI tics; concrete verb; names the objects |
| "The astronaut, who was part of the Apollo 15 mission in 1971, decided to test this theory on the lunar surface, which has virtually no atmosphere." | "But in 1971, an astronaut tried it on the Moon, where there is almost no air." | One idea; everyday words; keeps the date the claim needs |
| "As you can see, both objects hit the ground simultaneously, which is truly mind-blowing." | "Both fell side by side and landed at the same instant." | No picture narration, no hype |
| "In conclusion, gravity affects all objects equally regardless of their mass." | "Gravity pulls on everything the same way. Air was the only thing holding the feather back." | No summary phrase; ends on the reframing image |
| "The temperature reaches a staggering 1,000 degrees Celsius." | "It's a thousand degrees, hot enough to melt aluminium." | Felt comparison; spoken number |

## 5. TTS-friendly writing

The text is read by ElevenLabs. Write it so the voice cannot misread it.

**Numbers**
- Write spoken forms for anything that isn't a year: "a thousand", "nine point eight", "a few hundred". Years stay digits ("1971").
- Avoid digit-heavy strings ("3,476 km"). Round and speak them: "about three and a half thousand kilometres".
- Negative values: "minus a hundred and eighty degrees", never "−180°C".
- Ranges: "between ten and fifteen seconds", never "10–15 s".
- Ordinals: "the third layer", not "the 3rd layer".

**Units and symbols**
- Spell units out: "kilometres an hour", "degrees Celsius". Pick one spelling convention per project; the house default is British spelling for narration ("metres", "kilometres", "aluminium"). Change it in the brief if the audience is US.
- No symbols: %, °, ×, /, &, ~. Write "percent", "degrees", "times", "per", "and", "about".

**Abbreviations and names**
- Acronyms read as words (NASA, ESA) are fine. Letter-by-letter ones (ISS) are fine but check them in the first audio test.
- Scientific or foreign names go in `pronunciations` (`term` → `say_as` respelling), e.g. `{"term": "Io", "say_as": "Eye-oh"}`.
- Avoid "e.g.", "i.e.", "etc.", "vs."

**Punctuation as direction**
- Full stop = clear break. Comma = short breath.
- Em dash (—) = sharp turn or interruption. Use sparingly.
- Ellipsis (…) = trailing suspense; maximum one per video.
- Question marks change intonation. Only use them for real questions.
- Do not use ALL CAPS for emphasis (some voices shout or spell it). Use `emphasis` in the JSON instead. The voice director turns it into delivery guidance.
- Avoid parentheses. The voice cannot "read" them.

**Sound**
- Avoid sibilant pile-ups ("six slick seconds"), repeated consonant tongue-twisters, and identical sentence openings in a row.
- Avoid homographs where context is weak ("read", "lead", "wind", "tear").

## 6. Emphasis and delivery fields

- `emphasis`: 0–2 words per sentence, and only words that carry the meaning ("same", "air"). Never emphasise every sentence.
- `delivery`: 1–3 words: "hushed", "matter-of-fact", "building", "deadpan", "wonder". Use only when the tone changes from the previous sentence.
- `visual_hint`: what is on screen *while* this sentence plays. Subject + motion: "hammer thuds into lawn, feather still drifting".

## 7. Language and audience

- The default language is English (`brief.language`). For other languages, write natively, not as a translation, and recheck the word budgets (speech rates differ).
- Audience "general / 13+": no jargon without a picture. Every technical term is either replaced or introduced with an on-screen device (Measure Line, Cutaway Plane).
- Keep narration free of slang that will date badly.
