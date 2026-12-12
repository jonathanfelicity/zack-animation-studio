# Vertical Composition — 9:16 framing, platform safe zones, 16:9 conversion

The house default is 1080 × 1920 at 30 fps. Shorts, Reels and TikTok cover parts of the frame with UI (title, caption, buttons, progress bar). The overlay layouts differ between apps and change with app updates, so the zones below are **practical, conservative guidance** rather than official specs. Re-check them against current screenshots of each app before a campaign.

## Safe-zone map (fractions of the frame; x from left, y from top)

```
 y=0.00 ┌──────────────────────────────┐
        │  TOP BAND  (status bar, app  │  keep faces/text out of the top ~8–10%
 y=0.10 ├──────────────────────────────┤
        │                              │
        │      PRIME ZONE              │  hero subject, eyes, key action:
        │      x 0.08–0.80             │  y 0.15–0.60
        │      y 0.15–0.60             │
        │                              │ ◄─ right rail: like / comment /
 y=0.60 ├──────────────────────┐       │    share icons, x > ~0.88
        │  CAPTION BAND        │ RIGHT │  house captions sit at y ≈ 0.62–0.70
 y=0.72 ├──────────────────────┤ RAIL  │
        │  SECONDARY ACTION OK │ x>0.88│  feet, ground contact, landing dust
 y=0.80 ├──────────────────────┴───────┤
        │  BOTTOM BAND (channel name,  │  never put key action here:
        │  description, audio, progress)│  bottom ~20%
 y=1.00 └──────────────────────────────┘
```

| Zone | Rule |
|---|---|
| Top ~10% | no faces, no key text; sky and negative space are fine |
| Right ~12% (x > 0.88) | nothing essential; the subject's direction of travel should not exit here at the key moment |
| Bottom ~20% (y > 0.80) | no key action, no text; ground and feet may extend here |
| Caption band (y 0.62–0.70) | reserved for house captions (`config/house-style.md` §8); keep busy detail and faces out of it during narration |
| Prime zone | eyes, the object being explained, the moment of impact |

The scene-validation pass approximates this with V21: the subject's projected position must have y < 0.80 and x < 0.88.

## Composition rules for 9:16

1. **Eyes at about one third from the top** (y ≈ 0.30–0.38) in medium and close shots. That leaves room for captions below.
2. **Use the height.** Vertical frames favour vertical stories: falls, drops, rockets, stacks, deep water. Stage action on the vertical axis when you can (tilt, crane, overhead).
3. **One subject wide.** There is little horizontal room. For two subjects, stack them in depth (foreground/background) or vertically, not side by side, unless the comparison *is* the shot (hammer and feather side by side at 50–85 mm is fine).
4. **Lead room is vertical too.** A falling object needs space *below* it in frame, a rising rocket space *above*.
5. **Negative space for graphics.** When a Measure Line, label or Time Ticker appears, leave it a clean area (often the upper third). The Time Ticker sits top-left at about (0.06, 0.12), inside the top band's lower edge but clear of the status bar.
6. **Ground line placement:** horizons at y ≈ 0.55–0.65 for "big sky" shots, y ≈ 0.25–0.35 for "ground matters" shots. Keep the horizon out of the caption band when possible, because the contrast edge fights the captions.
7. **Faces never cut at the chin or forehead** in close-ups. Crop at the top of the head before the chin.
8. **Text and labels in the scene** stay within x 0.10–0.80 and y 0.12–0.58.

## Lens and distance in vertical

See `shot-language.md` for the measured FOV table. With the house `sensor_fit = AUTO`, a 35 mm lens in 9:16 sees 32° horizontally. Most "it feels cramped" problems are solved with 24–28 mm and a slightly closer camera.

## 16:9 conversion strategy

The pipeline renders per aspect (the edit stage can deliver both). Choose a strategy per project in the storyboard's `style_notes`:

| Strategy | How | Cost | When |
|---|---|---|---|
| **A. Native re-render (preferred)** | A second camera pass for 16:9: same shots.json, cameras rebuilt with the 16:9 resolution and `sensor_fit = HORIZONTAL`, lens adjusted so horizontal FOV matches intent. Optional `shots.json` overrides per aspect are written in build notes. | ×2 render time | Long-form (3–10 min) or a hero short that also ships horizontally |
| **B. Wide master, vertical crop** | Plan in 16:9, render 16:9 at ≥ 2160 px height or 4K, crop 9:16 in ffmpeg (`crop=ih*9/16:ih:x:0` with keyed x). | 1 render, lower vertical quality unless rendered big | When most shots are centred and slow |
| **C. Vertical master, horizontal pillarbox** | 9:16 render centred in 16:9 with a blurred, scaled copy behind it | cheapest | Only for re-uploads; never the primary horizontal deliverable |

Rules for strategy A:
- Recompute lenses: to keep the same *horizontal* coverage, use the same lens number with `sensor_fit = HORIZONTAL` in 16:9 as with `HORIZONTAL` in 9:16. To keep the same *subject height*, use AUTO in both and the same lens (shown in the FOV table's 9:16 AUTO vs 16:9 AUTO columns: 9:16 vertical FOV = 16:9 horizontal FOV).
- Horizontal frames get the classic thirds; move subjects off-centre to the third opposite their look direction.
- Captions in 16:9 sit in the lower third at y ≈ 0.80–0.88 (no app UI covers it on YouTube desktop).

## Checklist per vertical shot

- [ ] Subject (or the object the sentence talks about) is in the prime zone at the shot's key frame.
- [ ] Nothing essential in the bottom 20% or right 12%.
- [ ] Caption band clear of faces and busy detail while narration plays.
- [ ] Lead room in the direction of motion (vertical motion included).
- [ ] Horizon level and placed on purpose.
