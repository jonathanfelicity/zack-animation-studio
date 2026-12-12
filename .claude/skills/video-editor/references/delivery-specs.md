# Delivery Specs

> Platform limits and recommendations change often. Numbers marked *(platform)* are general guidance at the time of writing: **verify current specs** on the platform's help pages before a release. The studio's own specs (marked *(studio)*) are fixed by `config/render_presets.json → deliveries` and `config/audio.json`.

## 1. Studio delivery presets *(studio)*

| Delivery name | Aspect | Resolution | FPS | Video | Audio | Container |
|---|---|---|---|---|---|---|
| `vertical_1080` (**default**) | 9:16 | 1080×1920 | 30 | H.264 High, yuv420p, BT.709 tagged, libx264 `-preset slow -crf 18`, GOP 60 | AAC-LC 48 kHz stereo 192 kb/s | MP4, `+faststart` |
| `horizontal_1080` | 16:9 | 1920×1080 | 30 | same | same | MP4, `+faststart` |
| `vertical_4k` | 9:16 | 2160×3840 | 30 | H.264 High level 5.1 CRF 18, or HEVC (`hevc_videotoolbox -q:v 65 -tag:v hvc1`) | same | MP4, `+faststart` |
| `horizontal_4k` | 16:9 | 3840×2160 | 30 | same | same | MP4, `+faststart` |
| `review_preview` | project aspect | 50 % of the delivery | 30 | `h264_videotoolbox -q:v 60` | AAC 128 kb/s | MP4 |

Encoder flags are in `ffmpeg-recipes.md` R8, colour tagging in R12, faststart in R8 (all tested).

Loudness on every delivery *(studio)*: **−14 LUFS integrated, ≤ −1.0 dBTP**, LRA ≤ 11 (R6). Measured values go in `edit.json → outputs[].measured`.

Expected size at CRF 18 for stylised 3D animation: roughly 6–15 Mb/s at 1080p30, so a 60 s short is ≈ 45–110 MB. Clean gradients and fast motion sit at the high end.

## 2. 4K policy *(studio)*

- 4K is **rendered at 4K** (render preset with delivery `vertical_4k`/`horizontal_4k`, normally `eevee_final`). Never upscale a 1080 render and label it 4K.
- Only after a timing test: render 10 representative frames at 4K and multiply. Expect ≈ 4× the 1080 frame time, plus extra memory. On 24 GB unified memory, keep textures ≤ 4K and avoid volumetrics in 4K scenes.
- If a 4K render would exceed the production's time budget, deliver 1080 and say so. The platforms re-encode anyway.
- 4K encode: libx264 CRF 18 (≈ 35–60 Mb/s for this content) or `hevc_videotoolbox` for a faster, smaller file where HEVC is accepted.

## 3. Platform notes *(platform: verify current specs)*

| Platform | Aspect | Notes to verify before upload |
|---|---|---|
| YouTube Shorts | 9:16 (square also accepted) | Maximum Shorts length has changed over time (it was raised from 60 s). Upload the SRT as captions. Music claims can come from Content ID |
| YouTube (long-form) | 16:9 | Accepts high-bitrate H.264/HEVC, recommends faststart MP4. Chapters come from the description. Upload the SRT |
| TikTok | 9:16 | Maximum length and upload size vary by account and app version. On-screen captions recommended, since sound is often off |
| Instagram Reels | 9:16 | Length limits have changed repeatedly. The cover frame is picked in-app: make sure a strong frame exists (QC contact sheet) |

All vertical platforms overlay UI on the bottom ~20 % and right edge: framing rules are in cinematography-director `references/vertical-composition.md`, caption band in caption-designer `references/caption-rules.md` §4.

## 4. Pre-flight checks on every output file

Run the automated checks in quality-control-director `references/automated-checks.md`. Minimum before handing to QC:

| Check | Expected |
|---|---|
| `width × height` | Exactly the delivery resolution |
| `sample_aspect_ratio` | `1:1` |
| `r_frame_rate` / `avg_frame_rate` | `30/1` / `30/1` |
| `pix_fmt` | `yuv420p` |
| colour tags | `bt709` / `bt709` / `bt709`, range `tv` |
| Decoded frame count | = `plans/timeline.json → total_frames` (±0) |
| Container duration | = total_frames / fps (±1 frame) |
| Audio | AAC, 48 kHz, 2 ch, A/V length difference ≤ 1 frame |
| Loudness | −14 ± 1 LUFS integrated, true peak ≤ −1.0 dBTP |
| `moov` before `mdat` | yes (faststart) |

## 5. Output folders

**Previews** (any time, for the user and QC): `output/previews/<slug>/<slug>_<delivery>_preview.mp4`, VideoToolbox (§6 review_preview). A preview is never a deliverable.

**Final delivery** goes to `output/final/<slug>/`, copied by the production manager **only after the user's final approval**:

```
<slug>_vertical_1080.mp4     (+ any other delivery names in edit.json → outputs)
<slug>.srt                   (from edit/captions/captions.srt)
qc_report.md
CREDITS.md                   (registry assets used, including music, + attribution texts + voice licence line)
production_data/             (JSON plans for reproducibility)
```

The video-editor writes deliverables to `edit/` and previews to `output/previews/`; it never writes to `output/final/`. Nothing is uploaded or published by the studio.

## 6. Ready-to-run export commands (assembled from tested recipes R8, R11, R12)

Inputs: `picture.mov` (programme picture with captions composited, ProRes) and `sound/stems/master.wav` (loudness-normalised). Run from the project folder.

```bash
# vertical_1080 / horizontal_1080 delivery master (libx264, R8a + R12 + R11)
ffmpeg -y -i picture.mov -i sound/stems/master.wav -map 0:v:0 -map 1:a:0 \
  -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709" \
  -c:v libx264 -preset slow -crf 18 -profile:v high -level:v 4.2 -g 60 -bf 2 \
  -c:a aac -b:a 192k -ar 48000 -shortest -movflags +faststart edit/<slug>_vertical_1080.mp4

# review_preview (VideoToolbox, half resolution, fast)
ffmpeg -y -i picture.mov -i sound/stems/master.wav -map 0:v:0 -map 1:a:0 \
  -vf "scale=iw/2:ih/2:flags=bicubic,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709" \
  -c:v h264_videotoolbox -q:v 60 -c:a aac -b:a 128k -shortest -movflags +faststart ../../output/previews/<slug>/<slug>_vertical_1080_preview.mp4

# vertical_4k / horizontal_4k (picture.mov must already be 4K: never upscale)
ffmpeg -y -i picture_4k.mov -i sound/stems/master.wav -map 0:v:0 -map 1:a:0 \
  -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709" \
  -c:v hevc_videotoolbox -q:v 65 -tag:v hvc1 -c:a aac -b:a 192k -shortest -movflags +faststart edit/<slug>_vertical_4k.mp4
```

The 1080 delivery and preview commands were **[tested]** as single command lines on 2026-12-12 (outputs: `h264 1080x1920 yuv420p bt709 30/1` + `aac 48000 2ch`; preview `540x960`). The 4K line is **[untested]**: it needs a 4K picture. Run the §4 pre-flight on every result.
