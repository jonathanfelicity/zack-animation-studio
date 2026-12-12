# Edit Notes: {{project_title}} (`{{slug}}`)

Assembled {{date}} · Timeline {{total_frames}} frames / {{total_duration_s}} s @ {{fps}} fps · Narration hash `{{narration_hash_short}}`

## Inputs used

| Item | Value | Status |
|---|---|---|
| Render manifest | `render/render.json` ({{n_scenes}} scenes, preset `{{render_preset}}`) | all done ☐ |
| Clips | `render/clips/` ({{clip_codec}}) | frame counts = timeline ☐ |
| Narration | {{n_segments}} files, voice `{{voice_name}}` | ok ☐ |
| Sound cues | {{n_cues}} cues, missing: {{n_missing}} | ☐ |
| Captions | method `{{caption_method}}`, source `{{caption_source}}`, font `{{font}}` | ☐ |

## Picture

| Scene | Frames (timeline) | Clip frames | Transition in | Treatment | Notes |
|---|---|---|---|---|---|
| s01 | {{f}} | {{f}} | n/a | n/a | |
| s02 | {{f}} | {{f}} | {{storyboard_transition}} | cut / R3c dip / R3d dissolve ({{k}} frames) | |

Programme frames: {{programme_frames}} (must equal {{total_frames}}) ☐

## Audio

| Stem | Peak | Notes |
|---|---|---|
| narration | {{dB}} dBFS | high-pass 80 Hz |
| sfx | {{dB}} dBFS | |
| ambience | {{dB}} dBFS | |
| music | {{dB}} dBFS | bed {{music_bed_db}} dB, ducking {{ratio}}:1 |
| **master** | **{{lufs}} LUFS / {{tp}} dBTP** | loudnorm pass 1 in: {{input_i}} LUFS |

## Outputs

| Delivery | File | Resolution | Frames | Duration | LUFS | dBTP | Size | Status |
|---|---|---|---|---|---|---|---|---|
| vertical_1080 | `edit/{{slug}}_vertical_1080.mp4` | 1080×1920 | {{frames}} | {{dur}} s | {{lufs}} | {{tp}} | {{MB}} MB | done / failed |

## Spot checks

- [ ] Narration onset s01–sNN within ±1 frame of the timeline
- [ ] 3 hard-sync SFX checked: {{cue_ids}}
- [ ] Captions checked at: first caption, a highlight change, the last caption
- [ ] Watched once full-screen on a phone-sized window with sound, once muted (captions carry the story)

## Workarounds / deviations

- {{note}} (why, and which stage should fix it properly)

## Commands

All commands are recorded in `edit/edit.json → ffmpeg_commands` ({{n_commands}} entries).
