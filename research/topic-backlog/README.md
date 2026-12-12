# research/topic-backlog/

`backlog.json` (schema `topic_backlog`) lists every idea the studio has evaluated, with its status (`proposed`, `shortlisted`, `selected`, `in_production`, `published`, `rejected`, `parked`) and normalised keywords for duplicate detection.

```bash
uv run scripts/research/backlog.py next-id --count 5                    # number new candidates studio-wide
uv run scripts/research/backlog.py check-duplicate --text "<idea>"      # exit 1 if similar ideas exist
uv run scripts/research/backlog.py add --topic projects/<slug>/research/topic.json --project <slug>
uv run scripts/research/backlog.py set-status t0003 rejected --reason "<why>"
uv run scripts/research/backlog.py list
```

Never edit it by hand while a script is writing to it; every write is schema-validated.
