# Render log — <title> (<slug>)

Save as `projects/<slug>/render/render-log.md`. Human-readable companion to `render/render.json`. Append, never rewrite.

## Setup

| Field | Value |
|---|---|
| Preset | <eevee_final> (`config/render_presets.json`) |
| Engine / device | <BLENDER_EEVEE / METAL> |
| Resolution | <1080 × 1920> @ <100>% · <30> fps |
| Blender | <5.2.2 LTS> |
| Colour management | <AgX / AgX - Punchy / exposure 0> |
| Disk free before render | <… GB> (`df -h ~`) |
| Other apps closed? | <yes / no> |

## Time estimate (probe frames)

| Scene | Frames | Probe frames (time each) | Max frame time | Estimate | Budget OK? |
|---|---|---|---|---|---|
| <s01> | <168> | <1: 1.8 s · 84: 2.1 s · 150: 2.4 s> | <2.4 s> | <≈ 6.8 min> | <yes> |
| **Total** | <864> | | | <≈ … min> | |

## Runs

### <YYYY-MM-DD HH:MM> — <sNN> attempt <n>

- Command: `<Blender -b scenes/sNN.blend -o //../render/frames/sNN/#### -s 1 -e N -a>`
- Result: <done / partial / failed> · frames <rendered>/<expected> · wall time <…> · avg <…> s/frame · peak memory <… MB>
- Pre-resume cleanup: <deleted zero-byte frames: 0123, 0124 / none>
- Frame check: missing <none> · invalid <none> · black frames <none (blackdetect)>
- Clip encoded: <render/clips/sNN.mov> (<yes/no>)

## Incidents

| When | Scene | Frame(s) | Symptom | Cause | Fix | Attempts |
|---|---|---|---|---|---|---|
| <date> | <s03> | <290–296> | <fireflies around feather> | <glossy caustics> | <sample_clamp_indirect 10> | <2> |

## Sign-off

- [ ] Every scene `done` in `render/render.json` (frames_rendered == frames_expected, no missing or invalid frames)
- [ ] No unexpected black frames (blackdetect clean)
- [ ] Per-scene clips encoded and playable
- [ ] Incidents recorded above and in `render.json → errors`
