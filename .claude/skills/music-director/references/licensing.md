# Music licensing: verify before use

> Licence terms change, sites relicense catalogues, and the same site can offer files under different licences. Nothing in this file is a statement of any provider's current terms. **Read the licence at the source, for the specific track, on the day you use it**, and record what you read.

## 1. The rule

A track may be used only when all of these are true:

1. You can **name** the licence (e.g. "CC BY 4.0", "<library> standard licence v3", "original work") and **link** to its text.
2. You have **read** that text today and it covers this use:
   - synchronisation with video,
   - the target platforms in `brief.platforms`,
   - monetization if `brief.monetized` is true,
   - editing (fades, cuts, loops).
3. The registry entry is written, **before** the track appears in `sound/music.json`.
4. If attribution is required, you have recorded the exact credit text.

If any answer is "not sure", set `commercial_use: "unknown"` and do not use the track. Ask the user, or pick something else.

## 2. Source types to consider (verify current terms at the source)

| Source type | What to check at the source | Typical risks |
|---|---|---|
| **Original music** (made in-house: ffmpeg-synthesised stings, a composer working to `templates/music-brief.md`) | Who made it; for a commissioned composer, a written agreement assigning or licensing the rights for video, all platforms and monetization | Missing paperwork for commissioned work |
| **Public-domain compositions** | The *recording* is a separate right from the composition. Verify that the specific recording is public domain or licensed | A PD composition in a copyrighted performance |
| **Creative Commons tracks** | The exact licence variant on the track page: CC0, BY, BY-SA, BY-NC, BY-ND. Verify current terms at the source | NC forbids commercial use. ND may forbid edits (a fade or cut can count as an edit). SA may impose share-alike on the video. Uploaders sometimes post music they do not own |
| **Royalty-free stock libraries** (free or paid) | The library's licence text for this track: sync rights, platforms, monetization, attribution, whether the track is registered with automated claim systems. Verify current terms at the source | "Royalty-free" describes a payment model, not permission. Content-ID-style claims on monetized uploads |
| **Platform audio libraries** (a platform's own creator library) | The platform's library terms: which platforms the music may be used on, attribution flags per track. Verify current terms at the source | The licence may cover only that platform's uploads, not cross-posts |
| **Subscription music services** | Whether the licence survives the end of the subscription, whether it is tied to a named channel or account, and which platforms it covers. Verify current terms at the source | Content published after a lapse; a channel not on the licence |
| **AI-generated music services** | The service's output licence for your plan: commercial use, ownership, attribution, and training-data claims. Verify current terms at the source. Paid AI services need the user's approval (cost) | The output licence differs by plan; the terms can change |

Never use:
- "No copyright music" compilations on video sites without a traceable licence,
- rips from films, games, TV, ads or other creators (even a few seconds),
- sound-alikes of commercial tracks,
- any track whose source page is gone and whose licence you did not record when downloading.

## 3. Registry entry (`assets/registry.json`)

```json
{
  "id": "bed-curious-pulse-01",
  "type": "music",
  "path": "assets/music/bed-curious-pulse-01.wav",
  "source": { "name": "<library or 'original'>", "url": "<track page URL>", "author": "<artist>", "original_filename": "<downloaded name>" },
  "license": {
    "name": "<licence name exactly as the source states it>",
    "url": "<licence text URL>",
    "commercial_use": "allowed",
    "attribution_required": true,
    "attribution_text": "<exact credit line the licence asks for>",
    "verified_at": "2026-12-12",
    "notes": "platforms: youtube, tiktok, instagram (licence §x); content-id: not registered per track page; proof: assets/music/licences/bed-curious-pulse-01.pdf"
  },
  "added_at": "2026-12-12",
  "sha256": "<sha256 of the prepared file>",
  "tags": ["bed", "curious", "90bpm"]
}
```

- `commercial_use` is `allowed` only when the text clearly allows commercial use for this kind of video. Otherwise it is `not_allowed` or `unknown`.
- **Proof:** save the licence text, a PDF print of the track page or the purchase receipt under `assets/music/licences/<asset_id>.<ext>` (git-ignored if it holds account data). Reference it in `license.notes`.
- **Platform scope and claim-system status** go in `license.notes` until the registry schema gains fields for them.
- Keep the untouched download as `<asset_id>.orig.<ext>`. The prepared file (48 kHz WAV, loudness-normalised to −23 LUFS, trimmed) gets the plain name.

## 4. Monetized projects

- Every track: `commercial_use: "allowed"`, with the platform scope covering every entry in `brief.platforms`.
- Attribution-required tracks: the credit goes into `output/final/<slug>/CREDITS.md` and the video description (production-manager).
- If a track can trigger automated copyright claims, say so in the handoff. The user decides whether to accept the risk; never decide for them.
- The ElevenLabs voice licence is checked separately (elevenlabs-voice-director). Music clearance does not cover narration.

## 5. When in doubt

Stop and tell the production manager what is unclear: the exact clause, the URL and the question. The safe fallback is always `approach: "none"`, or an original house sting.
