# Animation Principles for 3D Explainers

The classic principles, applied to short-form "what would happen if" videos in the house style (Diorama Realism: physically believable worlds, slightly stylised characters). All timings are at **30 fps**, the studio default.

## 1. The genre's prime directive: motion carries the narration

- **Every sentence has a visual beat, and every beat moves something.** If nothing moves for more than **1.0 s** (camera excluded), the scene is broken. The one exception is a deliberate dramatic freeze, written into the track notes.
- **Action peaks on the stressed word.** Use `script.json → sentences[].emphasis` and the sentence times in `plans/timeline.json`. Start the action so its *peak* (impact, reveal, pose hit) lands on the stressed word. A peak 2–4 frames early reads as "the picture causes the words"; a late peak feels laggy.
- **Physics first, exaggeration second.** Falls, orbits and impacts use real equations (`procedural-actions.md`). Exaggerate *timing around* the physics (anticipation, holds, slow motion), not the physics itself. Any slow motion or time compression is written in the track notes.
- **One idea per frame.** If two things move, one leads and the other supports (secondary action), never two equal motions competing.

## 2. The principles, adapted

| Principle | In this studio | Typical numbers (30 fps) |
|---|---|---|
| **Timing** | Matches physics and the narration rhythm | see §3 |
| **Spacing / easing** | Objects under force accelerate (falls: spacing grows each frame). Characters ease in and out. Machines may move linearly | Bezier `AUTO_CLAMPED` handles for characters; `LINEAR` baked keys for physics |
| **Anticipation** | Before every deliberate action: a counter-move | 4–8 frames, 10–20% of the action's amplitude |
| **Squash and stretch** | Soft objects only (balls, droplets, jelly, cartoony props). **Not** on humans or rigid objects such as hammers | volume-preserving: sx = sy = 1/√sz; squash sz 0.7–0.85 on contact |
| **Follow-through and overlap** | Hair, jacket hems, antennae and loose straps settle after the body stops | 4–10 frames lag; 1–2 overshoots |
| **Arcs** | Hands, heads and thrown objects move on arcs, never straight lines | check with motion paths |
| **Secondary action** | Blinks, breathing, a hand adjusting while the main action happens | must not steal focus |
| **Staging** | The action is readable in silhouette from the shot's camera | check in the shot camera, not the viewport |
| **Exaggeration** | Expressions at 120–130%; body poses pushed 10–20% past natural | never on physical quantities |
| **Solid poses** | Every key pose passes the silhouette test | see character-designer `design-language.md` §2 |
| **Appeal** | Clear, confident motion; nothing floaty unless the story is zero-g or underwater | — |
| **Straight-ahead vs pose-to-pose** | Pose-to-pose for characters (key poses on beats, then breakdowns). Straight-ahead/procedural for physics, particles and simulations | — |

## 3. Timing tables (30 fps)

### 3.1 Face and head

| Action | Frames | Seconds |
|---|---|---|
| Blink (close 2, closed 1–2, open 3–4) | 6–8 | 0.20–0.27 |
| Idle blink interval | 60–150, irregular | 2–5 |
| Eye dart (saccade) | 2–3 | 0.07–0.10 |
| Head turn 45–90° | 6–12 (eyes lead by 2–3) | 0.2–0.4 |
| Expression change | 4–8 (shock 3–4, sadness 10–15) | 0.13–0.27 |
| Readable hold after a change | ≥ 12 | ≥ 0.4 |

### 3.2 Body

| Action | Frames | Notes |
|---|---|---|
| Gesture (point, raise an object) | anticipation 4–6 → action 6–10 → overshoot 2–3 → settle 4–6 | ~0.6–0.8 s total |
| Surprise reaction | dip 3–4 → pop 4–6 → hold 12–24 → settle 6–10 | combine with the `surprise` shape key |
| Walk cycle (normal) | 30 frames per cycle (15 per step) | ~1.3–1.4 m/s; stride ≈ 0.7 m per step |
| Brisk walk | 24 per cycle | ~1.7 m/s |
| Run | 16–20 per cycle (8–10 per step) | 3–5 m/s |
| Sneak | 40–48 per cycle | — |
| Jump (standing) | crouch 6–8 → takeoff 2–3 → airtime by physics → land/compress 3–4 → recover 6–8 | airtime = 2√(2h/g); h = 0.5 m on Earth → 0.64 s = 19 frames |
| Breathing idle | one breath every 3.5–5 s | chest rotation ~1.5° or torso scale 1.5% |

### 3.3 Falls and gravity (no air resistance), t = √(2h/g)

| Drop height | Earth (g 9.81) | Moon (g 1.62) | Mars (g 3.71) | Jupiter (g 24.79)* |
|---|---|---|---|---|
| 0.5 m | 0.32 s · 10 f | 0.79 s · 24 f | 0.52 s · 16 f | 0.20 s · 6 f |
| 1.0 m | 0.45 s · 14 f | 1.11 s · 33 f | 0.73 s · 22 f | 0.28 s · 9 f |
| 1.6 m | 0.57 s · 17 f | 1.41 s · 42 f | 0.93 s · 28 f | 0.36 s · 11 f |
| 10 m | 1.43 s · 43 f | 3.51 s · 105 f | 2.32 s · 70 f | 0.90 s · 27 f |
| 100 m | 4.52 s · 135 f | 11.1 s · 333 f | 7.34 s · 220 f | 2.84 s · 85 f |

\* Jupiter has no surface. The 24.79 m/s² value is the gravity at the 1-bar cloud level and is useful for "what if" comparisons only. On Earth, real falls longer than a few metres are slowed by air (a human's terminal velocity is ~50–55 m/s belly-down), so long Earth falls need drag (see `procedural-actions.md`, `flutter_fall`/drag notes). The 1.6 m Moon value (1.41 s) was checked against the tested recipe code.

### 3.4 Impacts and settles

| Event | Frames |
|---|---|
| Rigid object hitting the ground: contact → tiny rebound → rest | contact 0, rebound peak 3–5, rest 8–12 |
| Soft-object squash on contact | 1–2 frames squash, 2–3 recover |
| Camera shake on a heavy impact | 6–15 frames, decaying (cinematography-director owns camera shake) |
| Dust puff (Earth, air) | billows 0.5–1.5 s, rises, drifts |
| Dust puff (Moon, vacuum) | no billowing: particles fly in clean parabolas, all fall back; airtime by g = 1.62 |

## 4. Holds, freezes and slow motion

- **Moving hold:** a held pose still drifts 1–2% (breathing, a slight sway) so it doesn't look frozen.
- **Dramatic freeze:** allowed for at most 0.5–1.0 s on a reveal *if* the narration lands a key line there. It's written in the track notes and paired with an SFX or music cue.
- **Slow motion:** use `time_scale` in physics recipes (0.5 = half speed). Pair it with a visual signal (dust slowing, a Time Ticker slowing) and note it. Never present slowed footage as real time when the script makes a timing claim.
- **Time compression:** for long processes (a 4-minute fall in 6 s), use cuts, the Time Ticker device or a sped-up Ghost Trail. Never silently retime physics.

## 5. Making scenes feel alive (checklist per scene)

- [ ] Primary action on each beat, peaking on the stressed word
- [ ] At least one secondary motion running throughout (breathing, drifting particles, swaying grass, rotating planet)
- [ ] Environment life: wind on grass, water, fog-card drift or star twinkle, appropriate to the setting
- [ ] No motion gap > 1.0 s except a written dramatic freeze
- [ ] Characters blink irregularly in medium shots and closer
- [ ] Contact points stay locked (feet on the ground, hands on held objects) with no sliding
- [ ] Every track sits inside the scene duration from the timeline

## 6. Common failures and fixes

| Failure | Fix |
|---|---|
| Floaty falls | Bake the real ballistic curve (LINEAR per-frame keys); don't use Bezier ease on falls |
| Mixamo foot sliding | Match root travel speed to stride (stride × steps/s); use In Place clips plus root keys |
| Robotic gestures | Add anticipation, overshoot and offset start frames per limb (overlap) |
| "Statue narrator" scenes | Give the character a reaction track tied to each sentence beat |
| Action out of sync with words | Re-anchor peaks to timeline sentence times; never move the audio |
| Objects popping between shots | Continuity: positions at a cut must match (or the cut is a deliberate time jump) |
