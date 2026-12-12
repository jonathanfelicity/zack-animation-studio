# Test fixtures

Synthetic files for unit tests. **None of these numbers come from a real channel or video.**

| File | Used by | What it imitates |
|---|---|---|
| `youtube_studio_table_synthetic.csv` | `tests/test_research_tools.py` → `scripts/research/import_analytics.py` | A YouTube Studio "table data" export: a `Total` row, two video rows. Deliberately has **no** "Stayed to watch (%)" column, so the importer must leave `viewed_vs_swiped_pct` empty. |
| `youtube_studio_retention_synthetic.csv` | same | An audience-retention chart export (position in %, retention in %). |

The real export's column names have not been verified. Edit `config/analytics_columns.json` after comparing it with a real export.
