# Final Delivery

Runs only after the user approves the final gate. `uv run scripts/pipeline/studio.py deliver <slug>` does steps 1–7 below: it checks every precondition and refuses with the list of reasons, copies the files, writes `CREDITS.md`, the production report and `manifest.json` (sha256 per file, `schemas/delivery.schema.json`), and marks the `final` stage done. If a delivery already exists it refuses; `--replace` keeps the old folder renamed `<slug>.previous-<timestamp>` (ask the user first). The steps stay here as the specification and for manual recovery. **Delivery never includes uploading or publishing.** That is the user's action.

## Preconditions (all must hold)
- `studio.py status <slug>` shows gate `final` = `approved` (not void)
- `qc/qc_report.json` verdict is `pass` or `pass_with_warnings`, and the human review was done
- Every scene in `render/render.json` is `done`
- Monetized: every used asset and the narration plan are `commercial_use: allowed`

## Output folders
```
output/
├── previews/<slug>/             # preview renders and contact sheets shared for review (any time)
├── final/<slug>/                # approved deliverables only
│   ├── <slug>_vertical_1080.mp4
│   ├── <slug>.srt
│   ├── qc_report.md
│   ├── CREDITS.md               # from templates/CREDITS.template.md
│   ├── description.txt          # optional: title, description, attribution lines for the user's upload
│   └── production_data/         # copies of all JSON documents + project.json
└── reports/<slug>.md            # time and cost report (templates/production-report.md)
```

## Steps
1. Create `output/final/<slug>/`. If it already holds a deliverable with a different hash, ask before overwriting.
2. Copy the approved video(s) and verify the sha256 matches `qc_report.json → deliverable_sha256`.
3. Copy the `.srt` and `qc_report.md`.
4. Build `CREDITS.md`. Collect every `asset_id` referenced by `cast.json`, `environments.json`, `sound.json`, `music.json`, `captions.json` (font) and `animation.json` (clips). Look each one up in `assets/registry.json` and list source, author, licence and attribution text. Add the narration line (provider, plan tier and any attribution the plan requires) and the research sources from `research/claims.json` if the user wants them in the description.
5. Copy the JSON documents to `production_data/`. Leave out audio, frames and `.blend` files.
6. Write the production report from `studio.py report <slug> --json` and `logs/costs.jsonl` into `projects/<slug>/production_report.md`, then copy it to `output/reports/<slug>.md`.
7. `studio.py stage <slug> final done` and `studio.py log <slug> "delivered to output/final/<slug>"`.
8. Tell the user the paths, the attribution lines they must paste into the description (if any), and what is left for them to do (upload, thumbnail).

## Never
- Never deliver a QC-failed or unapproved render, even if asked to "just export it". Offer a clearly labelled `DRAFT` export to `output/previews/<slug>/` instead.
- Never include `.env`, logs containing request metadata, or raw third-party asset files in `output/`.
- Never upload, schedule or publish anywhere, including through MCP tools that can post to social platforms.
