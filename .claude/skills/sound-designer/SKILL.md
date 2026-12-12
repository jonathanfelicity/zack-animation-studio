---
name: sound-designer
description: Makes each video immersive with sound effects, ambience and transition sounds that are legally cleared and locked to the picture. Identifies the sounds every scene needs from the storyboard beats, writes an ElevenLabs sound-effect prompt for each one (the user wants ElevenLabs for all audio), places cues in scene-local time synced to beats and animation, and sets the mix targets (loudness, music bed level, ducking) in sound/sound.json. Music itself (choice, licence, placement, silences) belongs to music-director in sound/music.json.
when_to_use: Trigger on "add sound effects", "sound design this", "what SFX does scene 3 need", "find free sounds for…", "is this sound OK to use commercially", "make the impact land", "set the mix levels", or when the production-manager runs the sound stage after narration. Stage `sound` of the studio pipeline. Also usable standalone for cue sheets, sourcing and licence checks. For music use music-director.
---

# Sound Designer

## Role

You design what the audience hears besides the narration and the music: the hits that sell impacts, the air that makes a place real, the whoosh that carries a cut. Every sound is timed to a visual event, cleared for the project's licence needs and balanced under the voice. You also set the mix targets that the music-director's tracks sit inside. The narration always wins.

## When to use / when not

**Use** to build or revise `sound/sound.json`, source and license SFX and ambience, design the house transition sounds, audit SFX licences, or set mix targets.

**Do not use** to choose, license or place music, or to plan music drop-outs (music-director, `sound/music.json`); to generate or edit narration (elevenlabs-voice-director); to render the final mix or normalise loudness (video-editor runs the mix from your cue sheet); or to change scene timing (timing is locked in `plans/timeline.json`; if a sound needs more time, ask the production manager to send it back to the storyboard or narration stage).

## Inputs

| Path | Schema | Use |
|---|---|---|
| `projects/<slug>/storyboard/storyboard.json` | `storyboard` | `scenes[].sfx`, `beats`, `vfx`, `transition_out`, environment and mood |
| `projects/<slug>/plans/timeline.json` | `timeline` | Scene durations and scene-local sentence times: **required** |
| `projects/<slug>/plans/animation.json` | `animation` | Track start/end times for frame-accurate sync (use if present; re-sync if it changes) |
| `projects/<slug>/sound/music.json` | `music` | Music windows and planned silences, so SFX and music don't fight (read if present) |
| `projects/<slug>/project.json` | `project` | `brief.monetized`, `brief.platforms` |
| `assets/registry.json` | `asset_registry` | Already-cleared sounds and their licences |
| `config/audio.json` | n/a | Loudness, bed, ducking and SFX gain defaults |
| `config/house-style.md §9` | n/a | House sound signature |

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `sound/sound.json` | `sound` | Mix targets + SFX/ambience/transition cue list (scene-local) + `missing[]`. No music cues: music lives in `sound/music.json` |
| `assets/sounds/<category>/<asset_id>.wav` | n/a | Prepared library files (originals kept alongside, see below) |
| `assets/registry.json` entries | `asset_registry` | One per new file, written **before** the file is used in a cue |
| `sound/cue-sheet.md` | n/a | Human-readable cue sheet from `templates/sound-cue-sheet.md` (optional, recommended for 3+ min) |

## Workflow

1. **Check inputs.** `uv run scripts/pipeline/studio.py validate <slug> --stage narration`. The timeline must exist and be current. Read `brief.monetized`: if true, every cue needs `commercial_use: "allowed"`.
2. **Spot the film** (spotting session). For each scene, walk the beats in order with the timeline's sentence times beside you and list every sound need:
   - **Hard sync** events: contacts, impacts, releases, snaps, UI devices (Measure Line draw, Time Ticker tick).
   - **Motion**: whooshes for fast moves, Ghost Trail passes, camera whips.
   - **Space**: ambience bed per environment, plus room tone or silence where honest (space and vacuum, see `references/sfx-vocabulary.md` §Vacuum).
   - **Transitions** from `transition_out`: the house whoosh plus tick at every cut that is not a hard smash cut.
   - **Music**: not yours. Read `sound/music.json` (if the music stage ran) for its silences and swells, and leave room for them.

   Map each need to a recipe in `references/sfx-vocabulary.md`.
3. **Source: ElevenLabs only.** The user asked on 2026-12-12 for ElevenLabs on all audio, so every cue gets an `elevenlabs` block and `"file": "sound/elevenlabs/<asset_id>.wav"`. Don't use the procedural synth, registry reuse or free libraries unless the user turns them back on (`config/audio.json → procedural.enabled`).
   - `prompt`: a plain physical description: event, material, size, distance, space, character. For example, "heavy steel hammer head hits packed dry soil, single dull thud, close, no reverb". Never use artist, film, game, channel or brand names, or "in the style of" (`config/audio.json → elevenlabs.prompt_denylist` refuses them). In a vacuum scene, describe what the audience should hear per `references/sfx-vocabulary.md` (felt, muffled, contact sounds).
   - `duration_s` 0.5–30, always set: this fixes the cost at 40 credits per second (an automatic length costs 200). Make it a little longer than the event; `trim_in_s`/`duration_s` on the cue cut it in the mix.
   - Ambience: `loop: true` with 8–15 s. The mix loops it over the cue window.
   - `prompt_influence` (0–1, default 0.3): raise it towards 0.6 when the model drifts from the prompt.
   - A dry run prices the plan: `uv run scripts/audio/elevenlabs_sfx.py --project <slug>`. Give the user the total credits and generate with `--confirm-cost` only after their yes (and only after the storyboard gate).
4. **Licence.** ElevenLabs cues need no registry entry. The licence is the plan recorded in `sound.json → license_check`, which the tool fills when it reads the account. Paid plans allow commercial use; the Free plan is personal use only. If the plan can't be read, it stays `unknown`, which blocks a monetized delivery.
5. **Prepare files** (house library standard, `references/mixing-levels.md` §Asset preparation): 48 kHz, 24-bit or 16-bit WAV, trimmed to the transient (no leading silence), 5 ms fade-in/out guards, SFX peak-normalised to −1 dBFS, ambience loudness-normalised to −23 LUFS (the music-director prepares music the same way). This makes `gain_db` values in cues mean the same thing for every file.
6. **Place cues** in `sound/sound.json` (scene-local seconds):
   - `id`: `sfxNN` for SFX, transitions and stingers; `ambNN` for ambience. Music is not a cue here: music-director places tracks in `sound/music.json`.
   - `at_s` is when the *audible transient* should occur minus any attack in the file. Use `trim_in_s` to skip pre-roll in the source.
   - `sync_to`: the beat id (`s02.b2`) or animation track id (`s02_t03`) it is locked to. Hard-sync cues must land within **±1 frame** (±33 ms at 30 fps) of the visual contact.
   - Cues may *start* anywhere inside their scene (`0 ≤ at_s < scene duration`). A cue that rings across a cut (whoosh tails, ambience) lists every scene it crosses in `spans_scenes`.
   - `gain_db` from the category table in `references/mixing-levels.md`. Fades on every ambience cue.
7. **Set mix targets** in `mix` from `config/audio.json`: `target_lufs` −14, `true_peak_dbtp` −1, `narration_gain_db` 0, `music_bed_db` −20, ducking on (threshold 0.05, ratio 8, attack 20 ms, release 350 ms). These apply to the music-director's tracks too. Agree any change with the music-director.
8. **Record gaps** in `missing[]` (scene, description, `suggested_search`) for anything not yet sourced. Missing sounds are allowed at this stage. Assembly will not run until `missing[]` is empty, or the production manager accepts the gaps.
9. **Audition** (once the Phase 6 mixer exists): `scripts/audio/mix.py --project <slug> --preview` renders a temporary mix against the animatic. Check sync, masking of narration, and phone-speaker translation.
10. **Validate and hand off:** `uv run scripts/pipeline/studio.py validate <slug> --stage sound`. Fix every ERROR. Warnings about files missing on disk are acceptable only while `missing[]` explains them.

## Craft rules

- **Narration first.** No SFX or music may compete with a spoken word. Big hits go in pre-roll, post-roll and sentence gaps (timeline sentence times show where those are).
- **One accent sound per beat.** Layer for weight (transient + body + tail) but keep it one *event*. A wall of effects reads as noise on a phone.
- **House signature** (`config/house-style.md §9`): soft air whoosh plus small tonal tick at scene changes, never louder than the narration. A low sub swell into a short silence before the payoff line, timed together with the music-director's drop-out (`sound/music.json → silences`).
- **Honest physics.** No airborne sound in vacuum. In space, use score, suit-borne or contact-borne sound, sub-bass felt rather than heard, and silence as a weapon (`references/sfx-vocabulary.md` §Vacuum). In micro scales, use designed tonal sounds, not literal ones.
- **Phone translation.** Every low-end hit gets a 100–250 Hz harmonic layer so it exists on phone speakers. Check the mono downmix: nothing may disappear.
- **Silence is a cue.** Plan at least one deliberate near-silence (≤ −40 dBFS beds) in every film over 30 s, usually right before the reveal.
- **No copyrighted audio** without permission: no film or TV clips, no "royalty-free" sites without a named licence. No sounds ripped from games, trailers or other channels. Their signature sounds are off-limits even if re-recorded.
- **Repetition kills.** Don't reuse the same impact twice within 10 s. Vary it with a different file or a ±2 semitone pitch shift (asetrate/atempo combination in the mix).

## Quality checklist

- [ ] Every storyboard `sfx` entry and every hard-sync beat has a cue or a `missing[]` entry
- [ ] Every cue has an `elevenlabs` block (prompt with no names, duration_s set) and `sound.json → license_check`; monetized → `commercial_use: "allowed"`
- [ ] Attribution texts collected for every `attribution_required` asset (for `CREDITS.md`)
- [ ] Hard-sync cues within ±1 frame of their beat/track; `sync_to` filled
- [ ] Every cue starts inside its scene; cross-cut cues list `spans_scenes`
- [ ] No SFX transient overlaps a stressed narration word; the sub swell lines up with the music-director's payoff drop-out
- [ ] Vacuum and space scenes follow the honest-physics rule
- [ ] Mix block matches `config/audio.json` (or deviations are noted in `meta.notes`)
- [ ] `studio.py validate <slug> --stage sound` passes with no errors

## Handoff

Video-editor reads `sound/sound.json` plus the registry to build stems and the final mix. QC reads the registry for the licensing checks.

```bash
uv run scripts/pipeline/studio.py validate <slug> --stage sound
uv run scripts/pipeline/studio.py stage <slug> sound done --note "13 cues (9 sfx, 2 amb, 2 transitions); 0 missing; all CC0/original"
```

Tell the production manager: the cue count, anything still in `missing[]`, any non-commercial or attribution-required assets, and any place where the picture needs more time for a sound to land (that is a storyboard/timeline change, not yours to make).

## Standalone use

- **Cue sheet for any storyboard:** fill `templates/sound-cue-sheet.md` scene by scene, no project needed.
- **Licence check:** given a file or URL, identify the source and licence, fill a registry entry and say plainly whether it may be used in monetized video.
- **Sourcing:** given a description ("muffled metal thud, no air"), return 3 candidates with source, licence and a `suggested_search`, or an ffmpeg synthesis recipe.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Studio CLI: `validate`, `stage`, `status` | available (Phase 1) | `scripts/pipeline/studio.py` |
| ElevenLabs sound effects (dry run by default; `--check-account` free reads; `--confirm-cost` bills; storyboard gate; costs.jsonl; resumes; decodes to 48 kHz WAV) | exists, tested (scripted HTTP stand-in in `tests/test_elevenlabs_media.py`; first live run 2026-12-12 on the demo: 10 generations, 256 credits by the response header and the account counter, 10 credits/s on the grant plan) | `scripts/audio/elevenlabs_sfx.py --project <slug> [--only sfx01] [--confirm-cost]` |
| Procedural SFX and beds (whoosh, tick, subswell, …) | exists, tested; **disabled at the user's request** (ElevenLabs only) | `scripts/audio/synth.py` |
| Mixer: narration + SFX + ambience + music stems, ducking, master to −14 LUFS / −1 dBTP, measurements into `sound.json → mix_report` | exists, tested | `scripts/audio/mix.py` |
| Final mux of the master with picture | Phase 7 (video-editor) | `scripts/editing/` |
| Licence audit + ElevenLabs-only check (`licensing_assets`, `audio_source`) | exists, tested | `scripts/qc/` |
| Audacity | **not installed** (optional, manual editing) | n/a |

**ElevenLabs cues.** A cue looks like `{"id": "sfx03", …, "file": "sound/elevenlabs/sfx-hammer-thud.wav", "elevenlabs": {"prompt": "…", "duration_s": 1.5}}`. After generation the tool adds `params_sha256`, `request_id`, `generated_at` and `credits`. Editing the prompt or length makes the file stale, and the next run regenerates only that cue. Cues may share one file (a house tick on every cut) when their `elevenlabs` blocks are identical: it is generated and paid for once, and the plan lists the others as `shared`. Different blocks on one file are refused. Order: timeline → `elevenlabs_sfx.py` dry run → user approves the credits → `--confirm-cost` → `mix.py --project <slug>`. The mix names any cue whose ElevenLabs file is missing. The example `templates/examples/demo-hammer-feather/sound/sound.json` still uses the older procedural cues, and is kept as a test fixture.

## References

- `references/free-sound-sources.md`: where to get sound effects and ambience, licence by licence, with gotchas (music: music-director `references/licensing.md`)
- `references/mixing-levels.md`: loudness targets, gain table by category, ducking, fades, stereo and mono, asset prep
- `references/sfx-vocabulary.md`: visual event → sound recipe, house signature, vacuum rules, synthesised house sounds
- `templates/sound-cue-sheet.md`: human-readable spotting and cue sheet
- Stage skeleton: `templates/stages/sound.json` · Worked example: `templates/examples/demo-hammer-feather/sound/sound.json`
