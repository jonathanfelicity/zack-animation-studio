# research/references/

One `ref<NNNN>.json` per reference video: URL, title, channel, publish date, duration, public counts **with the capture date**, and pointers to the transcript. Created by:

```bash
uv run scripts/research/fetch_reference.py "<url>"            # metadata + captions only
uv run scripts/research/fetch_reference.py "<url>" --with-video  # also a ≤480p copy in ref<NNNN>/ for frame sampling
```

`ref<NNNN>/` folders (downloaded video) are git-ignored and can be deleted at any time. References are studied, never reused in our videos.

## rea-video breakdowns

```bash
uv run scripts/research/rea_breakdown.py --ref ref<NNNN> --video research/references/ref<NNNN>/video.mp4
```

Writes `ref<NNNN>/rea/` (report.md / report.html, VIDEO.md, breakdown.json, storyboard.jpg, shots/, review files, studio_run.json). Offline, network blocked, nothing billed. Keep this folder after deleting the downloaded video: it backs the analysis in `research/analyses/`. See `docs/decisions/0010-rea-video.md`.
