#!/usr/bin/env python3
"""Studio-generated procedural sound: SFX, ambience beds and music beds. Original work, no third-party licence.

    uv run scripts/audio/synth.py --list                                    # recipes and their parameters
    uv run scripts/audio/synth.py --project <slug|path> [--force]          # render every 'generated' cue/track
    uv run scripts/audio/synth.py --recipe whoosh --duration 0.7 --seed 7 --out /tmp/w.wav [--param low_hz=300]

A cue in sound/sound.json or a track in sound/music.json with a "generated" block ({recipe, seed, duration_s?,
params?}) is rendered into its "file" (project-relative, normally sound/generated/<asset_id>.wav). Rendering is
deterministic (seeded noise, fixed maths), so the documents are the source of truth; sound/generated/manifest.json
records a fingerprint per file to skip unchanged renders. Output: 48 kHz stereo 24-bit WAV, prepared to the house
library standard (sound-designer references/mixing-levels.md §2): SFX peak-normalised to −1 dBFS with 5 ms guards,
ambience and music loudness-normalised to −23 LUFS integrated.
"""
from __future__ import annotations

import argparse
import array
import json
import math
import random
import sys
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import audio_common as ac
from studio_core.log import get_logger

SR = ac.SAMPLE_RATE
SYNTH_VERSION = 1
SFX_PEAK_DBFS = -1.0
BED_LUFS = -23.0
NOTE_INDEX = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "F": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8,
              "A": 9, "A#": 10, "BB": 10, "B": 11}
MODES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10],
         "lydian": [0, 2, 4, 6, 7, 9, 11], "mixolydian": [0, 2, 4, 5, 7, 9, 10]}


# ----- helpers -------------------------------------------------------------------

def _f(x: float) -> str:
    return f"{x:.6f}".rstrip("0").rstrip(".") or "0"


def midi_freq(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def chord_midis(key: str, mode: str, degree: int, octave: int) -> list[int]:
    """Diatonic triad on a scale degree (1-based) plus the root an octave up."""
    scale = MODES[mode]
    root = NOTE_INDEX[key.upper()] + 12 * (octave + 1)
    notes = []
    for step in (0, 2, 4):
        idx = degree - 1 + step
        notes.append(root + scale[idx % 7] + 12 * (idx // 7))
    return notes + [notes[0] + 12]


def lavfi_render(inputs: list[str], graph: str, out: Path, duration: float) -> None:
    args: list[str] = []
    for src in inputs:
        args += ["-f", "lavfi", "-i", src]
    ac.ffmpeg(*args, "-filter_complex", graph, "-map", "[out]", "-t", _f(duration), "-ar", str(SR), "-ac", "2",
              "-c:a", "pcm_s24le", str(out))


def write_stereo16(path: Path, left: array.array, right: array.array) -> None:
    """Float sample arrays (≈ −1…1) → 16-bit stereo WAV."""
    data = array.array("h", bytes(4 * len(left)))
    for i, (l, r) in enumerate(zip(left, right)):
        data[2 * i] = max(-32767, min(32767, int(l * 32767)))
        data[2 * i + 1] = max(-32767, min(32767, int(r * 32767)))
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(2)
        fh.setsampwidth(2)
        fh.setframerate(SR)
        fh.writeframes(data.tobytes())


def noise(color: str, d: float, seed: int, amp: float = 0.8) -> str:
    return f"anoisesrc=color={color}:duration={_f(d)}:amplitude={_f(amp)}:seed={seed}:sample_rate={SR}"


def lfo(freq: float, depth: float, phase: float = 0.0) -> str:
    """Slow amplitude modulation (tremolo's minimum rate is 0.1 Hz; gusts need slower)."""
    return (f"volume=volume='{_f(1 - depth / 2)}+{_f(depth / 2)}*sin(2*PI*{_f(freq)}*t+{_f(phase)})':eval=frame")


def sine(freq: float, d: float) -> str:
    return f"sine=frequency={_f(freq)}:duration={_f(d)}:sample_rate={SR}"


# ----- recipes ---------------------------------------------------------------------

@dataclass
class Recipe:
    name: str
    kind: str  # sfx (peak-normalised) | bed (ambience, −23 LUFS) | music (−23 LUFS)
    duration: float
    description: str
    params: dict[str, Any] = field(default_factory=dict)
    build: Callable[[float, int, dict[str, Any], Path, Path], None] | None = None


def _whoosh(d, seed, p, out, work):
    peak = d * float(p["peak_at"])
    lavfi_render([noise("pink", d, seed, 0.9)],
                 f"[0]highpass=f={_f(p['low_hz'])},lowpass=f={_f(p['high_hz'])},"
                 f"afade=t=in:st=0:d={_f(peak)}:curve=exp,afade=t=out:st={_f(peak)}:d={_f(d - peak)}:curve=qsin,"
                 f"aformat=channel_layouts=stereo,apulsator=hz={_f(p['pan_hz'])}:amount=0.35[out]", out, d)


def _tick(d, seed, p, out, work):
    f = float(p["freq"])
    lavfi_render([sine(f, d), sine(2 * f, d)],
                 f"[0][1]amix=inputs=2:normalize=0:weights=1 0.35,afade=t=out:st=0.004:d={_f(max(0.005, d - 0.004))}:curve=exp,"
                 "aformat=channel_layouts=stereo[out]", out, d)


def _subswell(d, seed, p, out, work):
    f0 = float(p["f0"])
    lavfi_render([sine(f0, d), sine(2 * f0, d), sine(4 * f0, d)],
                 f"[0][1][2]amix=inputs=3:normalize=0:weights=1 0.5 0.18,afade=t=in:st=0:d={_f(d * 0.8)}:curve=exp,"
                 f"afade=t=out:st={_f(d * 0.85)}:d={_f(d * 0.15)},aformat=channel_layouts=stereo[out]", out, d)


def _thud(d, seed, p, out, work):
    f0, f1, tau, dec = float(p["f0"]), float(p["f0"]) * 2.2, 0.03, float(p["decay_s"])
    expr = f"sin(2*PI*({_f(f0)}*t+{_f((f1 - f0) * tau)}*(1-exp(-t/{_f(tau)}))))*exp(-t/{_f(dec)})"
    lavfi_render([f"aevalsrc=exprs={expr}:sample_rate={SR}:duration={_f(d)}", noise("brown", d, seed, 0.9)],
                 f"[1]lowpass=f={_f(p['brightness_hz'])},volume=volume='exp(-t/{_f(dec * 0.35)})':eval=frame[n];"
                 f"[0][n]amix=inputs=2:normalize=0:weights=1 0.7,lowpass=f={_f(p['brightness_hz'] * 1.5)},"
                 "afade=t=in:st=0:d=0.002,aformat=channel_layouts=stereo[out]", out, d)


def _rustle(d, seed, p, out, work):
    lavfi_render([noise("white", d, seed, 0.6)],
                 f"[0]highpass=f={_f(p['low_hz'])},lowpass=f={_f(p['high_hz'])},tremolo=f={_f(p['flutter_hz'])}:d=0.7,"
                 f"afade=t=in:st=0:d={_f(d * 0.2)},afade=t=out:st={_f(d * 0.45)}:d={_f(d * 0.55)}:curve=qsin,"
                 "aformat=channel_layouts=stereo,stereotools=mlev=1:slev=0.6[out]", out, d)


def _rise(d, seed, p, out, work):
    f0, f1 = float(p["f_start"]), float(p["f_end"])
    k = (f1 - f0) / (2 * d)
    expr = f"0.6*sin(2*PI*({_f(f0)}*t+{_f(k)}*t*t))+0.15*sin(4*PI*({_f(f0)}*t+{_f(k)}*t*t))"
    lavfi_render([f"aevalsrc=exprs={expr}:sample_rate={SR}:duration={_f(d)}"],
                 f"[0]afade=t=in:st=0:d={_f(min(0.08, d / 4))},afade=t=out:st={_f(d * 0.8)}:d={_f(d * 0.2)},"
                 "aformat=channel_layouts=stereo[out]", out, d)


def _ping(d, seed, p, out, work):
    f = float(p["freq"])
    expr = (f"(0.6*sin(2*PI*{_f(f)}*t)*exp(-t/0.35)+0.25*sin(2*PI*{_f(f * 2.756)}*t)*exp(-t/0.18)"
            f"+0.12*sin(2*PI*{_f(f * 5.404)}*t)*exp(-t/0.09))")
    lavfi_render([f"aevalsrc=exprs={expr}:sample_rate={SR}:duration={_f(d)}"],
                 "[0]afade=t=in:st=0:d=0.002,aformat=channel_layouts=stereo,aecho=0.8:0.6:70|110:0.25|0.18[out]", out, d)


def _swell(d, seed, p, out, work):
    """Tonal + noise riser that peaks at the end (a reveal stinger)."""
    notes = chord_midis(p["key"], p["mode"], int(p["degree"]), 3)
    tones = "+".join(f"0.16*sin(2*PI*{_f(midi_freq(m))}*t)" for m in notes)
    lavfi_render([f"aevalsrc=exprs={tones}:sample_rate={SR}:duration={_f(d)}", noise("pink", d, seed, 0.5)],
                 f"[1]highpass=f=400,lowpass=f=5000[n];[0][n]amix=inputs=2:normalize=0:weights=1 0.35,"
                 f"afade=t=in:st=0:d={_f(d * 0.92)}:curve=exp,afade=t=out:st={_f(d * 0.94)}:d={_f(d * 0.06)},"
                 "aformat=channel_layouts=stereo[out]", out, d)


def _wind(d, seed, p, out, work):
    lavfi_render([noise("pink", d, seed, 0.7), noise("pink", d, seed + 1, 0.7), noise("brown", d, seed + 2, 0.8)],
                 f"[0]lowpass=f={_f(p['high_hz'])},highpass=f=120,{lfo(float(p['gust_hz']), 0.55)}[l];"
                 f"[1]lowpass=f={_f(p['high_hz'])},highpass=f=120,{lfo(float(p['gust_hz']) * 0.83, 0.55, 1.3)}[r];"
                 "[l][r]join=inputs=2:channel_layout=stereo[w];"
                 f"[2]lowpass=f=380,{lfo(0.07, 0.5, 0.4)},aformat=channel_layouts=stereo[b];"
                 "[w][b]amix=inputs=2:normalize=0:weights=1 0.6[out]", out, d)


def _rumble(d, seed, p, out, work):
    lavfi_render([noise("brown", d, seed, 0.9), sine(float(p["f0"]), d)],
                 f"[0]lowpass=f={_f(p['cutoff_hz'])},tremolo=f=0.2:d=0.3[n];[n][1]amix=inputs=2:normalize=0:weights=1 0.25,"
                 "aformat=channel_layouts=stereo[out]", out, d)


def _drone(d, seed, p, out, work):
    f0 = float(p["f0"])
    exprs = [f"0.3*sin(2*PI*{_f(f0)}*t)+0.18*sin(2*PI*{_f(f0 * 1.5)}*t)+0.12*sin(2*PI*{_f(f0 * 2.004)}*t)",
             f"0.3*sin(2*PI*{_f(f0 * 1.002)}*t)+0.18*sin(2*PI*{_f(f0 * 1.497)}*t)+0.12*sin(2*PI*{_f(f0 * 2.0)}*t)"]
    lavfi_render([f"aevalsrc=exprs={exprs[0]}|{exprs[1]}:sample_rate={SR}:duration={_f(d)}", noise("brown", d, seed, 0.3)],
                 f"[1]lowpass=f=200,aformat=channel_layouts=stereo[n];[0][n]amix=inputs=2:normalize=0:weights=1 0.4,"
                 f"lowpass=f={_f(p['cutoff_hz'])},tremolo=f=0.11:d=0.25[out]", out, d)


def _outdoor_day(d, seed, p, out, work):
    """Light wind with sparse synthesised birdsong chirps (original, not recordings)."""
    wind = work / "outdoor_wind.wav"
    _wind(d, seed, {"high_hz": 900, "gust_hz": 0.12}, wind, work)
    rng = random.Random(seed)
    n = int(d * SR)
    left, right = array.array("f", bytes(4 * n)), array.array("f", bytes(4 * n))
    t = rng.uniform(0.3, 1.0)
    while t < d - 0.4:
        pan = rng.uniform(0.2, 0.8)
        base = rng.uniform(2600, 4200) * float(p["pitch"])
        for _ in range(rng.randint(2, 4)):  # a phrase of 2–4 chirps
            dur = rng.uniform(0.05, 0.12)
            f_end = base * rng.uniform(1.2, 1.6)
            start = int(t * SR)
            length = int(dur * SR)
            phase = 0.0
            for i in range(length):
                if start + i >= n:
                    break
                x = i / length
                f = base + (f_end - base) * x
                phase += 2 * math.pi * f / SR
                v = 0.22 * math.sin(phase) * math.sin(math.pi * x) ** 2
                left[start + i] += v * (1 - pan)
                right[start + i] += v * pan
            t += dur + rng.uniform(0.03, 0.09)
        t += rng.uniform(0.8, 3.0) / max(0.1, float(p["density"]))
    birds = work / "outdoor_birds.wav"
    write_stereo16(birds, left, right)
    ac.ffmpeg("-i", str(wind), "-i", str(birds), "-filter_complex",
              f"[1]volume={_f(p['birds_gain'])},aecho=0.7:0.5:90:0.2[b];[0][b]amix=inputs=2:normalize=0[out]",
              "-map", "[out]", "-t", _f(d), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", str(out))


def _progression(p: dict[str, Any]) -> list[int]:
    return [int(x) for x in str(p["progression"]).split("-") if x.strip()]


def _pad(d, seed, p, out, work):
    """Sustained chord pad: detuned sine voices per chord, crossfaded, gently filtered and echoed."""
    beat = 60.0 / float(p["tempo_bpm"])
    chord_len = beat * 4 * float(p["bars_per_chord"])
    prog = _progression(p)
    xf = min(1.5, chord_len / 3)
    inputs, labels, parts = [], [], []
    count = max(1, math.ceil(d / chord_len))
    for i in range(count):
        notes = chord_midis(p["key"], p["mode"], prog[i % len(prog)], int(p["octave"]))
        voices = "+".join(f"0.11*sin(2*PI*{_f(midi_freq(m))}*t)+0.11*sin(2*PI*{_f(midi_freq(m) * 1.0023)}*t)" for m in notes)
        start = max(0.0, i * chord_len - (xf if i else 0))
        length = min(d - start, chord_len + (xf if i else 0) + xf)
        if length <= 0.05:
            break
        inputs.append(f"aevalsrc=exprs={voices}:sample_rate={SR}:duration={_f(length)}")
        k = len(inputs) - 1
        delay = int(round(start * SR))
        parts.append(f"[{k}]afade=t=in:st=0:d={_f(min(xf, length / 2))},afade=t=out:st={_f(max(0, length - xf))}:d={_f(min(xf, length))},"
                     f"adelay=delays={delay}S:all=1[c{k}]")
        labels.append(f"[c{k}]")
    graph = ";".join(parts) + ";" + "".join(labels) + (
        f"amix=inputs={len(labels)}:normalize=0,lowpass=f={_f(p['brightness_hz'])},tremolo=f=0.13:d=0.15,"
        "aformat=channel_layouts=stereo,aecho=0.8:0.7:60|97:0.28|0.2,apad[out]")
    lavfi_render(inputs, graph, out, d)


def _pulse(d, seed, p, out, work):
    """Soft plucked arpeggio over the chord progression, on top of a quiet pad."""
    pad = work / "pulse_pad.wav"
    _pad(d, seed, {**p, "brightness_hz": 1800, "octave": int(p["octave"]) - 1}, pad, work)
    beat = 60.0 / float(p["tempo_bpm"])
    step = beat / 2
    chord_len = beat * 4 * float(p["bars_per_chord"])
    prog = _progression(p)
    pattern = [0, 1, 2, 1, 3, 2, 1, 2]
    n = int(d * SR)
    left, right = array.array("f", bytes(4 * n)), array.array("f", bytes(4 * n))
    tail = min(0.7, step * 3)
    k = 0
    t = 0.0
    while t < d:
        chord = chord_midis(p["key"], p["mode"], prog[int(t // chord_len) % len(prog)], int(p["octave"]))
        f = midi_freq(chord[pattern[k % len(pattern)]])
        pan = 0.35 if k % 2 == 0 else 0.65
        start = int(t * SR)
        w = 2 * math.pi * f / SR
        accent = 1.0 if k % 4 == 0 else 0.7
        for i in range(min(int(tail * SR), n - start)):
            x = i / SR
            env = (1 - math.exp(-x / 0.004)) * math.exp(-x / 0.22) * accent
            v = 0.2 * env * (math.sin(w * i) + 0.3 * math.sin(2 * w * i))
            left[start + i] += v * (1 - pan)
            right[start + i] += v * pan
        k += 1
        t += step
    plucks = work / "pulse_plucks.wav"
    write_stereo16(plucks, left, right)
    ac.ffmpeg("-i", str(pad), "-i", str(plucks), "-filter_complex",
              f"[1]lowpass=f={_f(p['brightness_hz'])},aecho=0.8:0.5:{_f(beat * 750)}:0.25[pl];[0]volume=0.45[pd];"
              "[pd][pl]amix=inputs=2:normalize=0[out]",
              "-map", "[out]", "-t", _f(d), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", str(out))


MUSIC_DEFAULTS = {"key": "D", "mode": "minor", "progression": "1-6-3-7", "tempo_bpm": 90, "bars_per_chord": 1, "octave": 3,
                  "brightness_hz": 2600}

RECIPES: dict[str, Recipe] = {r.name: r for r in [
    Recipe("whoosh", "sfx", 0.7, "Band-limited pink-noise swell with stereo movement (motion, transitions, air)",
           {"low_hz": 250, "high_hz": 6000, "peak_at": 0.65, "pan_hz": 1.4}, _whoosh),
    Recipe("tick", "sfx", 0.04, "House tick: tonal blip with octave, fast decay (UI, Measure Line, cuts)", {"freq": 1760}, _tick),
    Recipe("subswell", "sfx", 1.5, "Sub swell for reveals: fundamental plus 2× and 4× so phones hear it", {"f0": 45}, _subswell),
    Recipe("thud", "sfx", 0.9, "Impact: pitch-dropping sine thump plus low-passed noise burst (landings, hits)",
           {"f0": 55, "brightness_hz": 900, "decay_s": 0.25}, _thud),
    Recipe("rustle", "sfx", 0.5, "Foley-like cloth or release rustle: fluttered band-passed noise",
           {"low_hz": 900, "high_hz": 5000, "flutter_hz": 18}, _rustle),
    Recipe("rise", "sfx", 1.2, "Thin rising tone (Measure Line draw, Time Ticker build)", {"f_start": 900, "f_end": 1400}, _rise),
    Recipe("ping", "sfx", 1.2, "Bell-like ping with short shimmer (labels appearing, sparkle)", {"freq": 1568}, _ping),
    Recipe("swell", "sfx", 2.0, "Tonal + noise riser peaking at its end (reveal stinger)",
           {"key": "D", "mode": "minor", "degree": 1}, _swell),
    Recipe("wind", "bed", 12.0, "Outdoor wind bed: decorrelated pink noise with slow gusts", {"high_hz": 1200, "gust_hz": 0.15}, _wind),
    Recipe("rumble", "bed", 10.0, "Low rumble bed (engines, deep space pressure, descent)", {"cutoff_hz": 120, "f0": 38}, _rumble),
    Recipe("drone", "bed", 10.0, "Low tonal hum bed with slow beating (vacuum, space, tension)", {"f0": 55, "cutoff_hz": 600}, _drone),
    Recipe("outdoor_day", "bed", 12.0, "Light wind with sparse synthesised birdsong", {"pitch": 1.0, "density": 1.0, "birds_gain": 0.5},
           _outdoor_day),
    Recipe("pad", "music", 30.0, "Sustained chord pad bed (curiosity, wonder, calm)", dict(MUSIC_DEFAULTS), _pad),
    Recipe("pulse", "music", 30.0, "Plucked eighth-note arpeggio over a quiet pad (explanatory momentum)",
           {**MUSIC_DEFAULTS, "octave": 4, "brightness_hz": 4000}, _pulse),
]}


# ----- rendering --------------------------------------------------------------------

def render(recipe_name: str, out: Path, duration: float | None = None, seed: int = 1, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Render one recipe to `out` (48 kHz stereo 24-bit WAV), prepared to the house level. Returns measurements."""
    if recipe_name not in RECIPES:
        raise ac.StudioError(f"unknown recipe '{recipe_name}' (have: {', '.join(RECIPES)})")
    recipe = RECIPES[recipe_name]
    unknown = set(params or {}) - set(recipe.params)
    if unknown:
        raise ac.StudioError(f"recipe '{recipe_name}' has no parameter(s) {sorted(unknown)} (has: {sorted(recipe.params)})")
    p = {**recipe.params, **(params or {})}
    d = float(duration or recipe.duration)
    if d <= 0:
        raise ac.StudioError("duration must be positive")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="studio-synth-") as tmp:
        work = Path(tmp)
        raw = work / "raw.wav"
        recipe.build(d, int(seed), p, raw, work)
        if recipe.kind == "sfx":
            guarded = work / "guarded.wav"  # 5 ms guards first, so the peak is measured on what ships
            ac.ffmpeg("-i", str(raw), "-af", f"afade=t=in:st=0:d=0.005,afade=t=out:st={_f(max(0.0, d - 0.005))}:d=0.005",
                      "-c:a", "pcm_f32le", str(guarded))
            raw = guarded
            peak = ac.peak_dbfs(raw)
            if peak is None:
                raise ac.StudioError(f"{recipe_name}: rendered silence")
            gain = SFX_PEAK_DBFS - peak
            chain = f"volume={_f(gain)}dB"
        else:
            level = ac.loudness(raw)["integrated_lufs"]
            if level is None:
                raise ac.StudioError(f"{recipe_name}: rendered silence")
            gain = BED_LUFS - level
            chain = f"volume={_f(gain)}dB,alimiter=limit={_f(ac.db_to_amp(-1.5))}:level=false:latency=true,afade=t=in:st=0:d=0.02," \
                    f"afade=t=out:st={_f(max(0.0, d - 0.05))}:d=0.05"
        tmp_out = out.with_name(f".{out.name}.part.wav")
        ac.ffmpeg("-i", str(raw), "-af", chain, "-t", _f(d), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", str(tmp_out))
        tmp_out.replace(out)
    meas = ac.loudness(out)
    return {"recipe": recipe_name, "kind": recipe.kind, "duration_s": d, "peak_dbfs": ac.peak_dbfs(out), **meas}


# ----- project rendering ---------------------------------------------------------------

def procedural_enabled() -> bool:
    """The user switched procedural audio off (2026-12-12): ElevenLabs makes all audio unless they turn it back on."""
    return bool((ac.audio_config().get("procedural") or {}).get("enabled", False))


def scene_starts(timeline: dict[str, Any]) -> dict[str, float]:
    fps = timeline["fps"]
    return {s["id"]: (s["frame_start"] - 1) / fps for s in timeline["scenes"]}


def scene_ends(timeline: dict[str, Any]) -> dict[str, float]:
    fps = timeline["fps"]
    return {s["id"]: s["frame_end"] / fps for s in timeline["scenes"]}


def cue_window(cue: dict[str, Any], timeline: dict[str, Any]) -> tuple[float, float]:
    """Global (start, length) of a sound cue: duration_s, else to the end of its last spanned scene, else its scene."""
    start = scene_starts(timeline)[cue["scene_id"]] + float(cue["at_s"])
    if cue.get("duration_s"):
        return start, float(cue["duration_s"])
    last = (cue.get("spans_scenes") or [cue["scene_id"]])[-1]
    return start, max(0.01, scene_ends(timeline)[last] - start)


def track_window(track: dict[str, Any], timeline: dict[str, Any]) -> tuple[float, float]:
    starts = scene_starts(timeline)
    start = starts[track["start_scene"]] + float(track["start_s"])
    end = (starts[track["end_scene"]] + float(track["end_s"])) if track.get("end_scene") and track.get("end_s") is not None \
        else timeline["total_duration_s"]
    return start, max(0.01, end - start)


def project_items(project_dir: Path) -> list[dict[str, Any]]:
    """Every generated cue/track with the duration it must be rendered at."""
    timeline = ac.load_doc(project_dir, "plans/timeline.json", required=False)
    sound = ac.load_doc(project_dir, "sound/sound.json", required=False) or {}
    music = ac.load_doc(project_dir, "sound/music.json", required=False) or {}
    items = []
    for cue in sound.get("cues", []):
        gen = cue.get("generated")
        if not gen:
            continue
        dur = gen.get("duration_s") or cue.get("duration_s")
        if not dur and cue.get("trim_in_s") is None and timeline:
            dur = cue_window(cue, timeline)[1]
        if not dur:
            dur = RECIPES[gen["recipe"]].duration if gen["recipe"] in RECIPES else None
        items.append({"id": cue["id"], "file": cue["file"], "gen": gen, "duration": float(dur) + float(cue.get("trim_in_s", 0) or 0)})
    for track in music.get("tracks", []):
        gen = track.get("generated")
        if not gen:
            continue
        dur = gen.get("duration_s")
        if not dur:
            if not timeline:
                raise ac.StudioError(f"track {track['id']}: no generated.duration_s and no plans/timeline.json to size it")
            dur = track_window(track, timeline)[1] + float(track.get("trim_in_s", 0) or 0) + 0.5
        items.append({"id": track["id"], "file": track["file"], "gen": gen, "duration": round(float(dur), 3)})
    return items


def render_project(project_dir: Path, force: bool = False, only: set[str] | None = None, logger=None) -> list[dict[str, Any]]:
    manifest_path = project_dir / "sound" / "generated" / "manifest.json"
    manifest = ac.load_json(manifest_path) if manifest_path.is_file() else {"synth_version": SYNTH_VERSION, "files": {}}
    results = []
    for item in project_items(project_dir):
        if only and item["id"] not in only:
            continue
        target = project_dir / item["file"]
        if not str(target.resolve()).startswith(str(project_dir.resolve()) + "/"):
            raise ac.StudioError(f"{item['id']}: generated file {item['file']} must be inside the project (sound/generated/...)")
        gen = item["gen"]
        fp = ac.sha256_json({"v": SYNTH_VERSION, "recipe": gen["recipe"], "seed": gen["seed"], "params": gen.get("params", {}),
                             "duration": item["duration"]})
        known = manifest["files"].get(item["file"])
        if not force and known and known.get("fingerprint") == fp and target.is_file() and ac.sha256_file(target) == known.get("sha256"):
            results.append({"id": item["id"], "file": item["file"], "status": "unchanged"})
            continue
        meas = render(gen["recipe"], target, item["duration"], gen["seed"], gen.get("params"))
        manifest["files"][item["file"]] = {"fingerprint": fp, "sha256": ac.sha256_file(target), "recipe": gen["recipe"],
                                           "seed": gen["seed"], "duration_s": item["duration"], "rendered_at": ac.now_iso(),
                                           "origin": "studio-generated (scripts/audio/synth.py): original work, no third-party licence"}
        results.append({"id": item["id"], "file": item["file"], "status": "rendered", **meas})
        if logger:
            logger.info("%s → %s (%s, %.2fs)", item["id"], item["file"], gen["recipe"], item["duration"])
    manifest["synth_version"] = SYNTH_VERSION
    ac.write_json_atomic(manifest_path, manifest)
    return results


def _parse_param(text: str) -> tuple[str, Any]:
    key, _, value = text.partition("=")
    for cast in (int, float):
        try:
            return key, cast(value)
        except ValueError:
            pass
    return key, {"true": True, "false": False}.get(value.lower(), value)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="list recipes and parameters")
    ap.add_argument("--project", help="render every generated cue/track of a project")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", help="comma-separated cue/track ids")
    ap.add_argument("--recipe")
    ap.add_argument("--out")
    ap.add_argument("--duration", type=float)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--param", action="append", default=[], help="key=value (repeatable)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    if not args.list and not procedural_enabled():
        print("error: procedural audio is disabled (config/audio.json → procedural.enabled is false): the user wants "
              "ElevenLabs for all audio. Use scripts/audio/elevenlabs_sfx.py and elevenlabs_music.py.", file=sys.stderr)
        return 2
    try:
        if args.list:
            for r in RECIPES.values():
                params = ", ".join(f"{k}={v}" for k, v in r.params.items())
                print(f"{r.name:12} {r.kind:5} {r.duration:>5.2f}s  {r.description}\n{'':25}{params}")
            return 0
        if args.project:
            project_dir = ac.resolve_project(args.project)
            only = {s.strip() for s in args.only.split(",")} if args.only else None
            results = render_project(project_dir, args.force, only, get_logger(project_dir, args.verbose))
            rendered = [r for r in results if r["status"] == "rendered"]
            print(f"{len(rendered)} rendered, {len(results) - len(rendered)} unchanged.")
            return 0
        if not (args.recipe and args.out):
            ap.error("give --list, --project, or --recipe with --out")
        meas = render(args.recipe, Path(args.out), args.duration, args.seed, dict(_parse_param(p) for p in args.param))
        print(json.dumps(meas))
        return 0
    except ac.StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
