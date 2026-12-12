# Character Reference Sheet: Theo (`theo`)

> Library entry: `assets/characters/theo/character.json`. If this sheet and the JSON disagree, the JSON wins.

| Field | Value |
|---|---|
| Status | **concept** (spec only; no 3D file yet) |
| Archetype | Everyman protagonist / audience stand-in |
| First used in | `demo-hammer-feather` (example fixture), scenes s01–s02 |
| Build path | MPFB base mesh → stylise to 6.5 heads → Mixamo auto-rig → shape-key face (Phase 4) |
| Owner skill | character-designer |
| Last updated | 2026-12-12 |

## 1. One-line description

A curious, good-humoured man in his late twenties who runs the experiments for the viewer and reacts exactly the way they would.

## 2. Proportions

| Measure | Value |
|---|---|
| Height | 1.78 m |
| Head heights | 6.5 (house standard) |
| Build | Average height, slightly lanky, narrow shoulders, long forearms |
| Age range | 27–32 |
| Notable proportion changes | Head ×1.12, eyes +10%, hands +10% (house standard) |

## 3. Silhouette

- Hair mass: short crop with one soft wave swept up and to his **left**, giving an asymmetric bump on the head outline.
- Signature garment: boxy utility jacket with two chest flap pockets and a stand-up collar.
- Accessory: none (props come from the story).
- Silhouette test (128 px, 3 poses): ☐ not yet run (no mesh).

## 4. Colour

| Part | Hex | Palette role |
|---|---|---|
| Skin | `#B97A57` | — |
| Hair | `#2A1D15` | — |
| Eyes | `#5A3A22` | — |
| Jacket | `#FF6A2B` | Ember Orange (reserved for Theo) |
| Collar stripe | `#0F6E78` | Deep Teal |
| T-shirt | `#F2EDE4` | Bone |
| Trousers, shoes | `#1E2126` | Graphite |

## 5. Wardrobes

| Wardrobe id | Items | Palette | Used in |
|---|---|---|---|
| `utility_jacket` | Ember Orange utility jacket (teal collar stripe), Bone tee, Graphite trousers, Graphite/Bone sneakers | `#FF6A2B #0F6E78 #F2EDE4 #1E2126` | default |
| `spacesuit_white` | Generic white EVA-style suit (no insignia), Ember Orange shoulder panels, helmet with Deep Teal visor rim | `#F2EDE4 #FF6A2B #0F6E78 #1E2126` | space stories |

## 6. Face and expressions

- Expression keys: curious, smile, grin, surprise, awe, fear, wince, thinking, skeptical
- Component keys: blink_L/R, brow_up_L/R, brow_down_L/R, eyes_wide, jaw_open
- Visemes: none (voice-over genre)
- Signature: very mobile brows; the left mouth corner sits slightly higher in smiles; a small gap between the front teeth shows only in `grin`.

## 7. Poses

stand_neutral, stand_confident, hold_two_objects_up, point_forward, present_open, shrug, thinking_chin, hands_on_head, recoil, look_up_awe, fall_flail, float_spread

## 8. Rig (planned)

| Item | Value |
|---|---|
| Rig type | mixamo |
| Skeleton | mixamo_standard |
| Root bone | `mixamorig:Hips` |
| Facial | shape_keys |
| Scale note | Keep the imported armature scale; place via a root empty |
| Verified clips | none yet |

## 9. Continuity rules

- The jacket is always Ember Orange and zipped to mid-chest, and the teal collar stripe is always visible.
- The hair wave sweeps to **his left** in every shot (mirroring a shot must not flip it).
- No other recurring character wears Ember Orange as a main colour.
- No logos, text or insignia on any wardrobe.
- In `spacesuit_white` the orange shoulder panels identify him. Raise the visor for close-ups that need his face.

## 10. Originality

- [x] Not based on a real person.
- [x] Three most distinctive features: 1) Ember Orange utility jacket with a teal collar stripe, 2) left-swept single hair wave, 3) oversized mobile brows with an asymmetric smile. This combination was chosen for the studio and is not a known character's signature look. Re-check when the mesh exists.
- [x] No borrowed costume, uniform, logo, insignia or readable text.
- [x] Not designed after any other channel's recurring character.
- [x] Name "Theo" is a common given name, not tied to a famous animated character in this genre. Re-check before branding use.
- [ ] Source assets registered: pending (nothing built yet).

## 11. Source files and licences

| File | Source | Licence | Registry id |
|---|---|---|---|
| (none yet) | — | Original design; MPFB base (stated CC0, verify) and Mixamo rig (Adobe terms, verify) when built | — |

## 12. Turnaround and renders

Not produced yet (requires the Phase 4 build).
