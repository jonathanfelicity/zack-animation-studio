# Sound Cue Sheet: {{project_title}} (`{{slug}}`)

Mix: target {{target_lufs}} LUFS · TP {{true_peak_dbtp}} dBTP · music bed {{music_bed_db}} dB · ducking {{ducking_on}}
Monetized: **{{monetized}}** → allowed licences: {{allowed_licences}}
Timeline: `plans/timeline.json` ({{total_duration_s}} s, {{fps}} fps) · Generated {{date}}

## Spotting notes (per scene)

### {{scene_id}}: {{scene_title}} ({{scene_duration_s}} s · environment `{{environment}}`)

Narration gaps (scene-local): {{gap_list}}   ← put accents here
Storyboard SFX asks: {{storyboard_sfx}}

| Cue | Kind | at_s | Sync to | What we hear | Asset id | Licence | gain_db | Fades | Spans |
|---|---|---|---|---|---|---|---|---|---|
| sfx01 | sfx | 3.10 | s02.b2 | heavy thud into lawn | thud-lawn-heavy | CC0-1.0 | −4 | 0 / natural | |
| amb01 | ambience | 0.00 | n/a | light wind, distant birds | bed-backyard-day | Pixabay CL | −8 | 1.0 / 0.5 | s01, s02 |
| sfx02 | transition | 5.15 | cut s01→s02 | house whoosh | house-whoosh-01 | original | −10 | built in | s01, s02 |

Honest-physics note (vacuum, micro or body scenes): {{physics_note}}

<!-- repeat per scene -->

## Music (reference only)

Music is planned by the music-director in `sound/music.json`. Copy its silences here so SFX leave room for them:

| Scene | Silence at_s | Duration | Reason | SFX in that window? |
|---|---|---|---|---|
| {{scene}} | {{at_s}} | {{duration_s}} | {{reason}} | none / contact-only |

## Missing / to source

| Scene | Need | Suggested search | Fallback |
|---|---|---|---|
| {{scene}} | {{need}} | {{search}} | synthesise / cut |

## Licence summary

| Asset id | Source | Licence | Commercial | Attribution text |
|---|---|---|---|---|
| {{asset_id}} | {{source}} | {{licence}} | allowed / not_allowed / unknown | {{attribution}} |

- [ ] Every cue's asset registered in `assets/registry.json`
- [ ] No `not_allowed` / `unknown` licence in a monetized project
- [ ] Attribution lines copied to the credits list
