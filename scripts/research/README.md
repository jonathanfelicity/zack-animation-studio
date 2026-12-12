# scripts/research/

Command-line tools for the research and analytics stages. Run them from the studio root through the project venv:

```bash
uv run scripts/research/<tool>.py --help
```

They import `studio_core` from `scripts/pipeline/` and validate every JSON file they write against `schemas/`.

| Tool | Does | Writes | Status |
|---|---|---|---|
| `backlog.py` | init, next-id, check-duplicate (keyword overlap), add from a `topic.json`, list, set-status | `research/topic-backlog/backlog.json` | tested (unit tests) |
| `fetch_reference.py` | public metadata + captions of a reference video via the installed `yt-dlp` (`--skip-download`); low-res video only with `--with-video` | `research/references/ref<NNNN>.json`, `research/transcripts/ref<NNNN>.{vtt,txt}` | tested for real (5 captures on 2026-12-12; bot-check refusals between requests); `--with-video` not run |
| `transcript_metrics.py` | narration numbers from a timed transcript (words, sentences, words/s, first sentence, hook words in 3 s, pauses) for the analysis `script` and `hook` blocks | stdout (`--json`) | tested (unit tests + 3 real transcripts) |
| `ledger.py` | summary of a project's claim ledger (what blocks the script gate); add-sources to the studio source library | `research/source-library/sources.json`, optionally `claims.json → source_library_ids` | tested (unit tests) |
| `import_analytics.py` | YouTube Studio CSV export → dated snapshot, columns from `config/analytics_columns.json` | `analytics/videos/<slug>.json`, `analytics/imports/` | **untested against a real export**; tested with synthetic CSVs only |

## Examples

```bash
# Topic backlog
uv run scripts/research/backlog.py next-id --count 5
uv run scripts/research/backlog.py check-duplicate --text "What happens if you fall into Jupiter?"
uv run scripts/research/backlog.py add --topic projects/<slug>/research/topic.json --project <slug>

# Reference video (metadata + captions only)
uv run scripts/research/fetch_reference.py "https://www.youtube.com/watch?v=<id>"
uv run scripts/research/transcript_metrics.py ref0004 [--json]   # pacing numbers for the analysis

# Claim ledger
uv run scripts/research/ledger.py summary <slug> --strict      # exit 1 if a claim blocks the script gate
uv run scripts/research/ledger.py add-sources <slug> --link

# Analytics (after the user exports from YouTube Studio)
uv run scripts/research/import_analytics.py ~/Downloads/Table\ data.csv --slug <slug> --video-id <id> --dry-run
```

## Exit codes

`0` ok · `1` the check found something (duplicates, blocking claims with `--strict`, skipped duplicates on `add`) or the tool failed · `2` usage or data error (`backlog.py`, `ledger.py`).

## Limits

- **Duplicate detection** compares normalised keywords (Jaccard ≥ 0.5 or title overlap ≥ 0.8). It catches re-worded titles, not ideas with the same meaning in different words. A human judges the matches it reports.
- **fetch_reference.py** depends on the platform answering anonymous requests. Repeated requests can trigger a "confirm you're not a bot" refusal; the tool then stops with that message. It never uses browser cookies or account credentials. Automatic captions contain recognition errors.
- **import_analytics.py** reads only the columns named in `config/analytics_columns.json`. Anything missing is reported and left empty. Public counts are never written into retention fields.
- Nothing here calls a paid API.
