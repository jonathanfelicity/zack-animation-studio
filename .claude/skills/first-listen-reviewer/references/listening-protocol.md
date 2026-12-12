# Listening Protocol

## 1. The questions

The studio brief lists five questions for every sentence. The protocol adds two more so the answers can be checked: what the listener actually pictured, and what they think the whole video was about. That makes seven, and each maps to one field of `script/first_listen.json`.

| # | Question | Source | Field | Type |
|---|---|---|---|---|
| 1 | Can the listener understand it? | brief | `sentences[].understood` | bool |
| 2 | Can the listener picture the scene? | brief | `sentences[].can_picture` | bool |
| 3 | Is the subject clear? | brief | `sentences[].subject_clear` | bool |
| 4 | Does the sentence connect naturally to the previous one? | brief | `sentences[].connects` | bool |
| 5 | Does it introduce unnecessary complexity? | brief | `sentences[].unnecessary_complexity` | bool (true = problem) |
| 6 | What did you picture? | protocol | `sentences[].pictured` | text |
| 7 | In one sentence, what was the video about? | protocol | `understood_summary` (+ your judgement in `summary_matches_concept`) | text / bool |

Optional per sentence: `confusion` (what tripped them) and `suggested_rewrite`. At the end: `open_questions` (what they still wanted to know).

Question 6 makes question 2 checkable. "Yes, I can picture it" means little without the picture. If the picture is wrong ("a bird" for a feather falling), mark `can_picture` true but treat it as a finding. The storyboard must then show it unmistakably, or the line changes.

## 2. Conditions

- **Once, in order.** The listener answers each sentence before moving on and cannot look ahead or back. The packet is ordered and the listener prompt forbids rereading.
- **Narration only.** No title, story notes, research, claims, visual hints, delivery notes or storyboard. The packet tool (`scripts/qc/first_listen_packet.py`) produces exactly the narration lines.
- **Fresh listener each round.** A listener who heard version 1 knows too much to judge version 2.
- **Not a fact check.** Facts belong to script_qc and the fact-checker. The listener judges only comprehension.
- **Strict.** "I had to think twice" means `understood: false`.

## 3. Verdict rules (applied by `--record`)

```
rewrite_required = any(sentence.understood is false)

verdict = "fail"               if rewrite_required or not summary_matches_concept
        = "pass_with_warnings" if any(not can_picture or not subject_clear or not connects
                                      or unnecessary_complexity) or open_questions
        = "pass"               otherwise
```

The schema enforces the core: a passing review cannot contain an `understood: false` sentence or `rewrite_required: true`.

**Judging `summary_matches_concept`** (your call, not the listener's): compare the summary with `story.central_concept`.

| Listener summary | Concept | Match? |
|---|---|---|
| "Heavy and light things fall together without air; air slows the feather." | "Which lands first, and why does it change on the Moon?" | yes |
| "An astronaut dropped stuff on the Moon." | same | **no**: premise only, no answer |
| "Feathers are lighter so they fall slower." | same | **no**: the wrong cause stuck |

When unsure, record `no`. A rewrite costs minutes; a confused video costs the whole production.

## 4. Reading the results

| Pattern | Likely cause | Send to script-writer as |
|---|---|---|
| `subject_clear: false` after a pronoun | "it" or "they" points to two things | Name the noun again |
| `connects: false` | A jump in place, scale or time with no bridge | Add a bridge word or a picture cue ("On the Moon…") |
| `unnecessary_complexity: true` | Two ideas or a stacked clause | Split the sentence |
| `can_picture: false` | An abstract statement | Rewrite as an event; or the storyboard must carry it with a device (then note it for the storyboard-director) |
| Wrong `pictured` | Ambiguous noun or homograph | Use a more concrete word |
| Open question about the payoff | The ending doesn't fully answer the hook | Story-director / script-writer: fix the payoff line |

## 5. Human listener variant

A human (the user or a friend) can replace the subagent. Use `--listener human` when they read the packet, or `--listener audio_playback_human` when they listen to a TTS take.

Brief for the human, verbatim:

> "I'll read (or play) a short video narration, one sentence at a time, once. After each sentence, tell me: did you get it straight away, what did you picture, and was anything confusing? At the end, tell me in one sentence what it was about."

Fill the listener JSON from their answers (same format as the subagent), then `--record` it. Record their words, not your interpretation.

## 6. Example (demo-hammer-feather)

The packet has 8 lines (`s01.1 … s04.2`). The fixture review has every sentence understood, the summary matching the concept, and one open question ("Was the Moon drop real or an animation?"). Under the rules in §3, an open question gives `pass_with_warnings`. The fixture predates the recorder and shows `pass`. A re-record would show `pass_with_warnings`, with the open question listed for the user.
