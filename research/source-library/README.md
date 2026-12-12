# research/source-library/

`sources.json` is a JSON list, with one entry per URL: `id` (`src0001`…), `url`, `title`, `publisher`, `type` (same enum as a claim source), `accessed`, `projects` and `claims` (`<slug>:lc01`) that used it. It is created on first use by:

```bash
uv run scripts/research/ledger.py add-sources <slug> [--link]
```

`--link` writes the ids into the project's `research/claims.json → source_library_ids`. Sources without a URL (e.g. a textbook) stay in the project ledger only. A source in the library is not automatically trustworthy for a new claim: re-read it for each claim.
