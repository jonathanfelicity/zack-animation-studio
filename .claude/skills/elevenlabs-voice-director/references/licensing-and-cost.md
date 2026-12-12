# Licensing and Cost

> **Checked 2026-12-12** on https://elevenlabs.io/terms-of-use (non-EEA terms, last updated 09 Oct 2026), https://elevenlabs.io/pricing and https://elevenlabs.io/pricing/api. ElevenLabs changes plans, prices and terms, so re-check before any monetized release and record what you checked, and when, in `narration.json → license_check`. This is a checklist, not legal advice. EEA accounts fall under the separate EEA terms: re-check if the account is in the EEA.

## 1. Commercial use depends on the plan tier

| Plan | Commercial use (verified 2026-12-12) | Attribution | Studio policy |
|---|---|---|---|
| Free (`status` free / free_disabled) | **Not allowed.** ToS §1(c)(i): a Free User "may only use the Services for non-commercial purposes" | No rule found in the terms or on the pricing page. The studio credits ElevenLabs anyway (`attribution_required: true`) | Internal tests, animatics and non-monetized drafts only. `commercial_use: "not_allowed"` |
| Paid (Starter and above; `status` active / trialing) | **Allowed.** ToS §1(c)(ii): a Paid User "may use the Services for commercial purposes"; pricing lists "Commercial License" from Starter up | No requirement found | Required for any monetized project. `commercial_use: "allowed"` |
| Other status (incomplete, past_due) or plan unreadable | Unclear | Assume required | `commercial_use: "unknown"`, which blocks monetized generation and delivery |
| Enterprise / custom | Per contract | Per contract | Ask the user for the contract terms |

`elevenlabs_tts.py --check-account` derives this block automatically from `GET /v1/user/subscription` (`api.commercial_terms`). With this studio's key that read works (since 2026-12-12) and returns tier `grant`. Only the published paid plans (Starter, Creator, Pro, Scale, Business, Enterprise) are recorded as commercial; any other tier, such as a grant or a custom contract, is recorded as `unknown` until its own terms are read, which blocks monetized delivery.

Further points to check each time:

- **Audio generated while on the free plan stays under free-plan terms.** Assume upgrading later does not relicense old audio (not confirmed either way). For monetized projects, regenerate the narration on the paid plan.
- **Voice Library (community/shared) voices:** usable under your plan's terms, but the voice owner can withdraw a voice. Check that the chosen voice still exists (`GET /v1/voices/{voice_id}`) at the start of every production.
- **Cloned voices:** only clone a voice you own or have written permission to clone. Never clone a real person (celebrity, creator, narrator) without documented consent. The studio does not do this.
- **Platform disclosure:** YouTube, TikTok and Instagram may require disclosure of realistic synthetic or altered content in some cases. Narration-only AI voice over clearly animated content is commonly outside those rules, but verify the platform's current policy before publishing.

### Sound effects and music (the user wants ElevenLabs for all audio)

Read on 2026-12-12 from https://elevenlabs.io/sound-effects, https://elevenlabs.io/pricing, https://elevenlabs.io/pricing/api and https://elevenlabs.io/music-terms (last updated 09 Oct 2026). Re-check before a monetized release.

| | Free | Starter | Creator / Pro | Scale+ / Business |
|---|---|---|---|---|
| Sound effects | personal use only | commercial, royalty-free (YouTube named in the FAQ) | same | same |
| Music via the API | **no API access** | yes | yes | yes |
| Music media rights | (Exhibit A lists commercial rights, but the ToS limits Free users to non-commercial use, so treat it as not allowed) | all online and offline commercial use **except film, TV, radio and Studio Games** | same | Business+: all uses |
| Music attribution | "denote Eleven Music" | none | none | none |
| Music eligibility | individual use only | individual use only | individual use only | Scale: entities with fewer than 10 employees; Business: fewer than 50 |
| Music-streaming release of the track itself | prohibited | prohibited | permitted | permitted |
| Music downloads per month | not permitted | 30 min | 250 / 500 min | higher |

A background bed in a YouTube Short is online use, so Starter+ covers it. The studio never releases its beds as songs.

**Prompt rules (Music Terms §2.1, §3.3):** no artist or stage names, song titles, album titles or lyrics; no output that mimics a recording artist. The studio's originality rule also bars channel names and "in the style of". `config/audio.json → elevenlabs.prompt_denylist` enforces the common forms.

**Platform disclosure (Music Terms §4.4):** follow the platform's AI-content disclosure rules when publishing. The user decides that at upload time, since the studio never publishes.

`sound.json → license_check` and `music.json → license_check` hold the plan check made by the tool (`commercial_terms(..., product="sfx"|"music")`). QC reads them for `licensing_assets`, and `audio_source` fails any cue or track not made with ElevenLabs.

**Cost:** sound effects cost 40 credits per second (the studio always sets the duration). Music costs about 900 credits per minute by the FAQ and varies by plan. Observed on this account (grant plan, 2026-12-12): sound effects 10 credits/s (response header and account counter agree), music 1,069 credits for 28 s (~2,290/min, from the account counter; no cost header). The dry run quotes 40/s for sound effects and 2,300/min for music so it never under-quotes. Dry runs print the estimate; nothing is billed without `--confirm-cost` after the user's yes.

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

ElevenLabs bills by characters of input text per generation. Through the API, Eleven v4, v3 and Multilingual v2 cost **1 credit per character**, and Turbo, Flash and v3 Conversational **0.5** (pricing FAQ, 2026-12-12). In USD that is $0.08 vs $0.04 per 1K characters (API pricing page). Every retake bills again.

Rules of thumb for this studio's narration style (≈155 words/min, ≈5.6 characters per word including spaces and punctuation):

| Format | Words | Characters (one take) | With 2× retake allowance |
|---|---|---|---|
| 30 s | 75–80 | ≈ 420–450 | ≈ 900 |
| 60 s | 150–160 | ≈ 850–900 | ≈ 1,800 |
| 3 min | 450–480 | ≈ 2,500–2,700 | ≈ 5,400 |
| 5 min | 750–800 | ≈ 4,200–4,500 | ≈ 9,000 |
| 10 min | 1,500–1,600 | ≈ 8,400–9,000 | ≈ 18,000 |

Before generating, get the actual number from the dry run (no billed call; `--check-account` adds the free plan and quota reads):

```bash
uv run scripts/audio/elevenlabs_tts.py --project <slug> --check-account
# s01 78 / s02 79 / s03 132 / s04 90 characters (demo-hammer-feather):
# To generate: 379 characters × 1 credit/char ≈ 379 credits (budget 758 with one retake each)
```

Show that line to the user and wait for an explicit yes before `--confirm-cost`. Each billed call is appended to `logs/costs.jsonl` with the `character-cost` the API reports.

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
