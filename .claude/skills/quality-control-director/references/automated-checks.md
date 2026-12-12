# Automated Checks

Exact commands for the automated part of QC, how to parse their output, and what counts as a pass. Every command marked **[tested]** was run on 2026-12-12 against synthetic media with **known planted defects** on the local **ffmpeg 9.1**, and found exactly those defects. All filters used are present in this build: `blackdetect`, `freezedetect`, `silencedetect`, `ebur128`, `loudnorm`, `volumedetect`, `tile`, `showwavespic`, `astats`. They are automated by `uv run scripts/pipeline/studio.py qc <slug>` (= `scripts/qc/check_video.py`), which runs A1–A8 in one video and one audio decode, A9–A10 as evidence, A11–A12 over the project, and writes `qc/qc_report.json` + `.md`. The commands below remain the specification and the manual fallback.

Conventions: `$V` = the deliverable (`edit/<slug>_<delivery>.mp4`), `$TL` = `plans/timeline.json`, fps = timeline fps. Evidence files go to `qc/evidence/`. zsh: write variables as `${V}` inside filter strings.

Parsing rule: use `-of json` wherever ffprobe offers it and parse with `json.loads`. For filters that only log to stderr (detectors), match the exact key patterns shown below. Never eyeball numbers.

## A1: Stream properties → `aspect_resolution`, `delivery_fps`, `delivery_codec` [tested]

```bash
ffprobe -v error -show_entries \
 stream=index,codec_type,codec_name,profile,width,height,sample_aspect_ratio,pix_fmt,r_frame_rate,avg_frame_rate,color_range,color_space,color_transfer,color_primaries,sample_rate,channels,duration,nb_frames:format=duration,size,bit_rate \
 -of json "$V"
```

Parse `streams[]` by `codec_type`. Pass criteria:

| Field | Expected | Check id | Severity |
|---|---|---|---|
| video `width`×`height` | delivery resolution (`edit.json → outputs[].resolution`) | `aspect_resolution` | blocker |
| `sample_aspect_ratio` | `1:1` (or absent) | `aspect_resolution` | blocker |
| `r_frame_rate`, `avg_frame_rate` | `30/1` (timeline fps) | `delivery_fps` | blocker |
| `codec_name` / `pix_fmt` | `h264` (or `hevc` for 4K) / `yuv420p` | `delivery_codec` | major |
| colour tags | `bt709` ×3, range `tv` | `delivery_color_tags` | minor |
| audio `codec_name`, `sample_rate`, `channels` | `aac`, `48000`, `2` | `delivery_codec` | major |
| audio stream exists | yes | `audio_present` | blocker |

Tested output (synthetic): `h264 1080x1920 yuv420p 30/1 duration 9.000000 nb_frames 270`, `aac 48000 2ch`.

## A2: Decoded frame count and duration → `delivery_frame_count`, `delivery_duration` [tested]

```bash
ffprobe -v error -select_streams v:0 -count_frames -show_entries stream=nb_read_frames -of csv=p=0 "$V"
```

Pass: `nb_read_frames == timeline.total_frames` exactly (blocker). Container `format.duration` within ±1/fps of `total_frames / fps` (major). Tested: 270 decoded = 270 expected.

## A3: Black segments and flash frames → `render_black_frames`, `transitions_flash_frames` [tested]

```bash
# Black segments ≥ 0.1 s
ffmpeg -hide_banner -nostats -i "$V" -vf "blackdetect=d=0.1:pic_th=0.98:pix_th=0.10" -an -f null - 2>&1 \
  | grep -o "black_start:[^ ]* black_end:[^ ]* black_duration:[^ ]*"
# Single-frame flashes (d=0 catches even 1 frame)
ffmpeg -hide_banner -nostats -i "$V" -vf "blackdetect=d=0:pic_th=0.98:pix_th=0.10" -an -f null - 2>&1 | grep -o "black_start:[^ ]*.*"
```

Tested: planted black 3.0–4.5 s → `black_start:3 black_end:4.5 black_duration:1.5`. A planted single black frame at a cut → `black_start:2 black_end:2.033333 black_duration:0.0333333`.

Interpretation: build the list of **planned** dark moments from the storyboard (`transition_out.type == dip_to_black` ± its duration around the cut; scenes whose lighting mood is explicitly darkness) and the edit's R3c fades. Any black interval not covered by a planned one is a **fail**, reported with the scene id (map time → scene with `$TL`). The house dips use Graphite `#1E2126` (luma ≈ 0.13), which `pix_th=0.10` does not count as black. That is intended. Raise `pix_th` to 0.15 to audit dips themselves.

## A4: Frozen picture → `render_frozen`, `animation_static_scene` [tested]

```bash
ffmpeg -hide_banner -nostats -i "$V" -vf "freezedetect=n=-60dB:d=1" -map 0:v -f null - 2>&1 \
  | grep -o "lavfi.freezedetect.freeze_[a-z]*: [0-9.]*"
```

Tested: planted still 4.5–7.0 s → `freeze_start: 4.5 … freeze_duration: 2.5 … freeze_end: 7`. Note that it **also** reported the black segment 3.0–4.5 s: black is frozen too, so de-duplicate against A3.

Interpretation: a freeze ≥ 1.0 s is a **fail** unless it lies inside a planned hold (a scene's `post_roll_s` window, or a storyboard beat explicitly describing a hold). The house rule is that every beat moves something (CLAUDE.md rule 6), so a frozen frame inside a narration window is always a fail. Freezes ≥ 0.5 s inside narration windows are a **warn** (check that something subtle is moving).

## A5: Unexpected silence and narration onsets → `audio_unexpected_silence`, `sync_narration_onset`, `narration_complete` [tested]

```bash
# Programme silence ≥ 1.0 s (music and ambience normally fill gaps)
ffmpeg -hide_banner -nostats -i "$V" -af "silencedetect=noise=-50dB:d=1.0" -vn -f null - 2>&1 | grep -o "silence_[a-z]*: [0-9.]*"
# Narration onsets from the narration stem (not the full mix)
ffmpeg -hide_banner -nostats -i sound/stems/narration.wav -af "silencedetect=noise=-45dB:d=0.2" -f null - 2>&1 | grep -o "silence_end: [0-9.]*"
```

Tested: planted silence 5–7 s → `silence_start: 5.0155 silence_end: 7.0124 silence_duration: 1.9969`. Narration placed at 0.250 s and 4.850 s → `silence_end` values included `0.250062` and `4.850042` (plus in-sentence pauses).

Onset rule: for each scene, expected onset = `(frame_start − 1)/fps + audio.offset_s`. Take the nearest `silence_end` ≥ expected − 0.1 s. |Δ| ≤ 1 frame → pass; ≤ 0.2 s → warn (major); > 0.2 s or none found → **fail** (blocker: narration missing or misplaced). Planned silences (vacuum beats, the pre-reveal drop) come from `sound.json` notes and the storyboard. Mark those as expected.

## A6: Loudness → `audio_loudness` [tested]

```bash
# EBU R128 summary (human-readable)
ffmpeg -hide_banner -nostats -i "$V" -map 0:a -af ebur128=peak=true -f null - 2>&1 | sed -n '/Summary:/,$p'
# Machine-readable: loudnorm in measure-only mode (JSON at info log level: no -v error)
ffmpeg -hide_banner -nostats -i "$V" -map 0:a -af loudnorm=I=-14:TP=-1:LRA=11:print_format=json -f null - 2>&1 \
 | python3 -c "import sys,json;t=sys.stdin.read();j=json.loads(t[t.rindex('{'):t.rindex('}')+1]);print(j['input_i'],j['input_tp'],j['input_lra'])"
```

Tested: ebur128 `I: -32.5 LUFS, LRA 4.8 LU, Peak -30.5 dBFS`. loudnorm JSON `input_i -32.64, input_tp -30.49, input_lra 4.70` (the two meters agree within 0.2 LU).

Pass: integrated −14 ± 1.0 LUFS (major), true peak ≤ −1.0 dBTP (major; > 0 dBTP is a blocker because it clips on decode), LRA ≤ 11 (minor).

## A7: Clipping and level sanity → `audio_clipping` [tested]

```bash
ffmpeg -hide_banner -nostats -i "$V" -map 0:a -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume"
```

Tested: `mean_volume: -35.6 dB`, `max_volume: -30.5 dB`. Pass: `max_volume ≤ −1.0 dB`. A `mean_volume` below −35 dB on a finished mix means the mix is missing or far too quiet (warn).

## A8: A/V length → `sync_av_length` [tested]

```bash
ffprobe -v error -show_entries stream=codec_type,start_time,duration -of json "$V"
```

Pass: both `start_time` = 0, and |video.duration − audio.duration| ≤ 1/fps (tested: 3.000 vs 2.987 after `-shortest`, inside tolerance).

## A9: Contact sheet and scene grabs → evidence for the manual checks (final and preview) [tested]

```bash
# One frame per second, 9 across (vertical); add rows with tile=9xN for longer films
ffmpeg -v error -y -i "$V" -vf "fps=1,scale=216:-2,tile=9x4:padding=4:color=0x1E2126" -frames:v 1 -update 1 qc/evidence/contact_sheet.png
# Midpoint grab of every scene (time = ((frame_start + frame_end)/2 − 1)/fps)
ffmpeg -v error -y -ss 2.80 -i "$V" -frames:v 1 -update 1 qc/evidence/s01_mid.png
# First and last frame of each scene (continuity across cuts)
ffmpeg -v error -y -ss <scene_start_s> -i "$V" -frames:v 1 -update 1 qc/evidence/s02_first.png
```

Tested: 9-tile sheet → 1976×384 PNG; per-timestamp grabs written. Use `-update 1` for single-image output. Grabs at scene boundaries feed `continuity_props`, `character_consistency` and `transitions_match`.

## A10: Waveform image → evidence for `audio_*` and `narration_clarity` [tested]

```bash
ffmpeg -v error -y -i "$V" -filter_complex "[0:a]aformat=channel_layouts=mono,showwavespic=s=1600x240:colors=0xFF6A2B" -frames:v 1 -update 1 qc/evidence/waveform.png
```

## A11: Frame-sequence integrity (before assembly) → `render_complete`, `render_frames_valid` [tested]

```bash
python3 - <<'EOF'
import json, pathlib
tl = json.load(open("plans/timeline.json")); rd = json.load(open("render/render.json"))
for sc, r in zip(tl["scenes"], rd["scenes"]):
    d = pathlib.Path(r["frames_dir"]); want = sc["frame_end"] - sc["frame_start"] + 1
    files = {int(p.stem): p for p in d.glob("*.png") if p.stem.isdigit()}
    first = min(files) if files else sc["frame_start"]
    missing = sorted(set(range(first, first + want)) - set(files))
    zero = sorted(n for n, p in files.items() if p.stat().st_size == 0)
    print(sc["id"], "frames", len(files), "/", want, "missing", missing[:20], "zero_byte", zero[:20])
EOF
# Undecodable frames (truncated PNG writes after a crash)
for f in render/frames/s01/*.png; do [ -s "$f" ] && { ffmpeg -v error -i "$f" -f null - >/dev/null 2>&1 || echo "undecodable: $f"; }; done
```

Tested with a planted gap, an empty file and a truncated file: `missing: [7]`, `zero_byte: [12]`, `undecodable: fs/0015.png`. Blender with `use_placeholder` leaves zero-byte placeholders when a render dies mid-frame, so a zero-byte frame means an incomplete render: **blocker**. Phase 5's `scripts/rendering/check_frames.py` will do this and also flag fully black or uniformly magenta (missing texture) frames.

## A12: Data and licensing (no media needed) → `data_valid`, `data_fresh`, `licensing_*`, `facts_sourced`, `script_qc_passed`, `preview_review_passed`

```bash
uv run scripts/pipeline/studio.py validate <slug>     # errors → data_valid fail (blocker)
uv run scripts/pipeline/studio.py status <slug>       # stale stages / void approvals → data_fresh, approvals_valid
```

Then, in Python over the JSON:

- `licensing_assets`: every `sound.json → cues[].asset_id`, every `music.json → tracks[].asset_id`, the caption font, every library character/environment/animation/font used, and the voice must be in `assets/registry.json`. If `project.json → brief.monetized` is true, all of them need `license.commercial_use == "allowed"`. Any miss is a **blocker** for monetized work, **major** otherwise.
- `licensing_voice`: `narration.json → license_check.commercial_use == "allowed"` when monetized (blocker).
- `licensing_attribution`: every `attribution_required` asset has `attribution_text` (major).
- `facts_sourced`: every `script.json → claims[]` links to a `research/claims.json` entry; `studio.py validate` reports no `script_claim_*` errors (major).
- `script_qc_passed`: `script/quality_report.json` and `script/first_listen.json` verdicts are `pass` or `pass_with_warnings` (major).
- `preview_review_passed`: `qc/preview_review.json` exists with a passing verdict (major).

## Mapping results into `qc_report.json`

Each check becomes one `checks[]` item: `id`, `category`, `severity`, `status` (`pass` / `fail` / `warn` / `skipped`), `automated: true`, `detail` (one sentence with the numbers), `measured` (raw values), `evidence` (relative paths), `scene_id` when localised, and `fix` (what to do, owning skill). A blocker may never be `skipped` in a passing report (the schema enforces it). If a check cannot run, it is `fail` with the reason.
