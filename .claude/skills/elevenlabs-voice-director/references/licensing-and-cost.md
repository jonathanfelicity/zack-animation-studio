# Licensing and Cost

> **Verify current terms before publishing.** ElevenLabs changes plans, prices and terms. Everything below reflects general knowledge at the time of writing and is a checklist, not legal advice. Confirm on https://elevenlabs.io/pricing and the current Terms of Service before any monetized release. Record what you checked, and when, in `narration.json → license_check`.

## 1. Commercial use depends on the plan tier

| Plan (historical shape) | Commercial use | Attribution | Studio policy |
|---|---|---|---|
| Free | Historically **not** licensed for commercial use | Historically required (credit ElevenLabs) | Allowed only for internal tests, animatics and non-monetized drafts. `commercial_use: "not_allowed"` |
| Paid tiers (Starter and above) | Historically includes a commercial licence for generated audio | Not required on paid tiers (verify) | Required for any monetized project. `commercial_use: "allowed"` once verified |
| Enterprise / custom | Per contract | Per contract | Ask the user for the contract terms |

Further points to check each time:

- **Audio generated while on the free plan stays under free-plan terms.** Upgrading later does not reliably relicense old audio (verify). For monetized projects, regenerate the narration on the paid plan.
- **Voice Library (community/shared) voices:** usable under your plan's terms, but the voice owner can withdraw a voice. Check that the chosen voice still exists (`GET /v1/voices/{voice_id}`) at the start of every production.
- **Cloned voices:** only clone a voice you own or have written permission to clone. Never clone a real person (celebrity, creator, narrator) without documented consent. The studio does not do this.
- **Platform disclosure:** YouTube, TikTok and Instagram may require disclosure of realistic synthetic or altered content in some cases. Narration-only AI voice over clearly animated content is commonly outside those rules, but verify the platform's current policy before publishing.

## 2. The `license_check` block in `narration.json`

```json
"license_check": {
  "plan": "creator",
  "commercial_use": "allowed",
  "attribution_required": false,
  "checked_at": "2026-12-12",
  "notes": "Plan read from /v1/user/subscription; terms page checked 2026-12-12."
}
```

Rules:

- `plan` comes from the subscription endpoint, or from the user if it cannot be read.
- `commercial_use` is `"allowed"` only after the current terms were checked for that plan on `checked_at`. If in doubt, use `"unknown"`.
- If `project.json → brief.monetized` is `true` and `commercial_use` is not `"allowed"`, the voice director **does not generate** and the production manager **does not deliver**. QC raises a blocker (`licensing_voice`).
- If `attribution_required` is `true`, add the credit line to `output/<slug>/CREDITS.md` and the video description.
- The narration is also registered in `assets/registry.json` as type `voice`, with the same licence facts, so `CREDITS.md` and the QC licensing check see it.

## 3. Cost estimation

ElevenLabs bills by characters of input text per generation (some models bill at a reduced rate per character; verify per model). Every retake bills again.

Rules of thumb for this studio's narration style (≈155 words/min, ≈5.6 characters per word including spaces and punctuation):

| Format | Words | Characters (one take) | With 2× retake allowance |
|---|---|---|---|
| 30 s | 75–80 | ≈ 420–450 | ≈ 900 |
| 60 s | 150–160 | ≈ 850–900 | ≈ 1,800 |
| 3 min | 450–480 | ≈ 2,500–2,700 | ≈ 5,400 |
| 5 min | 750–800 | ≈ 4,200–4,500 | ≈ 9,000 |
| 10 min | 1,500–1,600 | ≈ 8,400–9,000 | ≈ 18,000 |

Before generating, compute the actual number:

```python
chars = sum(len(seg["text_sent"]) for seg in segments)
print(f"{chars} characters for one take; budget {2 * chars} with retakes")
```

Auditions also cost characters: keep each audition to the hook sentence, ≈40–80 characters.

Compare the estimate with the remaining quota (`character_limit − character_count` from the subscription endpoint). Tell the production manager before generating if:

- the estimate exceeds 25 % of the remaining quota, or
- the job is over ~5,000 characters (long-form), or
- the quota resets after the planned delivery date.

Record the characters actually billed per segment (`segments[].characters`) and the total (`total_characters`), so cost per video can be tracked over time.

## 4. Data handling

- Narration text is sent to ElevenLabs servers. Do not put private personal data in scripts.
- Generated audio files and alignment JSON stay inside the project folder. Only the final mix is delivered.
- API keys are never part of any artefact (see `references/elevenlabs-api.md` §Key handling).

## 5. Pre-generation licence checklist

Run it once per production, before the first paid call:

- [ ] `project.json → brief.monetized` read
- [ ] Plan tier read (subscription endpoint) or confirmed by the user, with today's date
- [ ] Current pricing and terms pages checked for that tier's commercial rights and attribution rule
- [ ] Chosen `voice_id` still exists in the account; the voice is not a clone of a real person without consent
- [ ] Remaining characters ≥ 2 × estimate (or the user accepted the shortfall)
- [ ] `license_check` block written to `narration.json`, and the voice registered in `assets/registry.json` (type `voice`)

## 6. Credit line formats (`output/<slug>/CREDITS.md`)

```
Narration voice generated with ElevenLabs (plan: <plan>, licence checked <YYYY-MM-DD>).
```

When the plan requires attribution, copy the exact wording the current terms ask for into `license_check.notes` and into the video description. Do not paraphrase it. Paid-tier productions keep the line above for the studio's own records, even if no public credit is required.
