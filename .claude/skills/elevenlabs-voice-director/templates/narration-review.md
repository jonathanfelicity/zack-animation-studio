# Narration Review: {{project_title}} (`{{slug}}`)

Voice: **{{voice_name}}** (`{{voice_id}}`) · Model: `{{model_id}}` · Profile: `{{voice_profile}}`
Settings: stability {{stability}} · similarity {{similarity_boost}} · style {{style}} · speed {{speed}} · speaker boost {{use_speaker_boost}}
Script hash: `{{script_hash_short}}` · Generated: {{generated_at}} · Characters billed: {{total_characters}}
Licence: plan `{{plan}}` · commercial use **{{commercial_use}}** · attribution {{attribution_required}} · checked {{checked_at}}

## Timing summary

| Scene | Est. (script) | Measured audio | Δ | Scene length (with pre/post roll) | Frames | Takes |
|---|---|---|---|---|---|---|
| s01 | {{est}} s | {{dur}} s | {{delta_pct}} % | {{scene_s}} s | {{start}}–{{end}} | {{attempts}} |
| … | | | | | | |
| **Total** | {{est_total}} s | {{audio_total}} s | | **{{programme_s}} s** (target {{target_s}} s) | {{total_frames}} | |

Flag any Δ beyond ±25 % or a programme outside ±10 % of target.

## Listen-through (one row per scene)

Play each file at normal speed, on headphones, then once on laptop speakers.

| Scene | Words correct | Pronunciation | Start/end clean (no clipped syllable, no click) | Pace / energy matches neighbours | Artefacts (hiss, warble, breath) | Verdict |
|---|---|---|---|---|---|---|
| s01 | ☐ | ☐ | ☐ | ☐ | ☐ none | keep / retake |
| … | | | | | | |

Retake notes (scene → problem → change made):

- {{scene}}: {{problem}} → {{change}} (take {{n}})

## Boundary continuity

| Boundary | Last 3 s of A vs first 3 s of B | OK? |
|---|---|---|
| s01 → s02 | level / pace / tone | ☐ |
| … | | |

## Substitutions applied (script → text_sent)

| Scene | Original | Sent as | Reason |
|---|---|---|---|
| {{scene}} | {{term}} | {{say_as}} | pronunciation table / number / unit |

## Sign-off

- [ ] Every segment `status: ok`, durations measured, hashes recorded
- [ ] `plans/timeline.json` rebuilt from these files and validated
- [ ] Licence requirements satisfied for this project's `monetized` flag
- [ ] Production manager told: programme length, characters used, retakes, stale stages (if any)
