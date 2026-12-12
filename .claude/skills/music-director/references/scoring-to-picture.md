# Scoring to picture

## 1. Mood map

One row per timeline scene in `sound/music.json → mood_map`.

| Field | Scale | How to choose |
|---|---|---|
| `energy` | 0–10 | Pace of picture and narration. Hook 4–6, explanation 3–5, reveal or climax 6–8, resolution 2–4 |
| `tension` | 0–10 | Unanswered question or danger. It rises toward the payoff and falls after it |
| `mood` | curiosity, wonder, tension, danger, reveal, calm, humour, resolution | The feeling the scene should leave |
| `music_on` | bool | False for vacuum silence, a shock beat, or when the SFX carry the scene |

Read the story arc (`story.json → scene_progression[].tension`), the style's `intensity_arc` and the storyboard's scene purposes. Music follows the story; it never leads it. If the map is flat (all 4s), the film probably needs `approach: "none"` or one subtle bed.

| Approach | Use when | Feel |
|---|---|---|
| `none` | ≤ 30 s films carried by SFX; serious or sensitive topics; vacuum-heavy films | Clean, documentary |
| `subtle_bed` | Most curiosity explainers (house default) | Light pulse, sparse, mid-tempo (80–110 BPM) |
| `light_explanatory` | Playful everyday-object topics | Plucked, bright, gentle |
| `tension` | Danger or survival scenarios with real stakes | Low drones, slow pulse, rising |
| `cinematic` | Scale-shock and space reveals | Swells and pads, one big hit at the reveal |

## 2. Aligning music to picture

- **Tempo to cuts:** at 30 fps, one beat lasts 1800 / BPM frames (90 BPM = 20 frames, 120 BPM = 15). If scene cuts land within ±3 frames of a downbeat, trim (`trim_in_s`) so a downbeat sits on the main cut. Never move the cut; the timeline is locked.
- **Phrase changes** (a new section of the track) go on scene changes where possible. Use a single continuous track rather than edits inside a short.
- **Hit points:** the reveal or payoff gets either a musical hit (a downbeat or swell peak) or a drop-out (§3), never both on the same frame.
- **Start:** music can start under the hook from frame 0, quietly (fade in 0.5–1 s), or enter after the hook question to let the first line land dry.
- **End:** end on a hit or resolve within the last scene's post-roll. Never let a track run past the programme length; the mixer pads with silence, it does not loop.

## 3. Silences and drop-outs

Each silence is `scene_id`, `at_s` (scene-local), `duration_s`, and a `reason`.

| Purpose | Placement | Length |
|---|---|---|
| **Payoff drop-out** (house signature) | Fade out ~0.3 s before the payoff sentence starts (timeline sentence window) and return after it | Payoff sentence plus 0.3–0.8 s |
| **Vacuum honesty** | The whole space or vacuum beat, or an under-bed of sub-bass only | Scene length |
| **Shock beat** | On the shock frame, after a swell | 0.5–1.5 s |
| **Reveal breath** | After a sub swell (sound-designer) and before the reveal line | 0.3–0.8 s |

Check silences against the sound-designer's cues. A silence in music is not a silence in the film if SFX play there; decide together which carries the moment.

## 4. Levels and ducking

- Prepared tracks are loudness-normalised to −23 LUFS, so `gain_db` 0 means "house bed level before the mix". Use ±3 dB to correct an unusually hot or quiet track.
- The mixer applies `sound.json → mix.music_bed_db` (−20 dB under narration, from `config/audio.json → music.bed_db_under_narration`) plus sidechain ducking keyed by narration (threshold 0.05, ratio 8, attack 20 ms, release 350 ms). Release below 250 ms "pumps" between words.
- Music without narration (an outro, or a wordless beat): `config/audio.json → music.solo_db` (−6). Ask the video-editor to automate it, or note it in `edit_notes`.
- Fades: in 1–2 s, or on a downbeat; out 2–3 s, or ending on a hit; drop-out fades 0.2–0.4 s.
- Phone check: the music must not mask consonants. If a stressed word disappears on laptop speakers, lower the bed or choose sparser music. Don't raise the narration.

## 5. Common failures

| Symptom | Cause | Fix |
|---|---|---|
| Words hard to hear | Busy mid-range music, or a bed too high | A sparser track, −3 dB, check ducking |
| Reveal feels flat | Music keeps going under the payoff | Add a payoff drop-out |
| Film feels like an ad | Bright stock track over a serious topic | `none` or `subtle_bed` with low energy |
| Ending sounds cut off | Track runs past the programme | `end_s` plus a 2–3 s fade, or end on a hit |
| Copyright claim after upload | Track registered with a claim system | Use original music, or a track whose page states it is not registered; record that in the registry notes |
