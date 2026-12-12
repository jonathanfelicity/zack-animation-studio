# Camera Moves — purpose, timing and Blender implementation

Each `movement.type` value in `plans/shots.json`, how to time it, how it maps to the `start` / `end` camera keys, and how the build's camera pass implements it. Identifiers were verified on Blender 5.2.2 (2026-12-12): `DAMPED_TRACK`, `TRACK_TO`, `FOLLOW_PATH` constraints; `dof.focus_object`; channelbag F-Curves; the `NOISE` F-Curve modifier; timeline marker `.camera` binding; curve `use_path`, `eval_time`, `path_duration`.

## Mapping `shots.json` → Blender (camera pass contract)

| shots.json | Blender |
|---|---|
| shot `id` `sNN_shMM` | camera object `sNN__cam__shMM`, aim empty `sNN__cam__shMM_target` |
| `start_s` | marker at `frame_at(start_s)`, `marker.camera = cam`, first key frame |
| `end_s` | last key at `frame_at(end_s) - 1` (the next shot owns the cut frame) |
| `start.position` / `end.position` | keyframes on `cam.location` |
| `start.look_at` / `end.look_at` | keyframes on the target empty location (vec3), or the empty parented / copy-located to the named object (string) |
| `lens_mm` / `start.lens_mm` / `end.lens_mm` | keys on `cam.data.lens` |
| `roll_deg` | `TRACK_TO` has no roll; for roll use `DAMPED_TRACK` + key the camera's local Z rotation through a parent empty |
| `movement.easing` | key interpolation and easing (see table) |
| `movement.follow_target` | target empty follows the object (Child Of / Copy Location constraint) |
| `movement.shake` | `NOISE` modifier on the camera location F-Curves |
| `dof.focus_target` / `rack_to` | `dof.focus_object`; a rack is two keys on `dof.focus_distance` or swapping focus empties |
| `dof.f_stop` | `dof.aperture_fstop` |

Frame helper: `frame_at(t) = 1 + round(t * fps)` (scene-local frames start at 1).

Aim: use **`DAMPED_TRACK` (track axis `TRACK_NEGATIVE_Z`)** to the target empty. Use `TRACK_TO` (`TRACK_NEGATIVE_Z`, `UP_Y`) when the horizon must stay level automatically.

## Easing (`movement.easing`)

| Value | Keyframes | Feel |
|---|---|---|
| `linear` | `interpolation = 'LINEAR'` | mechanical; use for drones and constant-speed tracks |
| `ease_in` | `BEZIER`, `easing = 'EASE_IN'` | starts slow, ends fast: builds into a cut |
| `ease_out` | `BEZIER`, `easing = 'EASE_OUT'` | arrives and settles: lands on a reveal |
| `ease_in_out` | `BEZIER`, `'EASE_IN_OUT'` (house default) | cinematic, invisible |
| `constant_then_snap` | `LINEAR` to 85% of the shot, then a 4–6 frame `EASE_OUT` jump | comedic or shock emphasis |

Keypoint enum on 5.2: `easing ∈ {AUTO, EASE_IN, EASE_OUT, EASE_IN_OUT}`, `interpolation ∈ {CONSTANT, LINEAR, BEZIER, …}`.

## Movement catalogue

Durations assume 30 fps shorts. "Speed" is camera travel relative to subject size per second.

| `type` | Purpose | Typical duration | Speed / amount | start → end keys | Blender implementation |
|---|---|---|---|---|---|
| `static` | let action play; weight; comedic stillness | 1–3 s (needs subject motion) | none | `start` only | one key; optional 0.003 m micro-drift noise so it doesn't feel frozen |
| `push_in` | focus attention, rising tension, the hook | 2–6 s | 10–25% closer over the shot | same look_at, position moves along the view axis | keyed location, ease_in_out; lens fixed |
| `pull_out` | reveal context, scale, resolution | 3–7 s | 30–300% further | position moves back (and often up) | keyed location; widen lens 10–20% at the end for extra reveal |
| `pan` | follow lateral action, survey | 1.5–4 s | ≤ 30°/s (faster strobes on phones) | position fixed, look_at moves sideways | key the target empty, camera DAMPED_TRACKs it |
| `tilt` | follow vertical action (a drop, a rocket) | 1–3 s | match the subject | position fixed, look_at moves vertically | key the target empty; or the target follows the falling object |
| `dolly` | move toward or away, alongside depth | 2–5 s | slow | like push_in/pull_out but tracking a subject's distance | keyed location; target follows subject |
| `truck` | lateral move parallel to the subject; parallax | 2–5 s | 0.3–1 m/s at human scale | position moves sideways, look_at moves in parallel | key both camera and target |
| `orbit` | showcase an object, a moment of wonder | 3–8 s | 15–45° total in shorts | positions on an arc around look_at | parent the camera to an empty at the subject, key the empty's Z rotation; camera tracks the subject |
| `crane` | vertical sweep, god's-eye to ground, reveals | 3–6 s | large vertical change | position high → low (or low → high), look_at stays on subject | keyed location (or Follow Path on a curve for an arc) |
| `track` | ride along with a moving subject | duration of the action | match subject speed | `follow_target` set; start/end are offsets | target empty `COPY_LOCATION` to the subject; camera parented to a rig empty that follows the subject |
| `handheld` | urgency, documentary, panic | any | shake amp 0.005–0.03 m | start (and end) keys + `shake` | `NOISE` modifier: `strength` = amplitude, `scale` ≈ fps / frequency_hz, different `phase` per axis |
| `zoom` | sudden emphasis, "snap zoom", unreal feel | 0.2–1 s (snap) or 2–4 s (creep) | lens ×1.5–3 | `start.lens_mm` → `end.lens_mm`, position fixed | keys on `cam.data.lens` (animates on camera *data*; verified) |
| `rack_focus` | shift attention between two subjects without cutting | 0.5–1.5 s | — | `dof.focus_target` → `dof.rack_to` | key `dof.focus_distance`, or two empties with `focus_object` switched at a constant key |
| `fly_through` | travel through space: inside a body, through clouds, past planets | 3–8 s | fast but eased | path defined by start/end (+ extra points in the build notes) | `FOLLOW_PATH` constraint on a 3D Bezier curve `sNN__cam__shMM_path`; animate `offset_factor` 0 → 1 with `use_fixed_location = True` (verified) |

## Shake (`movement.shake`)

```python
m = fc.modifiers.new("NOISE")          # one per location F-Curve (channelbag; verified)
m.strength = amplitude                 # metres: 0.005 subtle, 0.015 handheld, 0.03 impact
m.scale = fps / max(frequency_hz, 0.1) # frames per noise cycle
m.phase = axis_index * 7.3             # decorrelate x/y/z
# limit to part of the shot:
m.use_restricted_range = True; m.frame_start = f0; m.frame_end = f1
```

House rule: shake is for **impacts** (6–10 frames, decaying) and **panic** beats. Never shake while the narration explains something precise.

## Shot switching inside a scene

One camera object per shot. Bind with markers (verified on 5.2: `scene.frame_set(f)` switches `scene.camera` at the marker):

```python
m = scene.timeline_markers.new(shot_id, frame=frame_at(shot.start_s))
m.camera = cam
```

The first shot's camera is also set as `scene.camera`. Cuts happen exactly on marker frames, which keeps cut timing frame-accurate and editable from JSON.

## Timing to narration and beats

- Shot boundaries come from `plans/timeline.json` sentence times. Cut **on** a sentence start or within 3–6 frames before it, never mid-word.
- The camera move peaks on the stressed word. Ease the push to land 2–4 frames after the stressed word starts.
- Reveals finish **before** the line that names what is revealed. The viewer sees it, then hears it.
- The last shot of a scene ends at the scene duration from the timeline (±1 frame). `studio.py validate` checks contiguity.

## Motion comfort on phones

- Pans and orbits faster than ~30°/s judder at 30 fps. Add motion blur (`render.use_motion_blur = True`, `motion_blur_shutter` 0.5) on fast moves, or slow down.
- Avoid simultaneous zoom + push (the "vertigo" dolly zoom) except as a deliberate one-off.
- Keep the horizon level unless the shot is `dutch` or a deliberate roll.
