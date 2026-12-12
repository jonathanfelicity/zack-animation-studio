# Production report template

Written at delivery to `projects/<slug>/production_report.md` and copied to `output/reports/<slug>.md`. Build it from `uv run scripts/pipeline/studio.py report <slug> --json` (stage timing and attempts), `logs/costs.jsonl` (billed calls) and `render/render.json` (render times). Only report measured numbers. Where a number was not recorded, write "not recorded" rather than estimating it silently.

---

# <Title> (`<slug>`): production report

**Delivered:** <date> · **Duration:** <s> s · **Format:** <w>×<h> @ <fps> fps · **QC:** <verdict>

## Time
| Stage | Status | Attempts | Measured time |
|---|---|---|---|
| topic | Completed | 1 | <min> |
| … | | | |

Measured stage time: <total> min. This is wall time between the last start and done of each stage, so it includes idle time while waiting for the user. Gate waiting time is listed separately below.

| Gate | Requested | Approved | Waited |
|---|---|---|---|
| topic | <time> | <time> | <duration> |
| … | | | |

## Render
| Scene | Preset | Frames | Avg s/frame | Render time | Peak memory |
|---|---|---|---|---|---|
| s01 | <preset> | <n> | <s> | <min> | <MB> |

## Costs
| Service | Units | Plan / rate basis | Estimated cost | Source |
|---|---|---|---|---|
| ElevenLabs TTS | <characters> characters | <plan> | <amount or "within plan quota"> | logs/costs.jsonl |
| <other billed API> | | | | |

Free/local tools used: Blender <version>, FFmpeg <version>, Python. No cost.

## Retakes and issues
- <stage>: <what failed, attempts, fix>

## Lessons for the next production
- <one line each; also feed analytics-improvement-director>
