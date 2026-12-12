# Visual Vocabulary

How to turn narration about abstract ideas into pictures our Blender pipeline can build. Every entry gives the **image**, how it **moves**, the **feasibility tier** (A = procedural bpy today, B = needs a library/Mixamo asset, C = new modelling/sim work; see `scene-rules.md` §5) and the schema fields it maps to.

## 1. House devices (use these first)

| Device | Image | Motion | Tier | Schema mapping |
|---|---|---|---|---|
| **Cutaway Plane** | Glowing Deep Teal (`#0F6E78`) plane slices an object or body; the removed half fades and the interior is revealed | Plane sweeps across in 0.6–1.2 s, then holds | A (boolean or clip shader on simple meshes); B/C if the interior needs detailed anatomy | `vfx.type: cutaway_plane` (`cross_section` for a static slice); `animation.method: keyframe` |
| **Scale Ladder** | 3–5 nested scales with a size label at each step (Bone text on a Graphite pill) | One continuous pull-out or push-in, a label pops at each rung | A (scaled proxies plus a camera move); B if rungs need detailed assets | `vfx.type: scale_ladder` (+ `text_label` for rung labels); camera `pull_out`/`push_in` |
| **Ghost Trail** | Three fading after-images of a moving subject at fixed time steps | Copies spawn behind the subject as it moves | A (duplicate at time offsets with an alpha fade) | `vfx.type: ghost_trail`; `motion: vfx` |
| **Time Ticker** | Minimal corner counter `T+00:12` | Counts with on-screen time; can leap forward on time jumps | A (text object or overlay) | `vfx.type: time_ticker`; `motion: text_graphic` |
| **Measure Line** | Signal Yellow (`#FFC83D`) dimension line drawing itself between two points with a value | Draws on over 0.5–0.8 s, then the value appears | A (curve with bevel, animated end factor) | `vfx.type: measure_line`; `motion: text_graphic` |

### `vfx.type` quick map (storyboard schema, v2)

The storyboard names the effect type and intent; visual-effects-artist turns it into a recipe, timing and render cost in `plans/vfx.json`.

| You want to show | `vfx.type` | Typical tier |
|---|---|---|
| A static slice through an object (layers, interior) | `cross_section` | A |
| Parts separating to show how they fit | `exploded_view` | A (simple parts); B for detailed assets |
| Bones or internals through skin or casing | `xray` or `transparency` | B |
| A path or speed without the three-copy Ghost Trail | `motion_trail` | A |
| Contact: thud, dust puff, bounce | `impact` (+ `particles`) | A |
| Squash, bend, crush, melt | `deformation` | A–B |
| Sparks, embers | `sparks` | A |
| Water surface, splashes / other liquids | `water` / `liquid` | B (stylised); C for real fluid sims |
| Blast with flash and debris | `explosion` (+ `shockwave`, `debris`) | A–B stylised; C realistic |
| Smoke, fog, haze | `smoke_fog` | A–B |
| Glows, emission pulses | `glow` | A |
| Labels and numbers on screen | `text_label` | A |
| Anything else | `other` (+ `method` explaining it) | — |

Device discipline: at most one device per scene in shorts and two in long-form scenes, and the same device at most three times per short.

## 2. Abstract → visual recipes

### Size and scale
| Narration idea | Image | Tier |
|---|---|---|
| "X is N times bigger than Y" | Y placed next to X; the camera pulls out until X fills the frame; Measure Line on both | A |
| "If X were the size of a ball…" | A familiar object (ball, bus, building) morphs or cuts to the scaled stand-in | A |
| Very small (cells, atoms) | Scale Ladder push-in through skin → cell → molecule as stylised spheres | A (stylised) |
| Very large (planets, stars) | Earth or a familiar planet as a reference sphere in frame, the subject dwarfing it | A |

### Time
| Idea | Image | Tier |
|---|---|---|
| Countdown, "in N seconds" | Time Ticker plus the subject changing state at each tick | A |
| Long durations | Time-lapse: sun arc, shadows sweeping, objects ageing via material blend | A |
| "In a split second" | Freeze-frame with a slow orbit (bullet-time) then snap back to speed | A |
| History ("in 1971…") | Palette shift to a slightly desaturated grade plus a date label; anonymous figures | A |

### Forces and motion
| Idea | Image | Tier |
|---|---|---|
| Gravity / falling | Objects fall with real acceleration; Ghost Trail shows equal spacing growth | A |
| Air resistance / drag | Air-flow particles (small streaks) pushing against the subject; flutter on light objects | A |
| Pressure | The object visibly compresses (shape key or scale squash) with a pressure readout | A |
| Impact | Squash on contact, dust or debris burst, camera shake (short), Ghost Trail ends | A (particles); C for realistic destruction |
| Speed | Ghost Trail plus motion blur plus a speed label; background streaking past | A |
| Orbits | Curve path with an object following, faint orbit line | A |

### Temperature and energy
| Idea | Image | Tier |
|---|---|---|
| Heat | Emission ramp on the surface (black → red → orange → white), heat shimmer, glow | A |
| Cold / freezing | Frost texture blend creeping across the surface, breath fog, blue rim light | A |
| Boiling / vaporising | Bubble particles, steam volume (keep local, low density) | A–B |
| Light / radiation | Animated rays (emissive thin cones), wavefront rings | A |
| Explosions | Shockwave ring plus glow flash plus debris particles; avoid big fluid sims | A–B (stylised); C for realistic fire/smoke |

### Inside things
| Idea | Image | Tier |
|---|---|---|
| Inside the body | Cutaway Plane on Theo with stylised Coral organs (simple shapes, no gore) | B (stylised organ set) |
| Inside a planet | Cutaway Plane through a sphere showing coloured layers with labels | A |
| Inside a machine | Cutaway plus simplified internals (cylinders, gears) | A–B |
| X-ray view | Fresnel/emission shader swap on the body showing the skeleton silhouette | B |

### Quantities and comparisons
| Idea | Image | Tier |
|---|---|---|
| "As much as N of something" | Instanced objects filling a container or stacking up (geometry nodes or array) | A |
| Percentages | A familiar object filled or coloured proportionally | A |
| Two outcomes | Split screen inside one frame (two lanes, same camera), side-by-side falls | A |

### People and reactions
| Idea | Image | Tier |
|---|---|---|
| Surprise / curiosity | Theo: eyebrows up, head tilt (expression set) | B (rigged character) |
| Danger | Theo backs away, low angle, hard light | B (Mixamo clip) |
| Historical person | Anonymous unbadged figure, often from behind or at a distance | A–B |
| Crowd | Avoid; use 3–5 stylised figures or silhouettes | B |

## 3. Choosing between literal and metaphor

1. **Literal first.** If we can show the real thing happening (a hammer falling), show it.
2. **Metaphor when literal is invisible** (air pressure, radiation, time), using a house device or a recipe above.
3. **Never decorative.** A beat that only illustrates a word ("space" → stars) without showing change is a static beat. Add a change.

## 4. Text on screen

- Text is a device, not a crutch: labels (Scale Ladder, Measure Line, Time Ticker) only, ≤ 4 words each.
- No paragraphs, no quotes, no title cards mid-video.
- Captions are handled in the edit (video-editor) and occupy 62–70% height on vertical. Keep labels away from that band.

## 5. Worked example (demo-hammer-feather)

| Sentence | Literal or device | Image | Tier |
|---|---|---|---|
| s01.1 "Drop a hammer and a feather…" | Literal | Theo raises both objects into frame | B (Theo rig) |
| s01.2 "Which one hits the ground first?" | Reaction | Theo glances between them, eyebrows up; push-in | B |
| s02.1 "On Earth, the feather loses." | Literal | Release: hammer drops, feather drifts | A |
| s02.2 "Air pushes back…" | Device + metaphor | Ghost Trail on the feather plus air-flow streaks pushing up; hammer thuds | A |
| s03.1 "…an astronaut tried it on the Moon…" | Literal, anonymised | Crane down from the stars to a generic astronaut holding both objects | A–B |
| s03.2 "Both fell side by side…" | Literal + slow motion | Side-by-side fall, single dust puff | A |
| s04.1 "Gravity pulls on everything the same way." | Device | Measure Line plus two identical Ghost Trails | A |
| s04.2 "Air was the only thing…" | Reframe | Pull out to Earth's thin blue atmosphere glow over the lunar horizon | A |
