# Mixing Levels

Defaults live in `config/audio.json`. This document explains them and adds per-category guidance. The video-editor renders the mix; the sound designer sets the levels in `sound/sound.json`.

## 1. Targets

| Measure | Target | Source |
|---|---|---|
| Programme integrated loudness | **−14 LUFS** | `config/audio.json → master.target_lufs` (common streaming reference; platforms change their normalisation, so treat as default) |
| True peak | **−1.0 dBTP** max | `master.true_peak_dbtp` |
| Loudness range (LRA) | ≤ 11 LU | `master.lra`. Short-form wants a dense, even mix |
| Narration alone | ≈ −16 LUFS before the master stage | `narration.target_lufs` |
| Music bed under narration | **−20 dB** relative to narration | `music.bed_db_under_narration` |
| Music solo (no narration) | −6 dB relative to the narration level | `music.solo_db` |
| Sample rate / channels | 48 kHz, stereo | `sample_rate`, `channels` |
| Delivery codec | AAC 192 kb/s | `codec` |

Final normalisation is the video-editor's two-pass `loudnorm` (ffmpeg-recipes R6). Do not normalise individual cues to −14.

## 2. Asset preparation (house library standard)

Normalise every library file the same way, so a cue's `gain_db` means the same thing for every file:

| Asset type | Normalise to | Why |
|---|---|---|
| SFX (impacts, foley, whooshes, UI) | **Peak −1 dBFS** | Short transients make integrated LUFS meaningless |
| Ambience beds | **−23 LUFS integrated** | Even beds; easy to sit under the voice |
| Music | **−23 LUFS integrated** | Same reference as ambience |

Peak-normalise (tested, ffmpeg 9.1; use `${VAR}` braces in zsh):

```bash
MAX=$(ffmpeg -hide_banner -nostats -i in.wav -af volumedetect -f null - 2>&1 | sed -n 's/.*max_volume: \([-0-9.]*\) dB/\1/p')
G=$(python3 -c "print(round(-1.0-(${MAX}),2))")
ffmpeg -y -i in.wav -af "volume=${G}dB" -ar 48000 out.wav
```

Loudness-normalise a bed or track to −23 LUFS: use the two-pass `loudnorm` recipe in `video-editor/references/ffmpeg-recipes.md` (R6) with `I=-23:TP=-2:LRA=15`.

Also: trim leading silence to the transient, add 5 ms fade-in/out guards (`afade=t=in:d=0.005,afade=t=out:st=<dur-0.005>:d=0.005`), and resample to 48 kHz.

## 3. Gain by category (`cues[].gain_db`, on prepared assets)

| Category | gain_db | Notes |
|---|---|---|
| Hero impact (payoff hit, landing) | −3 to −6 | Only in a gap between sentences |
| Secondary impact / thud | −6 to −10 | |
| Foley (handling, cloth, steps) | −12 to −18 | Should feel present, never noticed |
| Motion whoosh (object or camera) | −10 to −14 | |
| **House transition whoosh** | **−10** | `config/audio.json → sfx.transition_whoosh_db` |
| House tick / UI (Measure Line, Time Ticker) | −16 to −20 | Tonal: cuts through at low level |
| Sub swell (reveal) | −8 to −12 | Must include a 90–200 Hz layer for phones |
| Ambience bed | −6 to −12 (on a −23 LUFS bed) | Lands ≈ −30 LUFS, under the voice |
| Music bed (music-director tracks in `sound/music.json`) | `mix.music_bed_db` (−20) is applied by the mixer; track `gain_db` 0 unless the track is unusually hot | |
| Default SFX | −6 | `sfx.default_gain_db` |

When a cue lands **on** a spoken word, drop it a further 6 dB or move it into the next gap.

## 4. Ducking (music under narration)

The mixer uses ffmpeg `sidechaincompress` with the narration as the key (tested, ffmpeg-recipes R5):

| Parameter | Default | Effect |
|---|---|---|
| `threshold` | 0.05 (≈ −26 dBFS) | Narration level that triggers ducking |
| `ratio` | 8 | Strength; 4 is gentle, 8 is a clear duck |
| `attack` | 20 ms | How quickly music gets out of the way: lower clips consonant onsets less |
| `release` | 350 ms | How quickly it returns: below 250 ms "pumps" between words |

The bed is already −20 dB, so ducking adds about 3–6 dB more during speech. Payoff drop-outs are planned by the music-director (`sound/music.json → silences`, see music-director `references/scoring-to-picture.md` §3). These mix settings are the frame they work inside.

## 5. Fades

| Cue | Fade in | Fade out |
|---|---|---|
| Impact / transient | 0 (keep the attack) | ≥ 20 ms, or the natural tail |
| Foley | 5 ms | 20–50 ms |
| Whoosh | built into the sound | built in |
| Ambience bed | 0.5–1.5 s (0 at a hard smash cut) | 0.5–1.5 s |
| Music | 1–2 s, or on a downbeat | 2–3 s, or end on a hit |
| Any cue starting mid-waveform | 5 ms minimum to avoid clicks | 5 ms minimum |

## 6. Stereo field and mono compatibility

- Narration: dead centre, mono. Never widen or pan it.
- SFX: follow the picture loosely. A moving object can pan ±40 %; static hits stay near centre. Vertical video has little width to justify a hard pan.
- Ambience and music: full stereo width is fine. Avoid stereo widening by phase inversion: it cancels in mono.
- **Phones often play mono or near-mono.** Check every mix's downmix (tested):

```bash
ffmpeg -hide_banner -nostats -i mix.wav -af "pan=mono|c0=0.5*c0+0.5*c1,volumedetect" -f null - 2>&1 | grep max_volume
```

  If an element drops more than ~3 dB in the downmix compared with the stereo level, it has phase problems. Fix it or narrow it.

## 7. Frequency space (keep the voice clear)

| Band | Owner | Rule |
|---|---|---|
| < 80 Hz | Sub swell, big impacts | High-pass the narration at 80 Hz (`config/audio.json → narration.highpass_hz`). Phones won't reproduce this band: always add a harmonic layer |
| 150–500 Hz | Body of voice, music warmth | Thin the music here (shelving EQ in the mixer) if the voice feels muddy |
| 1–4 kHz | **Speech intelligibility** | Nothing loud may sit here under a spoken word: duck or EQ it |
| 5–10 kHz | Air, whooshes, sparkle | Whooshes are band-limited to 250 Hz–6 kHz in the house recipe |

## 8. Checks before handoff

- Narration never masked: no SFX within ±0.15 s of a stressed word at more than −12 dB
- No cue clips on its own (prepared assets are ≤ −1 dBFS peak)
- Mono downmix check done for whooshes and ambience
- Total cue density ≤ 1 accent per 1.5 s in short-form (more reads as clutter)
