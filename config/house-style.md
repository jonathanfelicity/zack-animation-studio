# House Style — v1

The studio's own visual identity. Every skill follows this guide, and a deviation needs a stated reason in the stage output.

The studio works in the "what would happen if…" 3D explainer genre. That genre is shared by many creators. The look below is ours. Never reproduce another channel's characters, intros, title cards, colour grade, typography, sound signatures or recurring jokes, and never use them as references. The public brand name is not decided yet (see `config/studio.json`). It must not use "Zack" or anything else that could be confused with Zack D. Films.

## 1. Design idea: "Diorama Realism"

Every world looks like a lovingly built, slightly miniaturised museum diorama that has come to life:

- Real-world physics and proportions in environments. Characters are a little stylised.
- Clean, readable surfaces with matte-to-satin materials. No grime overload.
- One idea per frame. The viewer always knows where to look within 0.5 s.
- Science is made visible with on-model devices (§6), not floating text walls.

## 2. Palette

| Role | Name | Hex | Use |
|---|---|---|---|
| Signature accent | Ember Orange | `#FF6A2B` | Protagonist jacket, key UI/caption highlight, danger beats |
| Secondary accent | Deep Teal | `#0F6E78` | Cool fill light, science overlays, calm beats |
| Neutral dark | Graphite | `#1E2126` | Shadows, space backdrops, caption box |
| Neutral light | Bone | `#F2EDE4` | Caption text, clean surfaces |
| Warning | Signal Yellow | `#FFC83D` | Hazard, measurement callouts |
| Bio/inside-body | Coral | `#E8735A` | Tissue, warm organic interiors |

Rules: warm key light with cool fill, always. At most one saturated accent dominates a frame. Space and night use Graphite, never pure black (`#000000` crushes detail on phones).

## 3. Characters

- **Proportion:** 6.5 heads tall (realistic is ~7.5). Slightly larger hands and head so expressions and gestures read on a phone screen.
- **Silhouette first:** each character is recognisable as a black silhouette. Distinct hair shape plus one signature garment.
- **Skin:** soft matte with subtle subsurface. No pores at shorts resolution. Hair is a sculpted or curve mass, not a strand simulation.
- **Wardrobe:** solid colours from the palette with simple shapes. No logos, no real brands, no text on clothing.
- **Faces:** big readable expressions with eyes and brows doing most of the work. The standard expression set is in `character-designer/references/expressions-and-poses.md`.
- **House protagonist:** "Theo", an original everyman in an Ember Orange utility jacket with a teal collar stripe. Spec in `assets/characters/theo/character.json`. Other recurring characters must not wear Ember Orange as their main colour.

## 4. Environments

- Stylised-realistic: real scale, simplified detail, strong shape language.
- Atmospheric depth in every wide: mist pass or light volume. Use real volumetrics only where they earn it (render cost).
- Skies are gradients or Blender sky texture, never photo HDRIs with recognisable landmarks.
- Environments are procedural where practical (`environment-designer/references/procedural-recipes.md`), so they can be re-seeded and reused.

## 5. Lighting and colour

- View transform: AgX, with a punchy contrast look where available (verified per Blender version at build time).
- Rim light separates every hero subject from the background.
- Lighting tells the story: safety is warm and soft, danger is hard and high-contrast, wonder is backlit with haze.
- The default engine is EEVEE. Use Cycles only for scenes that need it (glass, caustics, accurate GI). See `config/render_presets.json`.

## 6. Signature visual devices (original to this studio)

| Device | What it is | When |
|---|---|---|
| **The Cutaway Plane** | A glowing Deep Teal slicing plane sweeps through an object or body and reveals the inside (boolean/clip). | Explaining what happens inside |
| **Scale Ladder** | A continuous zoom that passes through 3–5 nested scales, each with a size label. | Size comparisons |
| **Ghost Trail** | Three fading after-images of a moving subject at fixed time intervals. | Showing speed and trajectory |
| **Time Ticker** | A minimal counter in the corner (`T+00:12`) that advances with on-screen time. | Countdown or timeline stories |
| **Measure Line** | A Signal Yellow dimension line that draws itself between two points with a value. | Distances, heights, temperatures |

## 7. Camera language

- Open on movement within the first second. Never a static establishing shot.
- Vary shot size every cut: no two consecutive shots share size *and* angle.
- Vertical (9:16): subject in the upper-middle third. Keep the bottom 20% and the right edge clear of key action (platform UI). Details in `cinematography-director/references/vertical-composition.md`.
- Use a low angle when danger escalates, a high angle when the subject becomes small or helpless, and macro inserts for "inside" details.

## 8. Captions and typography

- Font: an open-licence rounded or grotesque sans (e.g. Inter, Nunito, Manrope; OFL) stored in `assets/fonts/` and registered with its licence. Do not use macOS system fonts in rendered video; their licence covers Apple-platform UI use.
- Style: Bone text on a 70% Graphite rounded box. The active word is highlighted Ember Orange. 2–5 words per caption on vertical, one line where possible.
- Position: vertical lower-middle, about 62–70% down the frame, above the platform UI zone.

## 9. Sound signature

- Transition: a soft air whoosh plus a small tonal tick (one per scene change, never louder than narration).
- Reveal: low sub swell into a short silence before the payoff line.
- Music sits under narration at roughly −20 dB with ducking, or drops out completely for the most dramatic line.
- All audio comes from licence-cleared sources registered in `assets/registry.json`.

## 10. Narration voice

Curious, warm, slightly conspiratorial: "here's the thing nobody tells you". Short sentences, concrete images, no lecture tone. Persona and rules are in `script-writer/references/voice-and-style.md`.
