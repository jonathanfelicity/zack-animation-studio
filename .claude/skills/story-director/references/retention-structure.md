# Retention Structure

How a story keeps people watching: the structure models we use, beat maps per duration, tension curves, open loops, pattern interrupts and ending rules.

Terminology:
- **Story beat** = one `scene_progression` entry in story.json, a unit of story meaning.
- **Production scene** = one script segment, one storyboard scene, one narration file and one render clip (`s01`…). The script-writer splits beats into scenes. In shorts, 1 beat ≈ 1 scene. In long-form, 1 beat = 2–4 scenes.

## 1. Structure models (`structure.model`)

| Model | Shape | Use when | Acts (typical `approx_share`) |
|---|---|---|---|
| `escalation_ladder` | Each step bigger, stranger or more dangerous than the last | "What if X kept increasing?" (speed, depth, heat, size) | Hook 0.1 · Rungs 0.7 · Top rung/climax 0.15 · Payoff 0.05 |
| `countdown` | A clock runs; each beat is a timestamp | Survival, reactions, "first 60 seconds after…" | Hook 0.1 · Ticks 0.75 · Final tick 0.1 · Aftermath 0.05 |
| `timeline` | Chronological stages over long time | Deep time, life cycles, "what happens over 100 years" | Hook 0.1 · Eras 0.75 · Final era 0.1 · Reflection 0.05 |
| `mystery_reveal` | Question → wrong guesses → real answer | Puzzles, counter-intuitive results | Question 0.15 · Investigation 0.55 · Reveal 0.2 · Implication 0.1 |
| `problem_solution` | Threat → failed attempts → working solution | Engineering, survival strategies | Problem 0.2 · Attempts 0.5 · Solution 0.2 · Consequence 0.1 |
| `journey` | Travel through places or layers | Falling into planets, inside the body, Earth's layers | Entry 0.1 · Layers 0.75 · Destination 0.1 · Exit 0.05 |
| `comparison` | Two things side by side until the difference reveals a principle | Earth vs Moon, big vs small animals | Setup 0.2 · Comparison rounds 0.55 · Decider 0.15 · Principle 0.1 |
| `myth_vs_reality` | Belief → test → truth | Misconceptions | Myth 0.2 · Test 0.45 · Truth 0.25 · Why we believed it 0.1 |

### Decision table

| Topic shape | Pick |
|---|---|
| "What happens if you fall into / travel through…" | `journey` (layers) or `escalation_ladder` |
| "You have X seconds/minutes…" | `countdown` |
| "What happens over years/centuries…" | `timeline` |
| "Which one…?" / "Why does…?" | `mystery_reveal` or `comparison` |
| "Is it true that…?" | `myth_vs_reality` |
| "How would you survive / fix…" | `problem_solution` |

## 2. Beat maps per duration

Counts are for `scene_progression` (story beats). Seconds are cumulative targets in the final video.

### 30 s (short) — 4–5 beats, 1 open loop, 1 device minimum

| Beat | Purpose | Ends by | Notes |
|---|---|---|---|
| 1 | hook | 0:05 | Question plus motion. Plant the loop. |
| 2 | setup | 0:11 | What everyone expects. |
| 3 | reveal / escalation | 0:22 | The surprising thing, the most visual moment. |
| 4 | resolution | 0:30 | Answer and principle in one line. Optional loop back to frame 1. |

### 60 s (short) — 6–8 beats, 1–2 open loops, 2 devices

| Beat | Purpose | Ends by |
|---|---|---|
| 1 | hook | 0:04 |
| 2 | setup | 0:10 |
| 3–4 | escalation ×2 | 0:30 |
| 5 | twist or dip (pattern interrupt) | 0:38 |
| 6 | climax | 0:50 |
| 7 | resolution / loop | 0:60 |

### 180 s (3 min, long) — 10–14 beats, 2–3 open loops

Hook (≤ 0:08) → setup (≤ 0:25) → escalation block A (3 beats) → mid-point twist near 1:30 → escalation block B (3 beats) → climax around 2:30 → resolution → ending line. Re-hook every ~30 s (a new question or a raised stake).

### 300 s (5 min, long) — 14–20 beats, 3–4 open loops

Like 3 min, plus a **second act turn** around 2:00 and a **false resolution** around 3:45 that the climax overturns. Use at least three different house devices. Re-hook every 30–40 s.

### 600 s (10 min, long) — 20–30 beats, 4–6 open loops, chaptered

Split into 4–6 **chapters**, each a mini-story with its own hook and payoff, joined by one master question answered at the end. Each chapter is 1.5–2.5 min. Re-hook at every chapter start, with a visible chapter change (environment or palette shift). Put the strongest visual in the last 20%, never the first chapter only.

## 3. Tension curve

`tension` (0–10) per beat must form this shape:

```
10 |                         ●  climax
 8 |                 ●     ●
 6 |         ●     ●   ●  (dip)
 4 |   ●   ●
 2 | ●                            ● resolution
   +----------------------------------
     hook setup  escalation  twist climax end
```

Rules:
- The hook is **not** tension 0. It starts at 3–5 (curiosity is tension).
- Overall rise, with **one dip of 1–3 points** before the climax (relief or false resolution). Constant maximum tension flattens perception.
- The climax has the unique maximum.
- The resolution drops 3–6 points. A cliffhanger ending (`ending.type = cliffhanger`) keeps the resolution at 6 or above.
- Long-form: each chapter has a local mini-curve. The chapter peaks rise across the video.

## 4. Open loops and payoffs

An open loop is a question the viewer now wants answered. Rules:

1. **Plant within the first 20% of running time.** Shorts: in the hook line itself.
2. **Never answer in the next sentence.** Minimum distance: one beat in shorts, two in long-form.
3. **Pay off visibly.** The answer is shown (an image), not only said.
4. **Close every loop.** An unclosed loop feels like a cheat, except for an intentional cliffhanger.
5. **Nest in long-form.** A big loop (master question) wraps small loops (chapter questions).

Record each loop in `open_loops` with `setup`, `payoff` and `payoff_at_order` (the beat order where it is answered).

Loop phrasing patterns (original):
- "…and that's not even the strange part."
- "Remember the feather? It's about to matter."
- "There's one thing this experiment still can't explain."

Use each pattern at most once per video, and never in two consecutive productions.

## 5. Pattern interrupts

Attention drops when rhythm becomes predictable. Insert an interrupt about every 8–12 s in shorts and every 20–30 s in long-form. Interrupt types:

| Interrupt | How we do it |
|---|---|
| Scale jump | Scale Ladder cut: tiny → enormous in one move |
| Perspective flip | POV shot, or a cut from wide to macro |
| Silence | Music drops out; narration pauses ~0.6 s before the payoff line |
| Device reveal | Cutaway Plane sweeps through a familiar object |
| Time jump | Time Ticker leaps forward (T+00:12 → T+04:00) |
| Palette shift | Warm → cold (house style lighting moods) |
| Speed change | Slow motion at the key moment, then snap back |

Never stack two interrupts in the same second. Interrupts land *on* a beat, not between beats.

## 6. Ending rules (`ending.type`)

| Type | Use when | Final line shape |
|---|---|---|
| `payoff` | Default. The hook question is answered cleanly. | Short and declarative. Restates the principle in new words. |
| `twist` | The answer flips the premise. | Reveals what was hidden in plain sight. |
| `loop` | The last frame cuts seamlessly into the first (shorts replay). | The final line completes the hook sentence. |
| `reflection` | Long-form; an emotional or perspective ending. | Puts the viewer in scale ("…and you're made of it."). |
| `cliffhanger` | Only for a planned series part. | A new question that part 2 answers. |
| `call_to_wonder` | Opens a bigger related mystery. | "Which raises a stranger question…" |

Rules:
- No summaries ("So, to recap…").
- No calls to action in narration. Subscribe or follow prompts are a platform/edit decision, not story.
- `final_line` ≤ 15 words and speakable in one breath.
- For `loop` endings, the storyboard must match the first frame's composition. Tell the storyboard-director in the handoff.

## 7. Escalation checklist per beat

Each beat after the hook must change at least one of these compared with the previous beat:
- **Scale** (bigger/smaller, farther/closer)
- **Stakes** (danger, cost, time left)
- **Strangeness** (less intuitive)
- **Knowledge** (the viewer learns the next layer)

If a beat changes none of them, merge it into a neighbour or cut it.

## 8. Retention killers to remove

- Two explanation beats in a row with the same visual.
- Answering the hook before the 60% mark (shorts).
- Unit soup ("4.2 × 10⁵ pascals"). Translate into felt comparisons.
- Repeating the question in different words ("So which one falls first? Which one is faster?").
- Ending on a fade-out with nothing new on screen.
