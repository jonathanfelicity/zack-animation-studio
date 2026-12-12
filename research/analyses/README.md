# research/analyses/

One `ref<NNNN>.json` per analysed video, schema `reference_analysis` (`schemas/reference_analysis.schema.json`). The blank template is `templates/library/reference_analysis.json`; the method is `.claude/skills/reference-video-analyst/references/analysis-method.md`.

Every section states its `basis`: `measured` (from transcript timing, frame grabs or metadata), `estimated` (approximate from viewing) or `assumed`. Validate with:

```bash
uv run scripts/pipeline/studio.py validate-file research/analyses/ref0001.json --schema reference_analysis
```
