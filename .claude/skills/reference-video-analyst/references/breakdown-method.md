# Reference breakdown method

Applies to `research/analyses/<id>.json` (`schemas/reference_analysis.schema.json`).

## 1. Evidence levels (`basis`)

| basis | Use when | Examples |
|---|---|---|
| `measured` | The number or fact comes from data you can point to | Caption timestamps, frame grabs at known times, platform metadata (duration, publish date, public views at capture) |
| `estimated` | You judged it by watching | "About 1.5 s per shot", "camera pushes in slowly", shot boundaries seen at normal speed |
| `assumed` | Inferred without direct observation | "Probably stock music", "likely made in Blender", any guess about intent or production |

Rules:
- A section's `basis` is the weakest level of the key numbers in it.
- **Public views are measured only as public views at the capture date.** They say nothing about retention, swipe rate, average view duration, audience or why the video spread. Never write "high retention" or "people watched to the end" from a view count.
- Never present an assumption as an observation in `lessons`.

## 2. Hook (first ~3 seconds)

| Field | How to fill |
|---|---|
| `first_sentence` | Exact words (from captions; mark auto-caption errors) |
| `first_sentence_duration_s` | Caption end − start (measured) |
| `first_frame` | What is visible at 0.0 s: subject, framing, motion already happening? |
| `first_second` | What changes in the first second |
| `places_viewer_in_situation` | Does it put "you" in a scenario? |
| `subject_named_immediately` | Is the topic named in the first sentence? |
| `surprising_scenario` | Is the premise unusual or impossible-seeming? |
| `unresolved_problem` | Is there a question or danger left hanging? |
| `categories` | 1–3 from the hook taxonomy: hypothetical_scenario, unexpected_consequence, hidden_mechanism, dangerous_situation, strange_discovery, common_object_unusual, body_mechanism, misconception_reversal, before_after_reveal |
| `curiosity_gap` | The precise thing the viewer now wants to know |
| `why_it_works` | The mechanism, in one or two sentences |

## 3. Script

- `words`, `sentences`: count from the transcript (drop "[Applause]"-type tags).
- `spoken_duration_s`: from first caption start to last caption end, minus long non-speech gaps you can identify.
- `words_per_second`: words ÷ spoken duration.
- `central_ideas`: 1 if everything serves one question; count competing ideas honestly.
- `progression`: the beats as short phrases ("premise", "first consequence", "escalation", "reversal", "payoff").
- `transitions`, `curiosity_gaps`, `reversals`: quote or paraphrase each, with its time.
- `payoff` and `payoff_at_s`: the line that answers the opening question.
- `ending`: what happens after the payoff (an immediate end, a summary, a call to action). Note whether it adds anything.

## 4. Shots (`shots[]`)

One entry per shot, `n` from 1. Fill `start_s`, `end_s` and `basis` for every shot, and the descriptive fields when visible:
- `camera_position` (e.g. low angle at ground level, top-down, inside the object) and `camera_movement` (push-in, orbit, tracking, static, crane…).
- `objects`, `character_actions`, `animation` (what moves and how), `lighting` (mood, key direction, contrast).
- `sfx` heard during the shot; `visual_technique` (cross-section, exploded view, scale transition, simulation, metaphor, x-ray, time-lapse); `transition` into the next shot (cut, match cut, whip, dissolve, camera move-through).

Frame sampling (optional): with `--with-video`, extract frames into a scratch folder, e.g. `ffmpeg -i research/references/<id>/video.mp4 -vf fps=4 <scratch>/f_%04d.png`, and read shot boundaries from them. Times from frames are `measured`.

## 5. Editing and sound

- `shot_count`, `avg_shot_s` (duration ÷ shots), `visual_change_interval_s` (average time between any visible change: a cut, a camera move starting, a new object), `camera_moves_per_10s`.
- `transitions`: the kinds used and how often. `captions`: style, position, words per chunk. `music`: presence, energy, where it drops out.
- Sound: narration `delivery` (pace, energy), `pauses` (where and how long), `emphasis`, `sfx` list, `music`, and `action_sound_relationship` (do sounds land exactly on visual events?).

## 6. Lessons

Each lesson is one sentence, generic, and testable in our own work:
- ✅ "The payoff line lands within the last 15% of the runtime and the video ends within 2 s after it."
- ✅ "Every 1–2 s something visibly changes, often a camera move rather than a cut."
- ❌ "Use the same orange host character." (copying)
- ❌ "This style gets millions of views." (a view count is not evidence of why)

## 7. Confidence

| confidence | Requires |
|---|---|
| high | Timed captions + frame-sampled shot list + every section measured or carefully estimated |
| medium | Timed captions + shot list from viewing |
| low | Metadata only, no captions, or the video could not be watched in full |

## 8. Worked capture (real, 2026-12-12)

`research/references/ref0001.json` is the metadata of an 83 s NASA clip of the Apollo 15 hammer-feather drop: 869,134 public views on 2026-12-12, auto-captions in `research/transcripts/ref0001.txt`. It is a capture only. No analysis record has been written for it yet, and its view count says nothing about how long people watched.
