# Animation Blocking Notes: <project slug>

> Working notes written *before* `plans/animation.json`, one block per scene. Save as `projects/<slug>/plans/animation_notes.md`. The JSON is authoritative; these notes explain the intent so reviewers and later revisions understand why.

Sources: `storyboard/storyboard.json` (beats, animation list), `plans/timeline.json` (scene duration and sentence times), `script/script.json` (emphasis words), `design/cast.json` (who, states), `plans/shots.json` if it already exists (what the camera sees).

---

## Scene <sNN>: <scene title>

| Item | Value |
|---|---|
| Scene duration (timeline) | <s> s (<frames> frames at <fps>) |
| Environment / ground height | <env ref>, ground z = <m> |
| Characters (cast refs) | <theo, …> |
| Objects | <hammer, …> |
| Gravity | Earth 9.81 / Moon 1.62 / other <g> |
| Largest face size on screen | <shot size → faces readable? yes/no> |

### Sentence → beat → peak

| Sentence | Time (scene-local) | Stressed word | Beat | Action peak at | Track(s) |
|---|---|---|---|---|---|
| <sNN.1> | <start–end> | "<word>" | <sNN.b1> | <t_s> | <sNN_t01, …> |
| <sNN.2> | | | | | |

### Key poses (pose-to-pose characters)

| t (s) | Character | Pose / expression | Notes |
|---|---|---|---|
| 0.00 | <theo> | <stand_neutral / curious> | <…> |

### Physics and procedural motion

| Track | Recipe / kind | Params | Expected result | Licence notes (slow-mo, compression) |
|---|---|---|---|---|
| <sNN_t03> | ballistic_fall | g = <g>, drop_height_m = <h>, time_scale = <1.0> | lands at <t> s | <none / "half speed: written in notes"> |

### Secondary motion and environment life

- <breathing idle, blinks every 2–5 s, grass sway, star twinkle, dust drift …>

### Motion-gap check

- Longest stretch with nothing moving (camera excluded): <s> (must be ≤ 1.0 s unless it's a written dramatic freeze)

### Continuity in and out

- Enters from previous scene: <positions, held objects, expression>
- Exits to next scene: <positions, held objects, expression> → must match <sNN+1>

### Risks / open questions

- <e.g. clip clips through the big head → additive fix; storyboard beat timing conflicts with physics → resolved by …>
