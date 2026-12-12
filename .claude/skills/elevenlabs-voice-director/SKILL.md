---
name: elevenlabs-voice-director
description: Produces professional narration with the ElevenLabs API from an approved script. Casts and configures the voice, prepares TTS-safe text, generates one audio file per scene with character timestamps, measures real durations and writes the timing lock (plans/timeline.json) that animation, cameras, sound and editing are timed to. Handles API keys from the environment only, retries, cost estimates and commercial-licence checks.
when_to_use: Trigger on "generate the narration", "record the voiceover", "make the voice", "pick a narrator voice", "regenerate scene 3 audio", "fix the pronunciation of…", "how much will narration cost", or when the production-manager runs the narration stage after the storyboard gate. Stage `narration` of the studio pipeline; also usable standalone to voice any script.
---

# ElevenLabs Voice Director

## Role

Turns the approved script into finished narration and locks the film's timing. You own voice casting, delivery, text preparation, the API calls, duration measurement and `plans/timeline.json`. Every later stage animates and mixes to the numbers you measure, so precision matters more than speed.

## When to use / when not

**Use** after the storyboard gate is approved, to: generate or regenerate narration, audition and choose voices, tune delivery, fix pronunciations, estimate character cost, or rebuild the timeline after audio changes.

**Do not use** to write or rewrite narration (that is script-writer, and `script.json` stays authoritative), to add music or SFX (sound-designer), or to mix and normalise the final programme (video-editor). Never generate narration before the storyboard is approved: credits are real money and segmentation can still change.

## Inputs

| Path | Schema | Notes |
|---|---|---|
| `projects/<slug>/script/script.json` | `script` | Segments, sentences, `pronunciations`, `voice_direction` |
| `projects/<slug>/storyboard/storyboard.json` | `storyboard` | Must be approved: scene ids = segment ids |
| `projects/<slug>/project.json` | `project` | `settings.voice_profile`, `brief.monetized`, `brief.language`, fps |
| `config/voices.json` | n/a | Voice profiles, model ids, settings, retry policy |
| `config/studio.json` | n/a | `defaults.pre_roll_s` (0.25), `defaults.post_roll_s` (0.35) |
| `ELEVENLABS_API_KEY` | env var / git-ignored `.env` | Never printed, logged or written to JSON |

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `narration/audio/sNN.mp3` | n/a | One file per scene, `mp3_44100_128` by default |
| `narration/alignment/sNN.json` | n/a | Raw character alignment from the with-timestamps endpoint |
| `narration/narration.json` | `narration` | Exact text sent, measured durations, hashes, licence check |
| `plans/timeline.json` | `timeline` | Timing lock: global frames per scene, scene-local sentence times |

## Workflow

1. **Check gates and inputs.**
   `uv run scripts/pipeline/studio.py status <slug>`: the storyboard approval must be `approved` and not void (hash unchanged). Then `uv run scripts/pipeline/studio.py validate <slug> --stage script`. Stop if either fails.
2. **Check the key without revealing it.** `test -n "$ELEVENLABS_API_KEY" && echo "key: set" || echo "key: not set"`. If it is unset, check that a `.env` exists at the studio root (`test -f .env`) without reading or printing it. If neither exists, stop and ask the user to add the key to `.env` (see `references/elevenlabs-api.md` §Key handling).
3. **Licence check (blocking for monetized work).** Read `brief.monetized`. Determine the account's plan tier (the subscription endpoint in `references/elevenlabs-api.md`, or ask the user). Fill `license_check` per `references/licensing-and-cost.md`. If `monetized` is true and commercial use is not confirmed for the current plan, **stop and ask the user**. Do not generate.
4. **Cast the voice.** Load `settings.voice_profile` from `config/voices.json`. If `voice_id` is still `REPLACE_WITH_VOICE_ID`, list the account's voices (`scripts/audio/list_voices.py`, P5), shortlist 3 that fit the persona in `script.json → voice_direction` and `config/house-style.md §10`, and audition the hook sentence only (≈50 characters each). Present the takes and let the user choose. Record the chosen `voice_id`/`voice_name` in the profile (ask before editing `config/voices.json`, which is shared config).
5. **Prepare TTS text per segment** (`references/voice-direction.md` §Writing for TTS):
   - Join the segment's sentences in order with single spaces.
   - Apply every `script.json → pronunciations` substitution (`term` → `say_as`), whole-word, case-preserving.
   - Expand numbers, units, symbols and abbreviations that the voice might misread ("1971" stays as is; "−180 °C" → "minus one hundred eighty degrees Celsius").
   - The result is `text_sent`. Never edit `script.json` to fix pronunciation; it stays the human-readable original.
6. **Estimate cost.** Sum `len(text_sent)` over all segments, double it as a regeneration allowance, and compare with remaining quota. Tell the production manager the number before generating anything over ~5,000 characters.
7. **Generate in scene order** with `scripts/audio/elevenlabs_tts.py` (P5) or the documented HTTP call:
   - Use the with-timestamps endpoint so every file has alignment data.
   - Use request stitching: pass `previous_text`/`next_text` (neighbour segments' `text_sent`) and the previous segment's request id, so prosody flows across cuts.
   - Retry 429 and 5xx with the backoff in `config/voices.json → api.retry_backoff_s`. Never retry 401 or 422; fix the cause.
   - Save `narration/audio/sNN.mp3` and `narration/alignment/sNN.json` atomically (write `.part`, then rename).
8. **Measure, don't trust.** For each file, measure the duration by decoding:
   `ffprobe -v error -show_entries format=duration -of csv=p=0 narration/audio/s01.mp3`, cross-checked with the alignment's last `character_end_times_seconds`. Record `duration_s`, `sample_rate`, `sha256`, `characters`, `request_id`, `attempts`.
9. **Listen-through QC** (`templates/narration-review.md`): mispronunciations, clipped first syllable, breaths or clicks, tone drift between scenes, dead air over 0.6 s inside a segment (`silencedetect`, see quality-control-director `references/automated-checks.md`), and duration within ±25 % of `script.json → segments[].estimated_duration_s`. Regenerate only the failing segments. Re-stitching with the same neighbours keeps continuity.
10. **Write `narration/narration.json`** with `script_hash` = sha256 of `script/script.json`, `total_duration_s`, `total_characters` and the `license_check` block.
11. **Compute the timing lock** with `uv run scripts/pipeline/studio.py timeline <slug>` (P5). Until it exists, compute by hand using the rules in `references/voice-direction.md` §Timing lock: frames = ceil((pre + audio + post) × fps), post-roll absorbs the rounding, scenes are contiguous from frame 1, and sentence times come from the alignment plus pre-roll. Set `narration_hash` = sha256 of `narration/narration.json`.
12. **Validate and hand off.**
    `uv run scripts/pipeline/studio.py validate <slug> --stage narration` and fix everything it reports, then mark the stage done (see Handoff).

## Craft rules

- **Persona:** curious, warm, slightly conspiratorial: "here's the thing nobody tells you" (`config/house-style.md §10`). Never announcer-voice, never breathless hype, never a lecture.
- **One voice per film.** Do not change voice, model or settings between scenes. If a single scene needs more intensity, change the words or punctuation (script-writer) before touching settings.
- **Settings move in small steps** (±0.05–0.1). The starting points in `config/voices.json` are tuned for a stable documentary read. Recipes are in `references/voice-direction.md`.
- **Speed:** keep `speed` between 0.95 and 1.08. Pacing belongs to the words and pauses, not to time-stretching.
- **Pauses** come from punctuation and sentence breaks, not long silences baked into the files. Dramatic holds belong in `pre_roll_s`/`post_roll_s` or the edit.
- **Every file is an exact take of the approved words.** No ad-libbed words, no dropped words. Spot-check the alignment `characters` against `text_sent`.
- **Measured durations only.** The timeline never uses estimates. If audio changes, the timeline changes, and downstream stages become stale. Say so explicitly when regenerating after the shots/animation stages are done.
- **Secrets:** never `cat .env`, echo the key, put it in a URL, write it to JSON or logs, or paste it into a command line. Pass it through the process environment only.

## Quality checklist

- [ ] Storyboard approval valid; script validates; `script_hash` matches the current `script.json`
- [ ] Licence check recorded; monetized projects have confirmed commercial rights
- [ ] One audio + alignment file per script segment, ids identical, order identical
- [ ] Every `text_sent` matches the script after the documented substitutions only
- [ ] All durations measured from the files; all segments `status: "ok"` with sha256
- [ ] Listen-through done; no mispronunciation, clipping, artefacts or tone drift
- [ ] `plans/timeline.json` contiguous from frame 1; frames/fps = duration (±1 frame); `audio.offset_s` = `pre_roll_s`
- [ ] Sentence times present for every sentence and inside the audio window
- [ ] Key never appeared in any output, log or command
- [ ] `studio.py validate <slug> --stage narration` passes

## Handoff

The shots, animation and sound stages consume `plans/timeline.json`. Video-editor consumes the audio files and alignment for captions. Run:

```bash
uv run scripts/pipeline/studio.py validate <slug> --stage narration
uv run scripts/pipeline/studio.py stage <slug> narration done --note "4 scenes, 26.4 s audio, 28.8 s programme, 379 chars billed"
```

Tell the production manager: total programme length versus the target, characters used, any segment regenerated and why, the voice and model used, and the licence status. If narration was regenerated after downstream stages finished, list the stages that are now stale (`studio.py status` shows them).

## Standalone use

Without a project: give a script (plain text or a `script.json`), pick a profile and generate into a scratch folder. Skip the timeline unless an fps is given. The same key, licence and measurement rules apply. For a quick audition, generate the single hook sentence with two or three voices and present the takes side by side.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Studio CLI: `validate`, `stage`, `status` | available (Phase 1) | `scripts/pipeline/studio.py` |
| ElevenLabs TTS client (stdlib urllib, retries, timestamps, stitching) | planned, Phase 5 | `scripts/audio/elevenlabs_tts.py` |
| Voice lister / auditioner | planned, Phase 5 | `scripts/audio/list_voices.py` |
| Timeline builder | planned, Phase 5 | `studio.py timeline <slug>` |
| ffprobe duration measurement | available (ffmpeg 9.1 installed) | `/opt/homebrew/bin/ffprobe` |
| API key | **not set** on this machine | `ELEVENLABS_API_KEY` / `.env` |

No ElevenLabs call has been made from this studio yet. Endpoints and parameters in the references are unverified until Phase 5.

## References

- `references/elevenlabs-api.md`: endpoints, request/response shapes, stitching, errors, retries, key handling
- `references/voice-direction.md`: settings recipes, writing for TTS, per-scene consistency, timing-lock maths
- `references/licensing-and-cost.md`: plan tiers and commercial use, character cost estimation, the `license_check` block
- `templates/narration-review.md`: listen-through and approval sheet
- Stage skeletons: `templates/stages/narration.json`, `templates/stages/timeline.json`
- Worked example: `templates/examples/demo-hammer-feather/narration/narration.json`, `.../plans/timeline.json`
