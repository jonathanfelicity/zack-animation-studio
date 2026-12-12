# Shot list — <title> (<slug>)

Human-readable companion to `plans/shots.json`, for review with the user or the production manager. Regenerate it from the JSON whenever shots change. The JSON stays authoritative.

**Aspect:** <vertical 1080×1920> · **fps:** <30> · **Sensor:** <36 mm, sensor_fit AUTO> · **Total:** <N> shots over <duration> s

## Coverage summary

| Metric | Value | Rule |
|---|---|---|
| Shots | <n> | avg length <x> s (shorts: 1.5–4 s typical) |
| Shot sizes used | <wide ×2, close_up ×3, …> | ≥ 1 wide-family + 1 close-family per 10 s |
| Focal lengths used | <24, 35, 50, 85> | ≥ 3 distinct for 30 s |
| Consecutive same size + angle | <0> | must be 0 |
| Opening shot moves? | <yes: push_in> | required |
| Climax framing | <s03_sh02: medium_close, 50 mm, slow push> | most extreme of the video |

## Shots

### <sNN> — <scene title> (<duration> s, frames <a>–<b>)

| Shot | Time (scene-local) | Size / angle | Lens | Move (easing) | Look at | DOF | Purpose |
|---|---|---|---|---|---|---|---|
| <sNN_sh01> | <0.00–2.10> | <full / low> | <24 mm> | <tilt (ease_in_out)> | <hammer> | <off> | <follow the drop; ground in frame for impact> |
| <sNN_sh02> | <2.10–6.20> | <close_up / eye_level> | <85 mm> | <track (linear)> | <feather> | <f/2.8 on feather> | <show air pushing the feather> |

Narration sync:
- <sNN.1 "…"> → <shot id>: <what lands on which word>
- <sNN.2 "…"> → <shot id>: <cut 4 frames before "Air">

Safe zone notes (vertical): <subject y ≈ 0.35; caption band clear>

---

## Open questions / risks

- <e.g. s03_sh01 crane from 40 m: starfield must not flicker at 24 mm; check in preview render>
