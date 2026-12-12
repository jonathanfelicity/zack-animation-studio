# analytics/videos/

`<slug>.json` per published video, schema `analytics` (template: `templates/library/analytics.json`). `attributes` describe how the video was made (topic category, hook category and device, duration, words, devices). `snapshots` are dated readings, each naming its `source` and, for imports, the `source_file` in `analytics/imports/`.

Add a snapshot only from a real export or from numbers read off YouTube Studio by the user (`source: youtube_studio_manual`). Validate with `uv run scripts/pipeline/studio.py validate-file analytics/videos/<slug>.json --schema analytics`.
