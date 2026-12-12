# Technical Assessment

Inspected 2026-12-12 on the production machine. Re-run any time with `uv run scripts/pipeline/studio.py doctor` (read-only).

## 1. Hardware and OS

| Item | Finding | Implication |
|---|---|---|
| Machine | MacBook Pro, Apple M5, 10-core CPU (4P + 6E), 10-core GPU, Metal 4 | No CUDA. Every GPU path must be Metal (Cycles Metal, EEVEE) |
| Memory | 24 GB unified (CPU + GPU share it); ~60% free at idle | One heavy process at a time: render, or a local model, not both. Keep textures ≤ 4K. Render scene by scene |
| Disk | 249 GB free of 926 GB | Enough for frame sequences (≈4–9 GB per 60 s of 1080×1920 PNG). Doctor warns under 50 GB |
| OS | macOS 27.2.1 (arm64) | Native arm64 builds only. Avoid Rosetta-only tools |

## 2. Installed software

| Tool | Version / state | Verdict |
|---|---|---|
| Blender | 5.2.2 LTS, `/Applications/Blender.app`, bundled Python 3.13.13 (numpy and requests bundled, **no PyYAML**) | ✅ Core 3D engine. Headless (`--background --factory-startup`) works |
| Render engines | `BLENDER_EEVEE`, `CYCLES` (Metal GPU "Apple M5 (GPU - 10 cores)" detected), `BLENDER_WORKBENCH`. `BLENDER_EEVEE_NEXT` no longer exists | ✅ EEVEE is the default for stylised Shorts. Cycles Metal for hero shots |
| Blender importers | FBX, glTF enabled; Rigify available | ✅ Mixamo FBX import path exists |
| Blender MCP | Blender Lab "MCP" extension 1.0.3 installed. Claude Code also has `mcp__blender__*` and `mcp__blendrelay__*` tools | ✅ For interactive inspection and previews. Requires Blender running. Untested until Phase 5 |
| Blender 5.2 API changes found by testing | Animation curves are reached through channelbags (`Action.fcurves` removed). Sky types renamed (`SINGLE_SCATTERING`/`MULTIPLE_SCATTERING`). EEVEE bloom/AO/motion-blur settings removed (bloom is a compositor node now). Factory default fps is 24 | ⚠ Never reuse pre-4.4 snippets. Verify every identifier headless |
| FFmpeg / ffprobe | 9.1 (Homebrew): libx264, libx265, VideoToolbox (h264/hevc), libmp3lame, libopus, libvpx. Filters xfade, acrossfade, amix, loudnorm, sidechaincompress, blackdetect, freezedetect, silencedetect, ebur128 and overlay are all present | ✅ Assembly and QC engine |
| FFmpeg text rendering | **No libass, no libfreetype** → no `subtitles` or `drawtext` filters | ⚠ Captions are rendered as a transparent overlay (Blender) and composited with `overlay`, plus an SRT/soft track |
| yt-dlp | installed (`/opt/homebrew/bin/yt-dlp`) | ✅ Public metadata and auto-captions for the reference library. Respect platform terms; no re-uploading |
| Python | uv 0.12.5. Project venv on CPython 3.13.12 (matches Blender). Others: 3.12, 3.14, 3.15, system 3.9. No conda or pyenv | ✅ Single dependency so far: `jsonschema` |
| Claude Code | 2.1.176. Skills, subagents, hooks and MCP all available | ✅ |
| Node, jq, git | present | Utility only |
| DaVinci Resolve, HandBrake, OBS | present | Optional manual finishing; not part of the automated pipeline |

## 3. Not installed (and whether it matters)

| Tool | Needed? | Decision |
|---|---|---|
| ElevenLabs API key | Yes, for narration (Phase 6) | User adds `ELEVENLABS_API_KEY` (env or git-ignored `.env`). The doctor checks presence only |
| MPFB (MakeHuman for Blender) | Useful for realistic humans (Phase 5) | Blender extension, CC0 output (verify). Install with approval. Procedural/stylised characters work without it |
| Mixamo | Optional rigs/clips | Web service (free Adobe account), manual download. No automation possible (no public API) |
| Whisper / whisper.cpp | Not needed | ElevenLabs returns character timestamps for our own narration. Reference-video transcripts come from public captions via yt-dlp |
| Ollama / local LLMs | Not needed | Claude does the language work. A local LLM would compete with Blender for 24 GB |
| ComfyUI / local image generation | Optional, not core | Evaluated in [decisions/0006-local-image-generation.md](../decisions/0006-local-image-generation.md). The core pipeline works without it |
| Kdenlive, Audacity | Optional | Manual touch-ups only. FFmpeg covers the automated path |
| sox, ImageMagick | Not needed | FFmpeg does audio processing and contact sheets (`tile` filter) |

## 4. Costs that cannot be avoided

| Item | Cost driver | Control |
|---|---|---|
| ElevenLabs narration | Characters sent (≈ words × 6). A 45 s Short ≈ 700 characters per full take | Estimate before every generation. Regenerate single scenes only. Cache by script hash. Commercial use depends on the plan |
| Everything else | Free/open (Blender GPL, FFmpeg LGPL/GPL, yt-dlp Unlicense, Python libs MIT/BSD) | Third-party assets are registered with licences in `assets/registry.json` |
| Optional connected services (vidIQ MCP etc.) | May consume paid credits | Never used without explicit approval |

## 5. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Memory pressure during renders (24 GB shared) | Per-scene renders, EEVEE default, texture cap, volumetrics only where needed, `use_persistent_data` |
| Crash mid-render leaves zero-byte placeholder frames that resume would skip | Frame checker deletes zero-byte or invalid frames before every resume |
| Blender API drift between versions | Identifiers verified on 5.2.2 headless. Version recorded in every build report |
| TTS timing drift vs animation | Narration first, measured durations → `plans/timeline.json` timing lock, alignment-driven beat timing |
| Weak scripts reaching expensive stages | Script QC + first-listen review + human script approval before any asset work |
| Licence contamination (music, SFX, fonts, models) | Registry-before-use rule, CREDITS generation, monetized projects blocked on `unknown` licences |
| Hallucinated facts | Claim ledger with sources and an independent fact-check subagent before the script gate |
