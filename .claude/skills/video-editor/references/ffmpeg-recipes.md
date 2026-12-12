# FFmpeg Recipes

Every recipe marked **[tested]** was run on 2026-12-12 against synthetic media (`testsrc2`, `sine`, `anoisesrc`, `color`) with the local **ffmpeg 9.1** (Homebrew, Apple M5), and its output was verified with ffprobe: dimensions, frame counts, durations, and pixel or loudness values where relevant. Recipes marked **[untested]** are reasoned but not yet run. Test them before relying on them.

Build facts (checked): encoders `libx264`, `h264_videotoolbox`, `hevc_videotoolbox`, `prores_ks`, `prores_videotoolbox`, `qtrle`, `png`, `aac`, `aac_at`, `libmp3lame`, `mov_text`. Filters present: `xfade`, `acrossfade`, `adelay`, `amix`, `apad`, `atrim`, `afade`, `alimiter`, `sidechaincompress`, `loudnorm`, `ebur128`, `overlay`, `drawbox`, `tpad`, `scale`, `pad`, `crop`, `gblur`, `setparams`, `blackdetect`, `freezedetect`, `silencedetect`, `tile`, `showwavespic`. **Absent: `subtitles`, `drawtext`** (no libass/libfreetype).

Shell notes: the studio shell is **zsh**. Write variables inside filter strings as `${VAR}`. `$OFF:linear` is parsed as zsh's `:l` (lowercase) modifier and silently corrupts the filter (seen during testing). Use absolute paths in concat lists.

## R1: Frame sequence → per-scene clip [tested]

Blender writes `render/frames/sNN/0001.png …` (or numbered from the scene's global `frame_start`). Always pass `-start_number` and `-framerate`.

```bash
# R1a ProRes 422 HQ intermediate (edit-friendly, 10-bit) [tested: 90 frames in → 90 frames out, 1080x1920, yuv422p10le]
ffmpeg -y -framerate 30 -start_number 1 -i render/frames/s01/%04d.png \
  -c:v prores_ks -profile:v 3 -pix_fmt yuv422p10le -vendor apl0 render/clips/s01.mov

# R1b H.264 intermediate (smaller; fine when the edit is cuts only) [tested: start_number 169]
ffmpeg -y -framerate 30 -start_number 169 -i render/frames/s02/%04d.png \
  -c:v libx264 -preset medium -crf 16 -pix_fmt yuv420p -r 30 render/clips/s02.mp4
```

Verify every clip: `ffprobe -v error -select_streams v:0 -count_frames -show_entries stream=nb_read_frames -of csv=p=0 <clip>` must equal the timeline frame count for that scene.

## R2: Hard cuts with the concat demuxer (no re-encode) [tested]

All clips must share codec, resolution, pixel format, fps and timebase (true for R1 output from one preset).

```bash
printf "file '%s'\n" "$PWD"/render/clips/s0{1,2,3,4}.mov > edit/concat.txt
ffmpeg -y -f concat -safe 0 -i edit/concat.txt -c copy edit/picture_cuts.mov
```

Tested: 3.0 s + 3.0 s → 6.000000 s.

## R3: Transitions that keep the timeline intact

**House rule:** the edit must never change the programme length or move narration. `plans/timeline.json` is the contract. Plain `xfade` **shortens the programme by the overlap** (tested: 3 s + 3 s with a 0.5 s xfade = 5.5 s). So:

| Storyboard `transition_out` | Edit treatment | Recipe |
|---|---|---|
| `cut`, `match_cut`, `smash_cut` | hard cut | R2 |
| `whip_pan`, `zoom_through`, `morph` | **in-camera** (animated by cinematography-director/animation), so the edit hard-cuts | R2 |
| `dissolve` | length-preserving dissolve centred on the cut | R3d |
| `dip_to_black` | fade out + fade in, no overlap | R3c |
| `none` | hard cut (continuous action) | R2 |

Keep the transition duration ≤ `post_roll_s(out) + pre_roll_s(in)` (0.6 s with defaults) so no narration sits under a blend.

```bash
# R3a plain xfade (SHORTENS the programme; for standalone use only) [tested: 5.5 s]
ffmpeg -y -i a.mov -i b.mov -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=2.5,format=yuv420p[v]" -map "[v]" out.mp4

# R3b xfade + acrossfade with audio on both clips (standalone) [tested]
ffmpeg -y -i a.mov -i a.wav -i b.mov -i b.wav -filter_complex \
 "[0:v][2:v]xfade=transition=fade:duration=0.5:offset=2.5,format=yuv420p[v];[1:a][3:a]acrossfade=d=0.5:c1=tri:c2=tri[a]" \
 -map "[v]" -map "[a]" -c:v libx264 -crf 18 -c:a aac -b:a 192k out.mp4

# R3c dip to (Graphite) black, length unchanged [tested: 3 s + 3 s → 6.000 s]
ffmpeg -y -i a.mov -i b.mov -filter_complex \
 "[0:v]fade=t=out:st=2.75:d=0.25:color=0x1E2126[a];[1:v]fade=t=in:st=0:d=0.25:color=0x1E2126[b];[a][b]concat=n=2:v=1:a=0,format=yuv420p[v]" \
 -map "[v]" -c:v libx264 -crf 18 out.mp4
```

**R3d: Length-preserving dissolve [tested: 2 clips → 180/180 frames, 6.000 s; 3 clips → 270/270 frames, 9.000 s].**
Clone *k* handle frames on each side of the cut with `tpad`, then `xfade` with duration `2k/fps`, at offset `cut_time − k/fps`. Use frame counts (`start=`/`stop=`), not seconds: 0.25 s at 30 fps is 7.5 frames and produced one extra frame. Give each clip **one** `tpad` with both `start` and `stop`: chaining two `tpad` filters on one clip lost 5 frames in testing.

```bash
# k = 6 frames at 30 fps → d = 0.4 s. A ends at 3.0 s, B ends at 6.0 s (original cut points).
ffmpeg -y -i s01.mov -i s02.mov -i s03.mov -filter_complex \
 "[0:v]tpad=stop_mode=clone:stop=6[a];\
  [1:v]tpad=start_mode=clone:start=6:stop_mode=clone:stop=6[b];\
  [2:v]tpad=start_mode=clone:start=6[c];\
  [a][b]xfade=transition=dissolve:duration=0.4:offset=2.8[ab];\
  [ab][c]xfade=transition=dissolve:duration=0.4:offset=5.8,format=yuv420p[v]" \
 -map "[v]" -c:v libx264 -crf 18 picture.mp4
```

Offsets are always computed from the **original** cumulative cut times (timeline), minus k/fps. The cloned frames freeze for k frames inside the blend, which is invisible at 0.2 s. Rendering real handle frames is a possible Phase 7 upgrade.

## R4: Narration and SFX placement with adelay + amix [tested]

Global time of a scene-local event = `(frame_start − 1) / fps + local_s`. Narration starts at `local_s = audio.offset_s` (= pre-roll).

```bash
# s01 starts 0.00 s (+0.25 pre-roll) → 250 ms; s02 starts 4.60 s (+0.25) → 4850 ms; sfx at 6.00 s, −6 dB
ffmpeg -y -i vo_s01.wav -i vo_s02.wav -i sfx_thud.wav -filter_complex \
 "[0:a]adelay=250:all=1[v1];[1:a]adelay=4850:all=1[v2];\
  [v1][v2]amix=inputs=2:normalize=0:dropout_transition=0,aformat=channel_layouts=stereo[vo];\
  [2:a]adelay=6000:all=1,volume=-6dB[fx];\
  [vo][fx]amix=inputs=2:normalize=0:duration=longest[mix]" \
 -map "[mix]" -ar 48000 -c:a pcm_s16le mix.wav
```

- `normalize=0` is essential: the default normalisation lowers every input by the input count.
- `adelay=<ms>:all=1` delays every channel.
- Pad to the exact programme length so every stem matches the picture: `apad=whole_dur=28.8` [tested → 10.000000 s for `whole_dur=10`].
- Trim and fade a cue: `atrim=start=<trim_in_s>:duration=<d>,asetpts=PTS-STARTPTS,afade=t=in:d=<fi>,afade=t=out:st=<d-fo>:d=<fo>`.
- Loop an ambience bed: `-stream_loop -1 -i bed.wav` with `atrim=duration=<span>` [untested in this combination].
- Narration MP3 → mix: ffmpeg decodes MP3 directly. The decoded duration equals the ffprobe container duration on LAME files [tested: 4.000 s both].

## R5: Duck music under narration (sidechaincompress) [tested]

```bash
ffmpeg -y -i narration_and_sfx.wav -i music.wav -filter_complex \
 "[0:a]asplit=2[vo][key];[1:a]volume=-20dB[bed];\
  [bed][key]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=350[ducked];\
  [vo][ducked]amix=inputs=2:normalize=0:duration=first[out]" \
 -map "[out]" -ar 48000 -c:a pcm_s16le mixed.wav
```

The parameters come from `config/audio.json → ducking`, and the bed level from `music.bed_db_under_narration`. Better practice is to key the ducker with **narration only** (not narration + SFX), so hits don't duck the music.

## R6: Two-pass loudnorm to −14 LUFS / −1 dBTP [tested]

loudnorm prints its JSON at **info** log level: do not add `-v error` to the pass that should print it.

```bash
# Pass 1: measure
ffmpeg -hide_banner -nostats -i mixed.wav -af loudnorm=I=-14:TP=-1:LRA=11:print_format=json -f null - 2> ln1.txt
python3 -c "import json;t=open('ln1.txt').read();j=json.loads(t[t.rindex('{'):t.rindex('}')+1]);print(j['input_i'],j['input_tp'],j['input_lra'],j['input_thresh'],j['target_offset'])"
# → e.g. -22.40 -12.64 2.50 -32.61 -0.65
I=-22.40; TP=-12.64; LRA=2.50; TH=-32.61; OFF=-0.65
# Pass 2: apply (linear mode), resample back to 48 kHz (loudnorm works at 192 kHz internally)
ffmpeg -y -i mixed.wav -af "loudnorm=I=-14:TP=-1:LRA=11:measured_I=${I}:measured_TP=${TP}:measured_LRA=${LRA}:measured_thresh=${TH}:offset=${OFF}:linear=true:print_format=summary" \
  -ar 48000 -c:a pcm_s16le master.wav
# Verify
ffmpeg -hide_banner -nostats -i master.wav -af ebur128=peak=true -f null - 2>&1 | sed -n '/Summary:/,$p'
```

Tested result: input −22.4 LUFS → output **−14.3 LUFS** (ebur128). Linear mode holds within ±0.5 LU. If the pass-2 JSON reports `normalization_type: dynamic`, the target was unreachable linearly (peaks too hot): lower the SFX hits or add `alimiter=limit=0.89` before pass 1. In the Python assembler, parse pass 1 with `json.loads` exactly as above: never scrape with regex.

## R7: Reframing between 9:16 and 16:9 [tested]

The preferred route is a **separate camera render** for the second aspect (cinematography-director reframes in Blender). These are fallbacks:

```bash
# R7a 16:9 → 9:16 centre crop (loses the sides) [tested → 1080x1920, SAR 1:1]
ffmpeg -y -i in_16x9.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos,setsar=1" -c:v libx264 -crf 18 -pix_fmt yuv420p out_9x16.mp4
# R7b 16:9 → 9:16 fit with blurred fill [tested]
ffmpeg -y -i in_16x9.mp4 -filter_complex \
 "[0:v]split=2[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=30[bgb];\
  [fg]scale=1080:-2[fgs];[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[v]" -map "[v]" -c:v libx264 -crf 18 -pix_fmt yuv420p out_9x16.mp4
# R7c 9:16 → 16:9 pillarbox on house Graphite [tested → 1920x1080]
ffmpeg -y -i in_9x16.mp4 -vf "scale=-2:1080,pad=1920:1080:(ow-iw)/2:0:color=0x1E2126,setsar=1" -c:v libx264 -crf 18 -pix_fmt yuv420p out_16x9.mp4
```

## R8: Encoders [tested]

```bash
# R8a Delivery master: libx264 (best quality per bit; slower) [tested]
-c:v libx264 -preset slow -crf 18 -profile:v high -level:v 4.2 -pix_fmt yuv420p -g 60 -bf 2 -movflags +faststart
# R8b Fast previews: VideoToolbox constant quality [tested; -q:v 1–100, higher = better]
-c:v h264_videotoolbox -q:v 65 -pix_fmt yuv420p -movflags +faststart
# R8c VideoToolbox bitrate mode [tested]
-c:v h264_videotoolbox -b:v 16M -maxrate 20M -bufsize 32M -profile:v high -pix_fmt yuv420p -movflags +faststart
# R8d HEVC (4K archive/upload where accepted) [tested]; hvc1 tag for Apple players
-c:v hevc_videotoolbox -q:v 65 -tag:v hvc1 -pix_fmt yuv420p -movflags +faststart
```

On a 3 s 1080x1920 test pattern: libx264 CRF 18 slow 3.8 MB, VT q65 3.1 MB, VT 16M 5.2 MB, HEVC q65 3.1 MB. Use **libx264 for deliveries** (predictable quality, universal decode) and VideoToolbox for previews and iteration.

**Faststart** [tested]: `-movflags +faststart` puts `moov` before `mdat` (verified by parsing atom order: `ftyp, moov, free, mdat`). Always use it on deliveries.

## R9: Overlay a transparent caption layer [tested]

Captions are rendered separately with alpha by the caption-designer (Blender, see `captions.md`) and composited:

```bash
# R9a RGBA PNG sequence over the programme [tested: luma 224.7 → 90.0 inside a 70% Graphite box, unchanged outside]
ffmpeg -y -i picture.mov -framerate 30 -start_number 1 -i edit/captions/overlay/%04d.png \
  -filter_complex "[0:v][1:v]overlay=0:0:format=auto:eof_action=pass,format=yuv420p[v]" -map "[v]" ...
# R9b ProRes 4444 with alpha as the caption intermediate [tested: prores yuva444p12le; same composite result]
ffmpeg -y -framerate 30 -i edit/captions/overlay/%04d.png -c:v prores_ks -profile:v 4 -pix_fmt yuva444p10le edit/captions/captions_4444.mov
ffmpeg -y -i picture.mov -i edit/captions/captions_4444.mov -filter_complex "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]" -map "[v]" ...
```

Gotcha (test frames only): `drawbox` on a transparent RGBA canvas leaves alpha at 0 unless you add `:replace=1`. Blender's RGBA output carries correct alpha.

## R10: Soft subtitle track + sidecar [tested]

```bash
ffmpeg -y -i final.mp4 -i edit/captions/captions.srt -map 0 -map 1 -c copy -c:s mov_text -metadata:s:s:0 language=eng -movflags +faststart final_softsubs.mp4
```

Tested: streams `0 h264 video`, `1 mov_text subtitle eng`. Platforms mostly ignore embedded tracks: upload the `.srt` separately as well.

## R11: Final mux [tested]

```bash
ffmpeg -y -i picture_with_captions.mp4 -i master.wav -map 0:v:0 -map 1:a:0 \
  -c:v copy -c:a aac -b:a 192k -ar 48000 -shortest -movflags +faststart edit/<slug>_vertical_1080.mp4
```

Tested: video 3.000 s, audio 2.987 s (AAC frame granularity). QC tolerates ≤ 1 frame of A/V length difference.

## R12: Colour tagging (sRGB renders → BT.709 delivery) [tested]

Blender PNGs are sRGB, full range. Convert to BT.709 limited range and **tag the frames with `setparams`**. Encoder flags alone (`-color_primaries bt709 …`) left primaries/transfer `unknown` in testing.

```bash
-vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
```

Tested with libx264 and h264_videotoolbox: `color_range=tv color_space=bt709 color_transfer=bt709 color_primaries=bt709`.

## Assembly order (what `scripts/editing/assemble.py` will do, Phase 7)

1. R1 per-scene clips (or reuse `render/clips/` from the render runner) → verify frame counts against the timeline
2. Picture: R2 cuts, or R3c/R3d where the storyboard asks → R12 colour → R9 caption overlay
3. Audio: R4 narration + SFX + ambience stems (`sound.json`) and the music stem (`music.json` tracks, with `silences[]` as volume automation) → R5 duck music → `apad=whole_dur` → R6 loudnorm
4. R11 mux with R8a → R10 soft subs → verify (quality-control-director `automated-checks.md`)
5. Record every command in `edit.json → ffmpeg_commands`
