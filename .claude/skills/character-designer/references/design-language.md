# Character Design Language

How characters look in this studio. Read alongside `config/house-style.md` §2–3. Every new character is checked against this document before it enters the library.

## 1. Proportions: 6.5 heads

Realistic adults are about 7.5 heads tall. We use **6.5**, which enlarges the head, hands and eyes enough to read on a 6-inch phone without turning cartoonish.

| Measure (adult, 1.78 m) | Realistic | House (6.5 heads) | How to get there in Blender |
|---|---|---|---|
| Head height | ~0.23 m | **0.27 m** | Scale the head region ~1.12× before rigging (proportional edit, connected only) |
| Eye width | ~0.032 m | **0.036 m** (+10%) | Scale eye meshes and sockets together |
| Hand length | ~0.19 m | **0.21 m** (+10%) | Scale hands from the wrist pivot |
| Shoulder width | ~0.46 m | 0.44 m | Slightly narrower keeps the head dominant |
| Leg length (hip–floor) | ~0.93 m | 0.87 m | Comes from the head enlargement; do not stretch the legs |

Rules:
- Stylise **before** rigging. Mixamo auto-rig and MPFB rigs are built on the final mesh. Changing proportions afterwards breaks skin weights.
- Children: 4.5–5 heads. Elderly: 6.5 with a forward-tilted spine. Never shrink an adult to "make it cute".
- Non-human characters (astronaut suits, mannequins, animals) keep the same rule: one big readable shape (head/helmet) plus clear limbs.

## 2. Silhouette first

A character must be recognisable as a flat black shape. Test it every time:

1. Render a Workbench pass (flat lighting, single colour, black object on white world) at 3 poses: `stand_neutral`, `point_forward`, `recoil` (see `expressions-and-poses.md`).
2. Downscale to **128 px tall**, roughly what a character occupies in a wide shot on a phone.
3. Pass criteria:
   - You can tell which character it is without colour (hair mass, signature garment, body type).
   - Arms read separately from the torso in at least 2 of 3 poses (no "sausage" silhouettes).
   - The head shape differs from every other library character (compare side by side).

Design levers, in order of strength: **hair mass** → **signature garment shape** (hood, collar, coat length, helmet) → **body type** → **accessory** (bag, tool belt). Use at most one accessory.

## 3. Colour and value

- Build each character from the palette in `config/house-style.md` §2, plus skin and hair tones.
- **Ember Orange (`#FF6A2B`) is reserved for Theo**, the house protagonist. Other recurring characters may use it only as a small accent (≤5% of the silhouette), never as the main colour.
- One saturated main colour, one secondary, the rest neutral. A character with three saturated colours is noise.
- **Value contrast:** the character's average luminance must differ from the environment behind it by at least ~20%. If it doesn't, fix the wardrobe colour, not the light.
- Skin tones are chosen deliberately and described by hex in `character.json`. Across a cast, vary skin tone, hair texture and body type naturally without leaning on stereotypes (accents, costume clichés, caricatured features).

## 4. Wardrobe

- Solid colours, simple panel shapes, visible seams only where they help the silhouette.
- **No logos, brand marks, readable text, flags, mission patches, uniforms of real organisations or national insignia.** Generic shapes only, e.g. "white EVA suit, no insignia".
- Each wardrobe gets an id (`utility_jacket`, `spacesuit_white`) and a palette list in `character.json`. Continuity is checked against these ids.
- Prefer 1–3 garments plus shoes. Each extra clothing mesh costs skinning time and clipping fixes.

## 5. Materials (Diorama Realism)

| Surface | Principled BSDF starting values | Notes |
|---|---|---|
| Skin | Roughness 0.5, Subsurface Weight 0.05–0.1, Subsurface Radius warm (1.0, 0.35, 0.2) | No pore maps at shorts resolution; a soft colour variation map is enough |
| Fabric | Roughness 0.75–0.9, Sheen Weight 0.2 | Slight Sheen keeps cloth from looking plastic |
| Hair (mesh mass) | Roughness 0.4, Coat 0 | Sculpted clumps; no strand simulation |
| Eyes | Separate cornea (Transmission or glossy shell) over an iris texture | A bright catchlight is mandatory. Lights must hit the cornea |
| Suits / hard gear | Roughness 0.35–0.5, Metallic 0 | Avoid chrome; it shows environment reflections that cost render time |

Socket names change between Blender versions. The Phase 4 character scripts set values by name and verify them on 5.2.

## 6. Faces that read on a phone

- **Eyes and brows carry 70% of an expression.** Brows are thick enough to see in a medium shot at 1080×1920.
- Mouth corners have clear up and down travel. Teeth are simplified (one upper and one lower shape).
- Expressions are pushed **120–130%** of realistic and held at least **0.5 s** (see `expressions-and-poses.md`).
- A catchlight is visible in every close-up. If not, the lighting artist adds a small eye light.

## 7. Originality check (required for every new character)

The studio makes original characters. Before a character goes past `concept`, answer every question in writing in its reference sheet (`templates/reference-sheet.md`, section "Originality"):

- [ ] **No real person.** Not modelled on a celebrity, influencer, politician, historical figure or private individual. Real people in a story (e.g. an astronaut from history) are shown generically: no face (visor down or distance), no name tags, no insignia.
- [ ] **No existing character.** List the three most distinctive features. Check that this *combination* is not the signature look of a known cartoon, game, mascot or channel character (e.g. a cap + moustache + overalls combo is taken).
- [ ] **No borrowed costume.** No recognisable uniforms, superhero suits, film costumes or branded workwear.
- [ ] **Not a channel lookalike.** Not designed to resemble any other creator's recurring characters, including other 3D explainer channels. Never use another channel's character as a reference image or prompt.
- [ ] **Own name.** The name is not a famous character's name. Search the name together with "character" if unsure.
- [ ] **Clean sources.** Base meshes, hair, clothing and textures come from CC0 or licence-cleared sources and are registered in `assets/registry.json`.

If any box can't be ticked, change the design. Don't argue it through.

## 8. Character types and build paths

| Type | Example | Build path | Detail level |
|---|---|---|---|
| Hero / recurring | Theo | MPFB base → stylise → Mixamo auto-rig → shape-key face | Full: expressions, wardrobes, turnaround |
| Story-specific human | "a diver", "a pilot" | Reuse a hero base mesh with a new head, hair and wardrobe, or MPFB new | Medium: 6–8 expressions |
| Generic / faceless | astronaut in suit, crowd | `procedural_bpy` mannequin (capsule limbs, sphere helmet), simple armature or parenting | Low: body language only |
| Creatures / objects with life | a cell, a robot probe | `blender_custom` or procedural | Case by case |

Prefer the cheapest path that still reads in the shot. A faceless suit in a wide shot does not need a face rig.
