# scripts/rendering: render runner and frame checks

The frame layout and file contract are defined in `docs/architecture/media-contracts.md`. Blender rules: `.claude/rules/blender-python.md`.

| Path | Runs in | Purpose |
|---|---|---|
| `render_scene.py` | uv (driver) | Resumable per-scene PNG render through headless Blender. Records progress in `render/preview.json` (`--kind preview`) or `render/render.json` (`--kind final`) |
| `check_frames.py` | uv | Read-only frame QC: missing, zero-byte, unreadable/truncated, black or wrong-size frames, printed as ranges to re-render |
| `frames.py` | uv (library) | Shared helpers: PNG chunk walk (signature, IHDR, CRCs, IEND), sequence scan, ffmpeg black detection, range parsing |
| `blender_render_job.py` | Blender | Job script used by `render_scene.py`. Checks the .blend against the plan, applies the preset and renders, printing `STUDIO_*` progress lines |
| `bench_scene.py` | Blender | Builds the synthetic test scenes: `simple` (unit tests), `bench` (preset timing), `--black` (black-frame tests) |
| `benchmark.py` | uv | Times every preset on this machine; `--write-config` stores the result in `config/render_presets.json → presets.<name>.measured` |

## render_scene.py

```bash
uv run scripts/rendering/render_scene.py --project <slug|path> --scene s03 --kind preview
uv run scripts/rendering/render_scene.py --project <slug> --all --kind final [--preset cycles_final]
uv run scripts/rendering/render_scene.py --project <slug> --scene s03 --kind preview --frames 40-60
```

- **Input:** `scenes/<sNN>.blend`. The frame range must be 1..N, where N is the scene's `frames` in `plans/timeline.json`. fps must be 30 and the scene needs a camera. A mismatch fails the scene; the .blend is never silently retimed. With no timeline, the .blend's own range is used and a warning is printed.
- **Output:** `render/preview/frames/<sNN>/NNNN.png` or `render/frames/<sNN>/NNNN.png`, RGB 8-bit, at the delivery size × the preset's `resolution_percentage`.
- **Preset:** given with `--preset`, otherwise `config/studio.json defaults.render_preset` for previews, or `design/style.json render_preset_final` (falling back to `eevee_final`) for finals.
- **Resume:** overwrite is off and placeholders are on. Before rendering, zero-byte, truncated/unreadable and wrong-size frames are deleted, so a killed run just restarts with the same command and only renders what is missing. Frames that are already valid keep their mtime.
- **Stale frames:** if the .blend's sha256 or the preset differs from what the manifest recorded, the scene's frames are deleted and rendered again. `--keep-stale` keeps them.
- **Black frames:** after the render, frames that are ≥99 % pixels at luma ≤12 (`blackframe`, full-range grey) count as invalid. The scene goes `failed` or `partial`, and the black frames stay on disk for inspection. `--redo-black` deletes them before rendering; `--allow-black` accepts them (for example, a deliberate fade).
- **Manifest:** per scene: `status` (pending → rendering → done/partial/failed), `frames_expected`, `frames_rendered` (valid frames on disk), `missing_frames`, `invalid_frames`, `attempts` (only counted when something had to be rendered), `errors`, `avg_frame_s`, `render_time_s` (accumulated), `peak_memory_mb` (Blender process max RSS via `wait4`), `preset`, `blend_file`, `blend_sha256`, `started_at`, `finished_at`. A scene left at `rendering` means the run was interrupted. The runner also accepts the skeleton that `studio.py stage start` scaffolds: it sets `kind` and `frames_dir` to the contract and keeps only timeline scenes.
- **Logs:** to the console (stderr, through the shared redacting logger) and `logs/production.log`, plus one `render_scene` event per scene in `logs/events.jsonl`.
- **Exit codes:** 0 = every requested scene complete; 1 = a scene is partial or failed (manifest written); 2 = bad arguments or missing input (no project, no .blend, a scene whose last build failed in `scenes/build_report.json`, `--frames` outside 1..N, unknown preset); 130 = interrupted.

## check_frames.py

```bash
uv run scripts/rendering/check_frames.py --project <slug> --kind preview [--scene s03] [--json]
uv run scripts/rendering/check_frames.py --dir path/to/frames --frames 1-48 [--size 540x960]
```

Project mode reads the manifest and the timeline for each scene's range, folder and expected size. `--deep` verifies every chunk CRC; by default only the signature, IHDR, chunk structure and IEND are checked. `--no-black` skips the ffmpeg pass. It never deletes anything. Exit codes: 0 = all frames good, 1 = problems found (the ranges are listed), 2 = bad arguments.

## Measured frame times (Apple M5, macOS 27.2.1, 2026-12-12)

`uv run scripts/rendering/benchmark.py --frames 5 --write-config` on the `bench` scene: displaced ground, 40 instanced rocks, a figure, sun + area light, sky. Steady = mean of frames 2–5.

| Preset | Output | First frame | Steady s/frame | Peak RAM | 30 s Short (900 frames) |
|---|---|---|---|---|---|
| workbench_layout | 540×960 | 0.18 s | 0.03 s | 0.4 GB | ≈0.5 min |
| eevee_preview | 540×960 | 0.28 s | 0.13 s | 0.4 GB | ≈2 min |
| eevee_final | 1080×1920 | 1.0 s | 0.88 s | 0.5 GB | ≈13 min |
| cycles_final | 1080×1920 | 7.8 s | 6.4 s | 3.5 GB | ≈1.6–2.2 h |

Real scenes with characters, volumetrics or heavy VFX will be slower: re-run the benchmark on a built scene with `--blend scenes/<sNN>.blend`. The Cycles figure varied between runs (8.6 vs 6.4 s/frame) because the GPU was shared with other jobs.

## Tests

`tests/test_rendering.py` covers PNG inspection, black detection, the check_frames CLI, a real SIGKILL-and-resume of a 48-frame render, stale-preset discard, partial `--frames` runs, scaffolded manifests, plan mismatches and black renders. It takes about 20 s.
