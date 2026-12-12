# 0010: rea-video for reference-video breakdowns

**Status:** accepted for analysis only (2026-12-12). Tested offline on the demo, where the true answer is known, and on a generated clip. It is wired into the `reference-video-analyst` skill through `scripts/research/rea_breakdown.py`. Its remake commands are not used.

## Context

The user asked to use rea-video (github.com/JuneYaooo/rea-video) to learn how successful videos are built, shot by shot: storytelling, cinematography, 3D production, audio and production method. That knowledge then feeds an original storyboard and the Blender pipeline.

## What is installed (inspected 2026-12-12)

| Item | Finding |
|---|---|
| Install state | Already on the machine before this work: a Claude Code plugin (`rea-video` 0.1.0, skill `rea-video:rea-video`, 79 MB in `~/.claude/plugins/cache/rea-video/`) and the CLI as an isolated uv tool (`~/.local/bin/rea-video` → `~/.local/share/uv/tools/rea-video`, Python 3.12.12, 340 MB). Nothing was reinstalled or overwritten. |
| Licence | Apache-2.0. Separately downloaded model weights carry their own licences: BandIt v2 is CC BY-SA 4.0. |
| Dependencies | numpy, opencv-python-headless, Pillow, PyYAML, videomd, onnxruntime; rapidocr-onnxruntime (OCR) and sherpa-onnx (speech) are installed too. It uses the system FFmpeg 9.1 / ffprobe. |
| Network | Optional: a vision model (`REA_VLM_*`, `GEMINI_API_KEY`, or the local `claude` CLI) and first-use model downloads. Without them it runs fully offline and free. |
| First-use downloads | Face model (YuNet, from the official opencv_zoo GitHub, pinned commit). Voice/music separation (UVR MDX-Net, ~67 MB, TRvlvr/model_repo releases). Sound-effect separation (BandIt v2, ~149 MB, hosted in a third-party repo `xuankhanh/MediaDownloader`; SHA-256 pinned in the code). Speech (~160 MB) and speakers (~35 MB). **None has been downloaded:** `~/.cache/rea-video/models/` is empty. |
| Remake side | Remake plans default to MiniMax H3, a paid AI video model. `remake`, `remake-run`, `capsule`, `capsule-draft`, `assemble` and `drive` hand off to Capsule Cinema (billed generation). The plugin's skill also tells the agent to list remake services, including a sponsor. |

## Test results (measured 2026-12-12)

**Our own demo video** (26.8 s, 1080×1920; every shot is a Blender EEVEE render; ElevenLabs voice, music and effects). Offline mode, network blocked, run twice with identical results:
- **Time:** 22 s and 17 s.
- **Cuts:** 6 of 6 found, each on the right frame. Planned cuts at 7.386 s and 16.026 s were reported at 7.400 s and 16.033 s, the same frames at 30 fps.
- **Captions:** 24 caption lines found, matching our 24 caption chunks.
- **Sound effects:** 8 "possible sound effects" (unconfirmed). We placed 9 effect cues plus 2 ambience beds.
- **Production method:** 4 of 6 shots correctly called 3D render before review. Shot 1, a slow push-in on Theo while his arms move, was called "still image + pan/zoom" at 83 %. Shot 2 was called "code/template render" at 62 %. After the agent review (Claude Code looked at the frames and filled `review_answers.json`, then `apply-review`), the verdict became 3D render 100 %.
- **Still wrong after review:** the music is guessed to be "stock library music" (it is ElevenLabs-generated), and the overall label still says "Mixed production" because of the caption overlay.

**A generated 3-second clip** (test pattern, then a flat colour): 2 shots, "code / template render 100 %", 3.3 s. This is the automated test in `tests/test_rea_breakdown.py`.

**What that means:** cuts, caption timing and pacing numbers can be treated as measured. Production-method labels are estimates and need the visual review every time, even on a clean, original file.

## Decision

1. Use rea-video in the **reference analysis** stage, through `scripts/research/rea_breakdown.py`:
   - It runs `decompose` with the vision model, stems, speech and speakers off.
   - On macOS it denies network access with `sandbox-exec`, so nothing is downloaded or uploaded.
   - It writes a run record (`studio_run.json`) and prepares `rea-video review`.
   - Claude Code then does the visual review and `apply-review --by claude_code`. Analysis records say `breakdown_tool.reviewed: true` only after that.
2. Outputs stay with the reference in `research/references/<id>/rea/` (git-ignored, because the repository is public): `report.md`, `report.html`, `VIDEO.md`, `breakdown.json` and the review files. The downloaded source video itself is deleted after the analysis, as before.
3. `research/analyses/<id>.json` (schema `reference_analysis`) records what we learn:
   - **Per shot:** `production_method` with label, confidence, source (`rea-video tools`, `rea-video + agent review`, `rea-video + vlm` or `viewing`) and evidence. Always an estimate.
   - **Per shot:** `our_method`, how the studio would build that *kind* of shot (`blender`, `ffmpeg`, `blender+ffmpeg`, `caption_overlay`, `stock_licensed`, `ai_video_needs_approval`, `not_applicable`).
   - **Top level:** `breakdown_tool` (name, version, mode, reviewed, report paths, corrections).
4. **Remake planning, the studio's way.** rea-video's "Part two · Remake plan" is not used as a production plan. A shot-for-shot remake of someone else's video would copy its distinctive scene sequence. That breaks `.claude/rules/originality.md` and §6 of the user's own request. Its AI-generation route would also use paid AI video, which the user's standing instruction excludes. Instead:
   - The analysis distils **techniques**: hook mechanics, shot grammar, pacing, how sound lands on visual events.
   - The analysis records `our_method` for each kind of shot.
   - The storyboard-director applies those techniques to **our own** story, characters and look, producing the per-shot plan the request lists: duration, purpose, camera, lighting, materials, animation, sound, assets, method and Blender instructions.
   - A shot whose best route really is AI video is marked `ai_video_needs_approval` and goes to the user. It is never generated by default.
5. These commands are not run in this studio: `remake`, `remake-run`, `capsule`, `capsule-draft`, `assemble`, `drive`, `code-remake`. The vision model and the stem/speech/speaker models are opt-ins that need the user's yes (cost or download), through `--vlm --allow-network` and `--stems --allow-network`.
6. **Sharing with Hermes Agent** (proposed in 0009, not installed): the lessons in `research/analyses/*.json` are in git. The `VIDEO.md` files stay in the git-ignored reference folders and would be shared through a read-only mount, never pushed to the public repo.

## Not verified

- VLM mode.
- Stems, speech and speaker separation (they need downloads).
- Accuracy on platform-recompressed downloads. The README reports lower offline accuracy there.
- The plugin's `rea-video:rea-video` skill text in practice. In this project the `reference-video-analyst` skill takes precedence.

## Alternatives

- The studio's own method (`references/breakdown-method.md`): frame grabs and viewing. Kept as the fallback and for checking rea-video.
- A paid vision model through rea-video's `--vlm`: more accurate on recompressed files, billed per call. Not enabled.
