# research/ (studio level)

Knowledge that outlives a single production. Per-project research (topic choice, claim ledger, report) lives in `projects/<slug>/research/`.

| Folder | Holds | Written by |
|---|---|---|
| `references/` | `ref<NNNN>.json`: public metadata of a reference video, captured with a date | `scripts/research/fetch_reference.py` |
| `transcripts/` | `ref<NNNN>.vtt` (captions as published) and `.txt` (plain, timed) | `scripts/research/fetch_reference.py` |
| `analyses/` | `ref<NNNN>.json`: shot-by-shot analysis, schema `reference_analysis` | reference-video-analyst skill |
| `topic-backlog/` | `backlog.json`: every evaluated idea and its status, schema `topic_backlog` | `scripts/research/backlog.py` |
| `source-library/` | `sources.json`: sources reused across projects, one entry per URL | `scripts/research/ledger.py add-sources` |

Rules: public view counts are recorded with their capture date and are never treated as retention data. Analyses record other channels' styles in order to avoid copying them, never as a target.
