# Standard Expressions and Poses

One shared vocabulary so that storyboards, animation plans and rigs all use the same names. Shape-key names are **exact strings**: animation tracks reference them (`animation.json → tracks[].shape_key`) and the build script looks them up by name.

## 1. Facial shape keys

`Basis` is the neutral face. All keys are authored at full strength (1.0 = the 120–130% house exaggeration). Animate values from 0 to 1. Values above 1 are not allowed (they break the mesh).

### 1.1 Expression keys (whole face)

| Key | Reads as | Main features (brows / eyes / mouth) | Min hold on phone | Typical use |
|---|---|---|---|---|
| `neutral` | calm | — (alias of Basis; no key needed) | — | default |
| `curious` | "hmm, what's this?" | one brow up (L), eyes slightly wider, lips pursed sideways | 0.5 s | posing the question, hooks |
| `smile` | warm, pleased | brows relaxed, lower lids up, corners up, lips closed | 0.5 s | resolution, payoff |
| `grin` | delighted, cheeky | as smile + teeth visible, cheeks raised | 0.4 s | "here's the cool part" |
| `surprise` | "whoa!" | brows high and arched, eyes wide (sclera above iris), jaw dropped | 0.4 s | reveals |
| `awe` | wonder | brows up and inner brows raised, eyes wide, mouth softly open | 0.8 s | scale reveals, space |
| `fear` | danger | inner brows up and pinched, eyes wide, mouth stretched sideways | 0.5 s | escalation |
| `wince` | pain / "ouch" | brows down, eyes squeezed, one mouth corner pulled | 0.3 s | impacts |
| `disgust` | "ew" | nose wrinkled, upper lip raised, brows down | 0.5 s | gross-out facts |
| `anger` | frustration | brows down and in, eyes narrowed, lips pressed | 0.5 s | rare in this genre |
| `sad` | loss | inner brows up, upper lids down, corners down | 0.8 s | sombre endings |
| `thinking` | pondering | brows asymmetric, eyes up and to the side, mouth to one side | 0.6 s | before a reveal |
| `skeptical` | "really?" | one brow down, one up, mouth flat and pulled to one side | 0.5 s | myth vs reality |

### 1.2 Component keys (combine with expressions)

| Key | Range note |
|---|---|
| `blink_L`, `blink_R` | 1.0 = fully closed. Always key both unless winking |
| `brow_up_L`, `brow_up_R` | independent brow raise |
| `brow_down_L`, `brow_down_R` | frown or focus |
| `squint_L`, `squint_R` | lower lid up |
| `eyes_wide` | both upper lids up (combine with surprise or fear) |
| `jaw_open` | jaw drop without lip shape (gasp) |
| `cheek_puff` | holding breath, effort |
| `look_*` | **not** shape keys: eye direction is driven by eye bones or a look-at constraint |

### 1.3 Visemes (optional, only for characters who speak on screen)

Narration is voice-over, so most productions need **no** lip-sync. If a character speaks on camera, use this 9-key set:

| Key | Sounds |
|---|---|
| `vis_rest` | silence |
| `vis_AI` | a, i (open) |
| `vis_E` | e |
| `vis_O` | o |
| `vis_U` | u, oo |
| `vis_MBP` | m, b, p (lips closed) |
| `vis_FV` | f, v (lower lip to teeth) |
| `vis_L` | l, th (tongue up) |
| `vis_WQ` | w, q (rounded) |

Timing comes from ElevenLabs character alignment (narration stage). Mapping text to visemes is a Phase 4+ task. **Not implemented.**

## 2. Expression timing at 30 fps

| Event | Frames | Notes |
|---|---|---|
| Blink | close 2 → closed 1–2 → open 3–4 (6–8 total) | add a blink on head turns and before a reaction |
| Idle blink interval | every 60–150 frames (2–5 s), irregular | never perfectly periodic |
| Expression change (ease in) | 4–8 | faster for shock (3–4), slower for sadness (10–15) |
| Overshoot | 2–3 frames at ~1.05 of the target pose, then settle | only for surprise, grin, fear |
| Hold after change | ≥ 12 frames (0.4 s) | shorter holds don't register on a phone |
| Return to neutral | 8–12 | or blend straight into the next expression |

Keep a **moving hold**: during a held expression, drift one component key by 0.03–0.05 over the hold so the face never freezes.

## 3. Standard poses

Pose names are used in storyboards (`characters[].start_state`), in `character.json → poses` and in pose-library assets. Each pose is defined on the Mixamo skeleton.

| Pose | Description | Silhouette check |
|---|---|---|
| `stand_neutral` | weight on one leg, arms relaxed, slight contrapposto | gap between arms and torso visible |
| `stand_confident` | feet shoulder-width, chest up, hands on hips or one in pocket | elbows out = strong shape |
| `hold_two_objects_up` | both forearms raised forward ~45°, palms up, objects at shoulder height | each object clear of the head |
| `point_forward` | arm fully extended toward the subject, other hand relaxed | finger line points at the subject on screen |
| `present_open` | both palms up and open, slight lean forward ("look at this") | hands clear of the body |
| `shrug` | shoulders up, palms up, head tilted | — |
| `thinking_chin` | one hand at the chin, other arm crossed below the chest | watch head/hand clipping (big head) |
| `hands_on_head` | both hands on the head, elbows wide (disbelief) | elbows define the silhouette |
| `recoil` | torso leaning back, one hand raised defensively, weight on the back foot | strong diagonal |
| `cower` | crouched, arms over the head | compact shape: use for danger |
| `reach` | full-body stretch toward an object, one leg lifted | long diagonal line |
| `kneel_inspect` | one knee down, leaning in to look at the ground | good for low-angle macro shots |
| `look_up_awe` | head tilted back, arms loose, slight backward lean | pairs with the `awe` expression |
| `fall_flail` | airborne, limbs spread, head back | X shape; use with a falling clip |
| `float_spread` | zero-g starfish, slight curl | pairs with `float_bob` |
| `sit_edge` | sitting on an edge, hands on knees | — |

## 4. How expressions read in each shot size (vertical 1080×1920)

| Shot size | Face size on screen | What reads | Implication |
|---|---|---|---|
| extreme_wide / wide | < 40 px | nothing on the face | body pose carries emotion. Use poses from §3 |
| full | 40–80 px | brows and mouth shape only | use expressions at 1.0 and pair with body language |
| medium | 80–200 px | expressions read; blinks barely | standard dialogue-free reaction shot |
| medium_close / close_up | 200–600 px | everything incl. eye direction and blinks | blinks and eye darts become important |
| extreme_close_up | > 600 px | micro-movement, catchlights | needs eye light, clean topology, no intersections |

Rule: **don't spend animation time on faces the camera can't see.** The animation director checks the shot plan before keying faces.
