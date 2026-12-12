# Shot Language — sizes, angles, lenses, depth of field

Shot size, angle and focal length together say *how the viewer should feel*. Choose them per shot from the story beat, never by habit. Every value below maps to fields in `plans/shots.json` (`shot_size`, `angle`, `lens_mm`, `dof`).

## Shot sizes (`shot_size` enum)

| Value | Frames | Use it to | Vertical 9:16 note |
|---|---|---|---|
| `extreme_wide` | Environment dominates, subject tiny or absent | establish scale, isolation, "where are we" | Subject in the upper half reads as small and fragile |
| `wide` | Whole subject plus lots of surroundings | geography, relation to hazards | Strong for falls and drops: vertical space is the story |
| `full` | Head to toe, a little room | body action: jump, fall, walk | Natural for 9:16, since a standing human fills the height |
| `medium` | Waist up | gesture plus face, explaining | House default for Theo talking or holding things |
| `medium_close` | Chest up | reaction with context | Good bridge between action and emotion |
| `close_up` | Face, or one object filling the frame | emotion, the key detail | The workhorse of shorts: readable on a phone |
| `extreme_close_up` | Eyes, fingertip, a single part | tension peak, the decisive detail | Use once or twice per video, not more |
| `macro` | Tiny real-world scale made huge | "inside" moments, cells, droplets, mechanisms | Pair with the Cutaway Plane |
| `pov` | Through the subject's eyes | immersion, "you are falling" | Add slight shake; keep horizon clues |
| `overhead` | Straight down | patterns, maps, trajectories | Great for the Measure Line and Ghost Trail |

## Angles (`angle` enum)

| Value | Effect | House usage |
|---|---|---|
| `eye_level` | neutral, honest | explanation beats, the default |
| `low` | subject powerful, threat looming | danger escalation, big objects, hero moments |
| `high` | subject small, vulnerable | helplessness, "you're in trouble" beats |
| `birds_eye` | detached, analytical | maps, trajectories, scale |
| `worms_eye` | overwhelming size | towering planets, waves, buildings |
| `dutch` | unease, disorientation (roll 8–20°) | short bursts only: shock, sickness, spinning |
| `over_shoulder` | puts the viewer with the subject | looking at a threat or a discovery |

## Focal length on a 36 mm sensor: measured in Blender 5.2.2

Field of view (horizontal × vertical, degrees) measured with `camera.view_frame()` at 1080×1920 and 1920×1080. `sensor_width = 36`.

| Lens (mm) | 9:16, `sensor_fit=AUTO` (house) | 9:16, `sensor_fit=HORIZONTAL` | 16:9, `AUTO` | Character / use |
|---|---|---|---|---|
| 14 | 71.7 × 104.3 | 104.3 × 132.7 | 104.3 × 71.7 | extreme distortion, cockpit/POV gags only |
| 18 | 58.7 × 90.0 | 90.0 × 121.3 | 90.0 × 58.7 | big environments, dramatic perspective |
| 24 | 45.7 × 73.7 | 73.7 × 106.3 | 73.7 × 45.7 | wides, crane reveals, low-angle drama |
| 35 | 32.3 × 54.4 | 54.4 × 84.9 | 54.4 × 32.3 | **house default**: natural, slightly wide |
| 50 | 22.9 × 39.6 | 39.6 × 65.2 | 39.6 × 22.9 | mediums, objects, honest perspective |
| 85 | 13.6 × 23.9 | 23.9 × 41.3 | 23.9 × 13.6 | close-ups, flattering faces, shallow DOF |
| 135 | 8.6 × 15.2 | 15.2 × 26.7 | 15.2 × 8.6 | compression, a distant planet looming over the horizon |

**Why it matters for vertical:** with `sensor_fit = AUTO` the 36 mm sensor maps onto the frame's longer side, which is the *height* in 9:16. A 35 mm lens therefore gives only 32° horizontally in vertical, the same horizontal view a ~62 mm lens gives in 16:9. Rules:

- The house keeps `sensor_fit = AUTO` and `sensor_width = 36` (shots.json `sensor_width_mm`). Lens numbers then mean the same *vertical* coverage in 9:16 as horizontal coverage in 16:9.
- When a vertical shot feels cramped sideways, go wider (24–28 mm), not further away. Distance changes perspective, focal length changes coverage.
- To deliver one scene in both aspects (see `vertical-composition.md`), plan the 16:9 frame first. The vertical crop then uses the same lens with `sensor_fit = HORIZONTAL` for an identical horizontal FOV. Never mix fits inside one aspect delivery.

## Depth of field (`dof`)

Blender: `cam.data.dof.use_dof`, `dof.focus_object` (aim at the shot's `_target` empty or a character bone via `focus_subtarget`), `dof.aperture_fstop` (all verified on 5.2).

DOF depends on real scale: at 1 BU = 1 m, a real-world f-stop gives real-world blur.

| Situation | f-stop start | Result |
|---|---|---|
| Wide or extreme_wide establishing | DOF off, or f/11+ | everything readable |
| Medium on Theo | f/4 – f/5.6 | background soft but recognisable |
| Close-up face or object | f/2 – f/2.8 | background melts; subject pops on a phone |
| Macro / "miniature" feel | f/1.2 – f/2 at macro distances | strong falloff, which sells tiny scale |
| Tilt-shift "diorama" wide (house look) | f/0.8 – f/1.4 on a 50–85 mm wide shot, focus on the hero area | the world reads as a miniature; use for scale shots |
| Rack focus (`rack_to`) | f/1.8 – f/2.8 | must have a visible focus shift between two depths ≥ 1 m apart |

Rules:
- Focus is always on the subject of the current narration sentence. If the narration says "the feather", the feather is sharp.
- Never let a face be out of focus while it speaks or reacts.
- Shallow DOF hides cheap backgrounds, but do not use it to hide the environment the story is about.
- EEVEE DOF is fast; Cycles DOF adds noise, so raise samples when f-stop < 2.

## Variety rules (enforced by review; summary in SKILL.md)

1. **No two consecutive shots share both shot size and angle.** Change at least one, ideally size.
2. **Size jumps of at least two steps across a cut** (wide → close_up, not wide → full) unless it is a match cut.
3. **Within any 10 seconds:** at least one wide-family (`extreme_wide`, `wide`, `full`) and one close-family (`close_up`, `extreme_close_up`, `macro`) shot.
4. **Lens spread:** across a 30 s video use at least three focal lengths from different rows of the table.
5. **The opening shot moves** (push_in, crane, track, fly_through) and is not an establishing static wide.
6. **Climax shot** gets the most extreme framing of the video (tightest close-up, lowest angle or widest reveal), chosen deliberately.
7. **The 180° rule** holds within a scene: keep the camera on one side of the action line between the subject and what it looks at, unless a cut deliberately reorients (state it in `purpose`).
8. **Screen direction continuity:** a falling or moving object keeps the same screen direction across cuts in the same scene.
9. **A shot earns its length.** In shorts most shots last 1.5–4 s; a shot over 6 s needs internal movement (camera or subject) or a reveal.

## Emotional cheat sheet

| Beat purpose (storyboard/script) | First choice | Alternative |
|---|---|---|
| hook | push_in or fly_through on a close_up / medium, low angle | smash into an extreme_close_up |
| setup | medium or full, eye_level, 35–50 mm | overhead with a Measure Line |
| escalation | tighter each shot, angle drifting low | handheld shake increasing |
| reveal | crane or pull_out to a wide/extreme_wide, 18–24 mm | rack focus from foreground to the reveal |
| twist | sudden size change (smash cut), dutch for one beat | |
| climax | most extreme framing of the video | slow motion with a static close_up |
| resolution | pull_out, eye_level, longer shot, settled | overhead, calm |
| loop | mirror the opening framing | |
