# analytics/ (studio level)

Performance records of published videos, one `videos/<slug>.json` per video (schema `analytics`). Numbers come **only** from YouTube Studio exports or manual entry from Studio, or are clearly marked public counts. Nothing is estimated or invented. Public counts never stand in for retention, swipe rate or watch time (the schema rejects those fields on a `public_counts` snapshot).

| Folder | Holds |
|---|---|
| `videos/` | `<slug>.json`: production attributes plus dated snapshots |
| `imports/` | Copies of the CSV exports each snapshot was read from (`<slug>_<date>.csv`) |

Import: `uv run scripts/research/import_analytics.py <export.csv> --slug <slug> --video-id <id>`. **The importer is untested against a real export**: check `config/analytics_columns.json` first. The review method is the analytics-improvement-director skill.
