# Scene Rules

Hard rules (enforced by schema or cross-checks) are marked **[enforced]**. The rest are review rules on the checklist.

## 1. No static beats

- **[enforced]** Every beat has at least one `motion` entry (`character`, `object`, `camera`, `vfx`, `environment`, `text_graphic`).
- A beat whose only motion is `camera` is a **camera-only beat**. Allow at most one per scene, and never for the hook beat or the payoff beat.
- **[enforced, animation stage]** Every scene in `plans/animation.json` has at least one track. Combined with the rule above, a subject always moves.
- "Character stands and listens" is not an action. Minimum character actions: shift weight, look between objects, gesture, react, walk.
- Idle-but-alive is acceptable *only* under a moving subject elsewhere in frame (e.g. Theo watches while the feather drifts). Even then give the idle character breathing plus a head turn.

## 2. Sentence coverage

- **[enforced]** `scene.sentence_ids` equals the script segment's sentence ids, in order.
- **[enforced]** Every sentence id is referenced by at least one beat in its scene.
- A beat may cover two short sentences (≤ 3 s combined) when one continuous action carries both. Prefer one beat per sentence.
- Long sentences (> 4 s) should get two beats, or one beat with a camera move that changes the framing mid-sentence.
- Beat ids: `sNN.b1, sNN.b2, …` in chronological order **[enforced prefix]**.

## 3. Shot variety

| Rule | Shorts (30/60 s) | Long-form |
|---|---|---|
| Consecutive scenes with identical `shot_size` + `angle` | never | never |
| Distinct shot sizes used | ≥ 3 (30 s), ≥ 5 (60 s) | ≥ 6 |
| Static camera scenes | ≤ 1 | ≤ 20% |
| Same camera movement in consecutive scenes | avoid | ≤ 2 in a row |
| Close-up or tighter on the payoff | required | required |

Escalation through camera:
- Curiosity → eye level, medium.
- Danger rising → lower angle, wider lens, closer.
- Helplessness or tininess → high angle or bird's-eye, extreme wide.
- Revelation → slow push-in or rack focus onto the answer.
- Awe → extreme wide with slow pull-out (Scale Ladder).

Lens hints (`lens_mm_hint`, full-frame equivalent, sensor 36 mm):
| Use | mm |
|---|---|
| Extreme wide / environments | 14–24 |
| Wide / full body in space | 24–35 |
| Medium / natural | 35–50 |
| Close-up / portrait | 50–85 |
| Isolation, compressed background, detail | 85–135 |
| Macro inserts | 60–100 with a very close camera and shallow DOF |

## 4. Transition grammar (`transition_out.type`)

| Type | Use when | Duration |
|---|---|---|
| `cut` | Default; continuous action or a new idea | 0 |
| `match_cut` | Shape or motion continues across places (falling hammer on Earth → falling hammer on the Moon); loop endings back to frame 1 | 0 |
| `smash_cut` | Sudden contrast: calm → chaos, loud → silent | 0 |
| `whip_pan` | Energetic jump between places at the same time | 0.2–0.35 |
| `zoom_through` | Scale Ladder steps, going inside things | 0.3–0.6 |
| `morph` | One object becomes another (a ball becomes a planet) | 0.4–0.8 |
| `dissolve` | Time passing, gentle change of place (long-form) | 0.5–1.0 |
| `dip_to_black` | Chapter break or a major time jump; maximum one per short | 0.4–0.8 |
| `none` | Last scene of the video | 0 |

Rules:
- Shorts: ≥ 70% `cut`/`match_cut`/`smash_cut`. Soft transitions slow shorts down.
- The transition duration is taken out of the scene's post-roll. Keep `duration_s ≤ 0.6` in shorts so it fits inside the 0.35 s post-roll plus the next scene's 0.25 s pre-roll.
- Transition type names map to editor implementations (`video-editor/references/ffmpeg-recipes.md`). `whip_pan`, `zoom_through` and `morph` are made *in-camera* in Blender (the shot moves), and the editor makes a hard cut.
- Every transition gets a sound in the sound stage (whoosh plus tick, house style §9).

## 5. Feasibility tiers (`feasibility.tier`)

| Tier | Definition | Examples | Budget |
|---|---|---|---|
| `A_procedural` | Buildable today from bpy primitives, modifiers, procedural materials, simple particles, curves and text. No external assets. | Terrain from displaced grid, planets, simple props (hammer = cylinder + box), Ghost Trail, Measure Line, starfields | Unlimited |
| `B_library_asset` | Needs an existing library asset or a standard downloadable asset: a rigged character (Theo), a Mixamo clip, an MPFB human, a CC0 texture or HDRI | Theo walking, an astronaut figure from MPFB plus a procedural suit | Shorts: fine if the assets exist; else ≤ 2 new B assets per production |
| `C_custom_build` | Needs new modelling, sculpting, rigging or heavy simulation (fluid, cloth, destruction, detailed anatomy, creatures) | Detailed organ set, collapsing building, realistic ocean | Shorts: avoid (flag to the PM); long-form: ≤ 1 per 3 min with a plan |

`risks`: list concrete risks such as "feather flutter may look mechanical", "volumetric dust heavy on EEVEE", "astronaut needs a new suit asset".

## 6. Duration rules per scene

| Format | Scene length | Notes |
|---|---|---|
| 30 s | 4–10 s | 4–5 scenes; the hook scene ≤ 6 s |
| 60 s | 4–10 s | 7–10 scenes |
| 3–10 min | 6–15 s (up to 20 s for a slow reveal) | Scenes over 10 s need ≥ 2 shots or a continuous move with changing framing |

- `estimated_duration_s` = script segment estimate + 0.6 s roll. The real duration comes from the narration timeline. Do not try to make it precise here.
- Visual events must fit: an action that takes 3 s (a fall from shoulder height on the Moon takes ~1.5 s in real time; slow motion stretches it) needs a sentence that is ≥ 3 s, or slow motion.
- Real physics check: falling from height h with gravity g takes t = √(2h/g). Earth 9.81 m/s², Moon 1.62 m/s². From 1.5 m: Earth 0.55 s, Moon 1.36 s. Plan slow motion when the beat needs more time than physics gives.

## 7. Vertical vs horizontal staging

### Vertical 9:16 (1080×1920), the default
```
 ┌───────────────┐  0%
 │ top UI 0–12%  │  keep text/key action out
 │               │
 │ SUBJECT ZONE  │  15–60%: hero subject, faces, the action
 │               │
 │ captions      │  62–70%: caption band, no key action here
 │ bottom UI     │  78–100%: platform UI, nothing important
 └───────────────┘  right edge ~12%: icons, keep clear
```
- Stack action vertically (falls, launches and towers suit 9:16).
- Side-by-side comparisons: place both subjects within the central 70% width, or stack them top/bottom.
- Prefer medium and close shots. Extreme wides read as tiny on phones, so give them one strong silhouette.

### Horizontal 16:9 (1920×1080)
- Use width for travel (tracking left→right reads as forward).
- Side-by-side comparisons work naturally.
- Captions are in the lower third (about 80–88% height). Keep key action above it.

### Both
- If the brief lists both aspects, board for vertical and keep the subject inside the central 9:16 crop of the 16:9 frame (centre-weighted), so one render can serve both. The cinematography-director confirms framing per aspect.

## 8. Scene card completeness

A scene is complete when it answers, for the downstream crafts:
- **Where** (environment ref, time of day) → environment-designer
- **Who and what they do** (characters, actions, start state) → character-designer, animation-director
- **What moves and when** (beats, animation methods) → animation-director
- **How we look at it** (camera intent) → cinematography-director
- **How it feels** (lighting mood) → lighting-rendering
- **What we hear** (sfx cues) → sound-designer
- **How it ends** (transition) → video-editor
- **Can we build it** (tier, risks) → production-manager
