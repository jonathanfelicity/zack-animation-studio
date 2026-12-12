---
name: music-director
description: Decides whether a 3D explainer short needs music, then what and where. Builds a per-scene mood map (energy, tension, mood), chooses an approach (none, subtle bed, tension, cinematic, light explanatory), generates the track with ElevenLabs Music (the user wants ElevenLabs for all audio) and places it in scene-local time with fades and gain, and plans deliberate silences (the drop-out before a payoff line). Writes sound/music.json. The licence is the ElevenLabs plan's Music Terms, recorded in music.json license_check. Monetized projects need a paid plan confirmed for commercial use. Never assumes a track is free.
when_to_use: Trigger on "add music", "pick a music bed", "does this need music", "the music fights the voice", "make the reveal hit harder", "is this track OK to use", "find royalty-free music for…", or when the production-manager runs the music stage after narration. Stage `music` of the studio pipeline. Also usable standalone for music licence checks and music briefs.
---

# Music Director

## Role

You decide how music shapes the viewer's feeling, and you keep the studio legally safe while doing it. Short explainers often work best with very little music: a quiet bed that lifts curiosity, a drop-out that makes the payoff line land, and no music where silence is more honest (space, tension). The narration always wins, and you never use a track whose licence you have not read and recorded.

## When to use / when not

**Use** to write or revise `sound/music.json`, choose or license a track, plan silences, set music levels and fades, check a track's licence, or write a music brief for a composer.

**Do not use** to:
- place SFX, ambience or transition sounds (sound-designer, `sound/sound.json`),
- set the global mix targets or ducking (sound-designer writes `sound.json → mix`; you work inside them),
- render the mix (video-editor),
- change scene timing (timing is locked in `plans/timeline.json`).

## Inputs

| Path (in `projects/<slug>/`) | Schema | Use |
|---|---|---|
| `storyboard/storyboard.json` | storyboard | Scene purposes, beats, transitions, mood notes |
| `plans/timeline.json` | timeline | Scene durations, sentence windows (where words are) |
| `design/style.json` | style | `intensity_arc` per scene, if present |
| `story/story.json` | story | Tone, climax, ending: the emotional arc |
| `project.json` | project | `brief.monetized`, `brief.platforms` |
| `assets/registry.json` | asset_registry | Cleared tracks and their licences |
| `config/audio.json` | n/a | `music.bed_db_under_narration` (−20), ducking defaults |
| `config/house-style.md` §9 | n/a | House sound signature (bed level, drop-out) |

Stage dependencies: music ← storyboard, narration.

## Outputs

| Path | Schema | Notes |
|---|---|---|
| `sound/music.json` | `music` | `approach`, `mood_map` (one row per scene), `tracks` (`musNN`), `silences`, `rationale` |
| `assets/music/<asset_id>.<ext>` | n/a | Prepared track (original download kept as `<asset_id>.orig.<ext>`) |
| `assets/registry.json` entries | asset_registry | Type `music`, written **before** the track appears in music.json |
| `sound/music-brief.md` | n/a | Optional: `templates/music-brief.md`, for sourcing or a composer |

Schema rules: `approach: "none"` means `tracks` must be empty; any other approach needs at least one track. The cross-check refuses a track or silence that starts outside its scene, an unknown scene id, and (in monetized projects) a track whose `asset_id` is not in the registry.

## Workflow

1. **Check inputs:** `uv run scripts/pipeline/studio.py status <slug>`. Then `uv run scripts/pipeline/studio.py stage <slug> music start`, which scaffolds `sound/music.json` with approach `none`.
2. **Mood map.** For each scene, rate `energy` and `tension` from 0 to 10, pick a `mood` (curiosity, wonder, tension, danger, reveal, calm, humour, resolution) and decide `music_on`. Follow the story's arc and the style's `intensity_arc`. Method: `references/scoring-to-picture.md` §1.
3. **Choose the approach.** Default to `subtle_bed` for curiosity explainers and `none` when the film is short and the SFX carry it. Use `tension` or `cinematic` only when the story's stakes rise (danger, scale shock). Write the reason in `rationale`.
4. **Plan silences first.** Mark where music must drop out: the beat before the payoff line, vacuum or space reveals, a shock moment. Each silence gets `scene_id`, `at_s`, `duration_s` and `reason` (§3).
5. **Make the track with ElevenLabs Music.** The user asked on 2026-12-12 for ElevenLabs on all audio. Don't use procedural beds, registry reuse or library tracks unless they turn that back on (`config/audio.json → procedural.enabled`).
   - Write the brief (`templates/music-brief.md`), then turn it into the track's `elevenlabs` block with `"file": "sound/elevenlabs/<asset_id>.wav"`.
   - `prompt`: genre-neutral musical description: mood, tempo in BPM, key feel, instrumentation, dynamics, and where it builds or thins out. For example, "calm curious instrumental bed, 96 BPM, soft marimba ostinato and warm pads, gentle build, no drums until the last third".
   - Never name an artist, band, song, album, film score, game or channel, and never quote lyrics. The Music Terms §2.1 forbid it, and `config/audio.json → elevenlabs.prompt_denylist` refuses common forms.
   - `force_instrumental` stays true (the default), so the bed never competes with the narration.
   - `duration_s` 3–300. Omit it to size the track from its timeline window plus 1 s.
   - Model `music_v2_5` (v1 is deprecated).
   - Cost: the FAQ says about 900 credits per minute (varies by plan), but this account was charged about 2,290 per minute (1,069 credits for 28 s, 2026-12-12); the dry run quotes 2,300 per minute. A dry run prices it: `uv run scripts/audio/elevenlabs_music.py --project <slug>`. Give the user the estimate and run `--confirm-cost` only after their yes (and only after the storyboard gate).
6. **Licence.** No registry entry: `music.json → license_check` records the plan, which the tool fills from the account. Music Terms (09 Oct 2026):
   - The API needs a paid plan (Starter+).
   - Starter+ may use the music commercially online and offline, except film, TV, radio and Studio Games.
   - No attribution from Starter up. Free-Pro are "for individual use only"; a company needs Scale+.
   - The track itself may not be released on music-streaming services on Free/Starter.
   - YouTube's AI-content disclosure rules apply (§4.4).

   `unknown` blocks a monetized delivery.
7. **Place it.** Give `start_scene`/`start_s`, optional `end_scene`/`end_s`, `trim_in_s` to start on a musical phrase, and fades (in 1–2 s or on a downbeat; out 2–3 s or end on a hit). Set `gain_db` 0 on a −23 LUFS-prepared track; the mixer applies the bed level and ducking from `sound.json → mix`. Align phrase changes with scene cuts where the tempo allows (§2).
8. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage music`. Fix every error.
9. **Audition** with `uv run scripts/audio/mix.py --project <slug> --preview`. Check that the music never masks a stressed word, that the drop-out lands, and that it still reads on phone speakers.
10. **Done:** `uv run scripts/pipeline/studio.py stage <slug> music done --note "<approach>; <n> tracks; licences: …"`.

## Craft rules

- **Narration first.** The bed sits about 20 dB under the voice (`config/audio.json`), with ducking. No vocals and no busy melody in the voice's frequency range (300 Hz–3 kHz) while words play.
- **Less is more in 30–60 s.** One track or none. Avoid music edits inside a short unless they land on a cut.
- **Silence is a tool.** Every film over 30 s gets one planned drop-out or deliberate quiet. Vacuum scenes get score only (no "airborne" music cues pretending to be diegetic).
- **Honest emotion.** Music must not exaggerate danger the facts do not support. If the script hedges ("probably"), the score does not scream catastrophe.
- **Originality.** Never imitate another channel's music signature, intro sting or recognisable theme, and never use a "sound-alike" of a commercial track.
- **Never assume free.** "Royalty-free" is not a licence, and "no copyright music" compilations are not sources. A track found on a video site is not cleared. Without a licence you can name, link and save, there is no track.
- **Platform scope.** Some library licences cover only one platform or need an active subscription when published. Record the scope in the registry `license.notes`, and compare it with `brief.platforms`.

## Quality checklist

- [ ] The mood map covers every timeline scene; approach and rationale fit the story arc
- [ ] At least one planned silence or drop-out (films > 30 s), placed before the payoff or reveal
- [ ] Every track: registered first, licence read at the source today, `verified_at` set, proof saved
- [ ] Monetized: every track `commercial_use: "allowed"` and its platform scope covers `brief.platforms`
- [ ] Attribution text collected for every `attribution_required` track (goes into CREDITS.md)
- [ ] Track and silence windows sit inside their scenes; fades set
- [ ] `studio.py validate <slug> --stage music` passes

## Handoff

The video-editor builds the music stem from `sound/music.json`, applies `sound.json → mix` (bed level, ducking) and renders the silences. QC checks the music licences and audibility (`licensing_*`, `narration_clarity`).

Tell the production manager: the approach, the tracks with their licences and scope, any attribution required, any platform where a track may not be used, and the planned silences.

## Standalone use

- **Licence check:** given a track URL or file, find the licence at the source, fill a registry entry, and say plainly whether it can be used in monetized video on each platform, or that you could not determine it (`unknown`).
- **Music brief:** fill `templates/music-brief.md` for a composer or a library search.
- **Mood map** for any storyboard, without a project.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Studio CLI validate / stage / status (incl. music cross-checks) | available | `scripts/pipeline/studio.py` |
| ElevenLabs Music (dry run by default; `--check-account`; `--confirm-cost` bills; storyboard gate; costs.jsonl; prepared to −23 LUFS) | exists, tested (scripted HTTP stand-in in `tests/test_elevenlabs_media.py`; first live run 2026-12-12 on the demo: one 28 s instrumental bed, prepared to −23 LUFS; no cost header returned, so the log holds the estimate) | `scripts/audio/elevenlabs_music.py --project <slug> [--confirm-cost]` |
| Procedural music beds (`pad`, `pulse`) | exists, tested; **disabled at the user's request** (ElevenLabs only) | `scripts/audio/synth.py` |
| Music stem in the mix: bed level `mix.music_bed_db` under narration, sidechain ducking, `silences` drop-outs with short ramps, looping of short tracks | exists, tested (example mix: narration 26 LU over music) | `scripts/audio/mix.py` |
| Licence audit + ElevenLabs-only check (`licensing_assets`, `audio_source`) | exists, tested | `scripts/qc/` |

**ElevenLabs tracks.** After generation the tool adds `params_sha256`, `request_id`, `song_id` (if returned), `generated_at` and `credits`. Changing the prompt or length makes the file stale, and the next run regenerates it. Keep `gain_db: 0`: the file is prepared to −23 LUFS, and the mixer sets the bed level and ducking. A silence must end inside its scene, or `mix.py` refuses the plan and asks for re-timing. The example's `mus01` is still a procedural bed, kept as a test fixture.

## References

- `references/licensing.md`: how to verify a music licence, registry fields, platform scope, proof, red flags.
- `references/scoring-to-picture.md`: mood map, energy and tension, phrase alignment, drop-outs, levels and ducking.
- `templates/music-brief.md`: brief for library search or a composer.
- Schema `schemas/music.schema.json` · Skeleton `templates/stages/music.json` · Example `templates/examples/demo-hammer-feather/sound/music.json`.
