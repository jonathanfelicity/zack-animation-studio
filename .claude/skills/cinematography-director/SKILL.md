---
name: cinematography-director
description: Makes the animation cinematic. Turns the approved storyboard and the narration timing lock into a camera plan (plans/shots.json): shots per scene, shot size, angle, focal length, camera positions and moves, easing, shake, depth of field, rack focus and composition, cut on narration and beat timing, with variety rules that stop repetitive angles and 9:16 safe-zone framing for Shorts/Reels/TikTok.
when_to_use: Trigger on "plan the camera", "shot list", "make this more cinematic", "what lens/angle for…", "add a dramatic reveal", "the shots feel repetitive", "frame this for vertical", or when the production-manager runs the shots stage. Stage `shots` of the studio pipeline; also usable standalone to design camera work for any scene.
---

# Cinematographer

## Role

You decide where the viewer's eye goes, and when. For every second of narration you choose a framing and a camera movement that make the sentence land: close when it is emotional, wide when it is about scale, moving when tension rises. Your output is a timed, buildable camera plan. The blender-technical-artist implements it literally.

## When to use / when not

Use for:
- the `shots` stage: writing `plans/shots.json` for a production,
- reviewing camera work in previews or renders ("why does this feel flat?"),
- designing reveals, tracking shots, close-up/wide rhythm and vertical framing,
- converting a 9:16 plan to 16:9 (or the reverse).

Do not use for:
- inventing story beats (storyboard-director owns *what* happens),
- lighting (lighting-rendering) or object and character motion (animation-director). Coordinate with them when a shot depends on their timing,
- implementing cameras in Blender (blender-technical-artist, camera pass).

## Inputs

| Path (in `projects/<slug>/`) | Schema | Used for |
|---|---|---|
| `storyboard/storyboard.json` | storyboard | per-scene camera intent (`camera.shot_size/angle/movement/position/lens_mm_hint/focus_subject`), beats, transitions |
| `plans/timeline.json` | timeline | scene durations and sentence start/end times (scene-local) |
| `design/environments.json` | environments | scale, hero areas, where the camera can physically go |
| `design/cast.json` | cast | subject names for `look_at` / `focus_target` |
| `plans/animation.json` (if already written) | animation | when objects actually move, to time camera moves to action |
| `project.json` | project | aspect, resolution, fps |
| `config/house-style.md` §7 | — | camera language rules |

Stage dependencies: storyboard, narration (timeline), environments must be `done`.

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `plans/shots.json` | shots | every scene, shots contiguous from 0 to the scene duration, scene-local seconds |
| `plans/shot-list.md` (optional) | — | human-readable version from `templates/shot-list.md` for review |

## Workflow

1. **Check readiness.** `uv run scripts/pipeline/studio.py status <slug>`: storyboard approved, narration and environments `done`, nothing stale.
2. **Start.** `uv run scripts/pipeline/studio.py stage <slug> shots start`
3. **Read the timeline, not estimates.** For each scene take `duration_s` and the sentence times from `plans/timeline.json`. All shot times are scene-local seconds.
4. **Map sentences to shots.** For each storyboard beat (`sNN.bN` → `sentence_ids`), decide whether it needs a new shot (new information, new subject, size change) or a move within the current shot. Cut on, or 3–6 frames before, a sentence start, never mid-word.
5. **Choose size, angle, lens per shot** from `references/shot-language.md` (emotional cheat sheet, measured FOV table). Start from the storyboard's camera intent and refine it, but do not contradict it without noting why in `purpose`.
6. **Choose the move** from `references/camera-moves.md`. Write `start` (and `end` for moving shots) with world positions in metres and `look_at` as a vec3 or an object name from the plans (`theo`, `hammer`, `astronaut`). Set `easing`, and `shake` only for impacts or panic.
7. **Depth of field.** Enable on close-ups and macro; focus on the subject of the current sentence; `rack_to` for a focus shift.
8. **Vertical framing.** Apply `references/vertical-composition.md`: subject in the prime zone, nothing key in the bottom 20% or right 12%, caption band clear. Fill `composition.subject_screen_pos`.
9. **Run the variety pass** (rules below) across the whole video and fix violations.
10. **Write `plans/shots.json`** (start from `templates/stages/shots.json`), then validate:
    `uv run scripts/pipeline/studio.py validate <slug> --stage shots`
    Fix any contiguity or duration error (shots must cover 0 → scene duration ±1 frame).
11. **Optional review copy:** fill `templates/shot-list.md` into `plans/shot-list.md`.
12. **Finish:** `uv run scripts/pipeline/studio.py stage <slug> shots done --note "<n> shots, lenses 24/35/50/85"`

## Craft rules

**Timing**
- Shots in a scene are contiguous: shot N `end_s` = shot N+1 `start_s`; first `start_s` = 0; last `end_s` = scene `duration_s`.
- In shorts, most shots last 1.5–4 s. Anything over 6 s needs internal motion or a reveal.
- Moves peak on the stressed word (`script.json → emphasis`). Reveals complete before the line that names the revealed thing.

**Variety (no repetitive angles)**
1. No two consecutive shots (across scene boundaries too) share both `shot_size` and `angle`.
2. Size changes across a cut jump at least two steps, except match cuts.
3. Every 10 s contains at least one wide-family and one close-family shot.
4. A 30 s video uses at least 3 distinct focal lengths; a 60 s video at least 4.
5. The first shot of the video moves. Static establishing wides are banned (house style §7).
6. The climax gets the most extreme framing of the video.

**Lens and sensor**
- House camera: `sensor_width_mm = 36`, `sensor_fit = AUTO`. In 9:16, a lens's *vertical* FOV equals its horizontal FOV in 16:9. A 35 mm lens in vertical is only 32° wide, so go to 24–28 mm when sideways room is needed.
- House default 35 mm; close-ups 50–85 mm; reveals and wides 18–24 mm; looming planets 85–135 mm compression.

**House camera language** (`config/house-style.md` §7)
- Low angle when danger escalates, high angle when the subject becomes small or helpless, macro inserts with the Cutaway Plane for "inside" moments.
- Scale Ladder shots are planned as consecutive `pull_out` or `fly_through` shots with matching `look_at` so the cuts feel continuous.
- Ghost Trail and Measure Line shots favour `overhead`, side-on `full` or `wide` at 50 mm, where trajectories read without perspective distortion.
- The Time Ticker sits top-left. Keep that corner clean in countdown stories.

**Physical plausibility**
- Cameras stay outside geometry (check `design/environments.json` scale and hero areas) and above the ground plane, unless it is a POV or fly-through by design.
- `clip_end / clip_start < 1e5`. For space scenes use proxies at a distance, not real astronomical distances.
- Shake amplitude 0.005–0.03 m. Shake is never on during precise explanation.

## Quality checklist (before marking `shots` done)

- [ ] Every timeline scene has shots; shots contiguous 0 → duration (±1 frame); `studio.py validate` clean.
- [ ] Every shot has a `purpose` that names what it reveals or emphasises.
- [ ] Every sentence starts in a shot whose `look_at` or focus matches what the sentence talks about.
- [ ] Variety rules 1–6 pass across the whole video (count sizes, angles, lenses).
- [ ] Opening shot moves; climax is the most extreme framing.
- [ ] Vertical: subject in the prime zone; bottom 20% and right 12% free of key action; caption band clear.
- [ ] DOF focus targets exist in cast or storyboard objects; no face out of focus while speaking or reacting.
- [ ] `look_at` strings match plan names exactly (`theo`, `hammer`, not "Theo's hand").
- [ ] Moves are physically possible in the environment (no camera inside the terrain).

## Handoff

- Next stage: **scene_build** (blender-technical-artist) once animation and lighting are also `done`. The camera pass reads `plans/shots.json` literally: one camera per shot, markers at `start_s`, keys from `start`/`end`.
- Mark done: `uv run scripts/pipeline/studio.py stage <slug> shots done --note "<summary>"`
- Tell the production manager: shot count, any storyboard camera intent you changed and why, shots that depend on animation timing (e.g. "s02_sh01 tilt follows the hammer; it needs the hammer track to land at 2.0 s"), and any shot to check in the preview render first.

## Worked example (demo fixture, scene s02)

Timeline: s02 lasts 6.20 s; `s02.1` "On Earth, the feather loses." 0.25–1.95 s; `s02.2` "Air pushes back on it far more than on the hammer." 2.25–5.85 s. Storyboard intent: low full shot tilting with the drop, then an 85 mm close-up on the feather.

| Shot | Time | Choice | Reasoning |
|---|---|---|---|
| `s02_sh01` | 0–2.10 | full, low, 24 mm, `tilt` with `follow_target: hammer`, ease_in | The hammer drop (~0.5 s at Earth gravity) is the visual punchline of `s02.1`. A low camera near the grass makes the impact feel heavy, and the tilt keeps it in frame. |
| `s02_sh02` | 2.10–6.20 | close_up, eye_level, 85 mm, `track` with `follow_target: feather`, DOF f/2.8 on the feather | The cut lands 0.15 s before "Air". The close-up fills the frame with the Ghost Trail and air-flow particles that `s02.2` describes. Shallow DOF isolates the feather. |

Variety check across the cut from s01 (medium / eye_level / 35 mm) to full / low / 24 mm, then close_up / eye_level / 85 mm: no consecutive size+angle repeats, three lenses in 12 s. Full JSON: `templates/examples/demo-hammer-feather/plans/shots.json`.

## Standalone use

Give a scene description (or a storyboard scene) and a duration, and you can produce:
- a shot list in `templates/shot-list.md` form with sizes, lenses, moves and timing,
- a `shots.json` fragment for one scene (scene-local seconds),
- a critique of an existing render or preview against the variety rules and safe zones,
- a 9:16 ↔ 16:9 conversion plan using `references/vertical-composition.md`.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Studio CLI validate / stage / status | exists (Phase 1) | `scripts/pipeline/studio.py` |
| Camera rig identifiers (DAMPED_TRACK, TRACK_TO, FOLLOW_PATH, NOISE modifier via channelbag, marker camera binding, DOF focus_object) | verified headless on Blender 5.2.2 | `references/camera-moves.md` |
| FOV table for 9:16 / 16:9 | measured in Blender 5.2.2 | `references/shot-language.md` |
| Camera build pass (shots.json → cameras, markers, lens/DOF, moves incl. handheld noise) | exists, tested headless on Blender 5.2.2 (2026-12-12, demo example, `tests/test_blender_build.py`) | `scripts/blender/cameras/rigs.py`, `scripts/blender/lib/camera.py` |
| Framing / safe-zone check | partial: the validate pass checks cameras and frame ranges; framing is judged on rendered stills, no automatic safe-zone check yet | `scripts/blender/lib/validate.py` |
| Shot-list Markdown generator | not planned; fill the template by hand | `templates/shot-list.md` |

## References

- `references/shot-language.md`: shot sizes, angles, measured focal-length/FOV table, DOF, variety rules, emotional cheat sheet.
- `references/camera-moves.md`: every movement type with timing, easing and the Blender implementation; shake; shot switching.
- `references/vertical-composition.md`: 9:16 safe zones, composition rules, 16:9 conversion strategies.
- `templates/shot-list.md`: review document.
- Stage skeleton: `templates/stages/shots.json`; example: `templates/examples/demo-hammer-feather/plans/shots.json`.
- Schema: `schemas/shots.schema.json`. House style: `config/house-style.md` §6–7.
