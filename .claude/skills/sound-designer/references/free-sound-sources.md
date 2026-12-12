# Free and Licence-Safe Sound Sources

> **Verify current terms before publishing.** Licences change and sites relicense content. The table reflects general knowledge at the time of writing. Before using any file, open its page, read the licence that applies to *that file*, and record the licence name, URL and `verified_at` date in `assets/registry.json`. If you cannot name the licence, do not use the file.

## Decision rule

```
Monetized project?  ── yes ──► only commercial_use = "allowed" (CC0, CC BY, original, Pixabay-type licences, Sonniss bundle, paid licences)
        │
        no ─────────► may also use non-commercial licences (CC BY-NC) for internal drafts, but replace them before any public release
Attribution required? ──► attribution_text goes in the registry → output/final/<slug>/CREDITS.md and the video description
```

Prefer, in order: **original/synthesised** → **CC0** → **licence with no attribution** → **CC BY** (attribution) → anything else.

## Sound effects

| Source | Licence (per file unless noted) | Commercial | Attribution | Gotchas |
|---|---|---|---|---|
| **Original / synthesised** (ffmpeg recipes, own recordings) | Original work owned by the studio | Yes | No | Best option for house signature sounds. Register with licence name "original work" |
| **Freesound** (freesound.org) | Chosen by each uploader: CC0, CC BY (3.0/4.0), CC BY-NC; some legacy Sampling+ | CC0/CC BY: yes. **BY-NC and Sampling+: no** | CC BY: yes, with the exact credit (title, author, link, licence) | Every sound differs. Filter by licence when searching. Account needed. Some uploads are themselves ripped from elsewhere: skip sounds of obviously copyrighted material (film quotes, game sounds) |
| **Pixabay** sound effects (pixabay.com/sound-effects) | Pixabay Content License | Yes | Not required | May not be sold or redistributed as standalone files. Read the licence's list of prohibited uses |
| **Sonniss GDC Game Audio Bundle** (sonniss.com/gameaudiogdc) | Bundle licence: royalty-free, commercial use (per the licence text shipped with each yearly bundle) | Yes | Not required (check the bundle's licence text) | Keep the licence PDF from the bundle. No reselling raw sounds. Tens of GB: import only what you need |
| **Kenney** audio packs (kenney.nl) | CC0 | Yes | No | Mostly UI and game sounds. Great for ticks, clicks and blips |
| **OpenGameArt** (opengameart.org) | Per asset: CC0, CC BY, CC BY-SA, GPL, OGA-BY… | Depends | Depends | CC BY-SA and GPL carry share-alike obligations: avoid for video unless you accept them |
| **Mixkit** sound effects (mixkit.co) | Mixkit's own licence | Generally yes (verify) | Generally no (verify) | Licence differs by asset type. Read it per category |
| **Zapsplat** (zapsplat.com) | Zapsplat standard licence | Yes | **Required on the free tier** | Account required. Attribution wording is specified by the site |
| **BBC Sound Effects** (sound-effects.bbcrewind.co.uk) | RemArc licence | **No: personal, educational and research use only** | Yes | Commercial licensing goes through a paid partner. Never use these in monetized or public studio releases |

## Music

Music is owned by the **music-director** skill. Its licence procedure (`music-director/references/licensing.md`) applies to every track, including the platform-scope and claim-system checks that SFX rarely need. Do not source music here.

## Textures and ambience beds

Ambience beds come from the same sources (Freesound CC0 field recordings, Sonniss) or are synthesised (`references/sfx-vocabulary.md`). Never use a bed with recognisable speech, music or brand sounds in it (a radio in the background, a store jingle).

## Registry entry template

```json
{
  "id": "thud-lawn-heavy",
  "type": "sfx",
  "path": "assets/sounds/impacts/thud-lawn-heavy.wav",
  "source": {
    "name": "Freesound",
    "url": "https://freesound.org/people/<author>/sounds/<id>/",
    "author": "<author>",
    "original_filename": "<their file name>"
  },
  "license": {
    "name": "CC0-1.0",
    "url": "https://creativecommons.org/publicdomain/zero/1.0/",
    "commercial_use": "allowed",
    "attribution_required": false,
    "verified_at": "2026-12-12"
  },
  "added_at": "2026-12-12",
  "sha256": "<sha256 of the prepared file>",
  "tags": ["impact", "earth", "soft-ground"],
  "notes": "Trimmed to transient, peak −1 dBFS. Original kept as thud-lawn-heavy.orig.wav"
}
```

For CC BY sources, `attribution_text` must be the exact credit, e.g. `"Grass Thump" by <author> (https://freesound.org/s/<id>/), licensed under CC BY 4.0`.

## Folder layout

```
assets/sounds/
├── impacts/        hits, thuds, crashes
├── foley/          cloth, handling, footsteps, small object moves
├── whooshes/       motion and transition air
├── ui/             ticks, blips, Measure Line / Time Ticker sounds
├── ambience/       beds and room tones (loopable)
└── designed/       synthesised house sounds, sub swells, tonal stingers
assets/music/       music (music-director's folder; listed here for completeness)
```

File names equal the asset id: `assets/sounds/whooshes/house-whoosh-01.wav`.

## Red flags: do not use

- "No copyright sounds" compilations on video sites with no traceable licence
- Rips from films, games, anime, TV or other creators, even "just 2 seconds"
- AI-generated audio from services whose output licence you have not checked
- Any file whose page no longer exists and whose licence you did not record when downloading
