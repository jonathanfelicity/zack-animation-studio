#!/usr/bin/env python3
"""Mix narration, SFX, ambience and music into stems and a programme master, measured against config/audio.json.

    uv run scripts/audio/mix.py --project <slug|path> [--preview] [--no-record]

Inputs: plans/timeline.json (required), narration/narration.json (required), sound/sound.json and sound/music.json
(optional). Generated cues/tracks whose files are missing are rendered first with synth.py.

Levels (sound-designer references/mixing-levels.md):
  narration  each file loudness-matched to audio.json narration.target_lufs (−16) + mix.narration_gain_db, high-passed
  sfx        file peak referenced to −1 dBFS, then cue gain_db
  ambience   file loudness referenced to −23 LUFS, then cue gain_db
  music      file loudness referenced so gain_db 0 sits mix.music_bed_db (−20 dB) under the narration level,
             planned silences carved out, then ducked under the narration with sidechaincompress
  master     sum of the four stems, gain to master.target_lufs (−14) with a look-ahead limiter for true peak
             (master.true_peak_dbtp −1), measured again; up to three passes

Outputs (docs/architecture/media-contracts.md): sound/stems/{narration,sfx,ambience,music,master}.wav, 48 kHz stereo
24-bit PCM, programme length, t = 0 at frame 1. Measurements go to sound/sound.json → mix_report (rewritten only when
they change). --preview writes to sound/stems/preview/ and records nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import audio_common as ac
import synth
from studio_core.log import get_logger

SR = ac.SAMPLE_RATE
SFX_KINDS = {"sfx", "transition", "stinger"}
LUFS_TOLERANCE = 1.0
STEMS = ("narration", "sfx", "ambience", "music")


@dataclass
class Clip:
    path: Path
    delay_s: float
    chain: str
    loop: bool = False
    label: str = ""


def _f(x: float) -> str:
    return synth._f(x)


def render_stem(clips: list[Clip], out: Path, total_samples: int, post: str = "") -> list[str]:
    """Place clips on a silent programme-length timeline and write a 48 kHz stereo 24-bit WAV. Returns the command."""
    args: list[str] = []
    parts: list[str] = []
    for i, clip in enumerate(clips):
        if clip.loop:
            args += ["-stream_loop", "-1"]
        args += ["-i", str(clip.path)]
        chain = f"aresample={SR},aformat=sample_fmts=fltp:channel_layouts=stereo"
        if clip.chain:
            chain += "," + clip.chain
        parts.append(f"[{i}:a]{chain},adelay=delays={int(round(clip.delay_s * SR))}S:all=1[a{i}]")
    if clips:
        mix = "".join(f"[a{i}]" for i in range(len(clips))) + f"amix=inputs={len(clips)}:normalize=0:duration=longest"
        # fixed frame sizes keep frame-evaluated expressions (silence envelope) deterministic
        graph = ";".join(parts) + f";{mix},apad=whole_len={total_samples},atrim=end_sample={total_samples}" + (
            f",asetnsamples=n=480:p=0,{post}" if post else "") + "[out]"
    else:
        args += ["-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo"]
        graph = f"[0:a]atrim=end_sample={total_samples}[out]"
    cmd = ["-filter_complex", graph, "-map", "[out]", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", str(out)]
    ac.ffmpeg(*args, *cmd)
    return ["ffmpeg", *args, *cmd]


def fades(chain: list[str], dur: float, fade_in: float | None, fade_out: float | None) -> None:
    if fade_in:
        chain.append(f"afade=t=in:st=0:d={_f(min(fade_in, dur))}")
    if fade_out:
        chain.append(f"afade=t=out:st={_f(max(0.0, dur - fade_out))}:d={_f(min(fade_out, dur))}")


def silence_envelope(windows: list[tuple[float, float]], fade_out: float = 0.15, fade_in: float = 0.4) -> str:
    """volume expression that drops the music to 0 inside each (start, end) window, with short ramps."""
    factors = []
    for a, b in windows:
        factors.append(f"if(lt(t,{_f(a - fade_out)}),1,if(lt(t,{_f(a)}),({_f(a)}-t)/{_f(fade_out)},"
                       f"if(lt(t,{_f(b)}),0,if(lt(t,{_f(b + fade_in)}),(t-{_f(b)})/{_f(fade_in)},1))))")
    return "volume=volume='" + "*".join(factors) + "':eval=frame"


def inputs_hash(project_dir: Path, docs: list[str], files: list[Path]) -> str:
    h = hashlib.sha256()
    for rel in docs:
        path = project_dir / rel
        if path.is_file():
            doc = ac.load_json(path)
            if isinstance(doc, dict):  # the report itself and timestamps must not feed back into the hash
                doc = {k: v for k, v in doc.items() if k not in ("mix_report", "meta")}
            h.update(rel.encode() + b"\0" + ac.sha256_json(doc).encode())
    for f in sorted(set(files)):
        h.update(str(f.name).encode() + b"\0" + ac.sha256_file(f).encode())
    return h.hexdigest()


def plan_mix(project_dir: Path, logger=None) -> dict[str, Any]:
    cfg = ac.audio_config()
    timeline = ac.load_doc(project_dir, "plans/timeline.json")
    narr = ac.load_doc(project_dir, "narration/narration.json")
    sound = ac.load_doc(project_dir, "sound/sound.json", required=False)
    music = ac.load_doc(project_dir, "sound/music.json", required=False)
    total = float(timeline["total_duration_s"])
    starts = synth.scene_starts(timeline)
    durations = {s["id"]: s["duration_s"] for s in timeline["scenes"]}
    mixcfg = (sound or {}).get("mix", {})
    problems = []
    bad = [s["id"] for s in narr["segments"] if s["status"] != "ok"]
    if bad:
        raise ac.StudioError(f"narration segments not ok: {bad}")
    if [s["id"] for s in timeline["scenes"]] != [s["id"] for s in narr["segments"]]:
        raise ac.StudioError("timeline scenes do not match the narration segments: rebuild the timeline (timeline.py)")
    for cue in (sound or {}).get("cues", []):
        if cue["scene_id"] not in durations:
            problems.append(f"cue {cue['id']}: unknown scene {cue['scene_id']}")
        elif cue["at_s"] >= durations[cue["scene_id"]]:
            problems.append(f"cue {cue['id']} starts at {cue['at_s']}s but scene {cue['scene_id']} lasts {durations[cue['scene_id']]}s")
    for track in (music or {}).get("tracks", []):
        for key in ("start_scene", "end_scene"):
            if track.get(key) and track[key] not in durations:
                problems.append(f"track {track['id']}: unknown scene {track[key]}")
    for gap in (music or {}).get("silences", []):
        if gap["scene_id"] not in durations or gap["at_s"] + gap["duration_s"] > durations[gap["scene_id"]] + 1e-6:
            problems.append(f"music silence at {gap['scene_id']}+{gap['at_s']}s runs past its scene")
    if problems:
        raise ac.StudioError("sound/music plans do not fit the timeline (re-time them to the current narration):\n  " + "\n  ".join(problems))
    return {"cfg": cfg, "timeline": timeline, "narr": narr, "sound": sound, "music": music, "total": total, "starts": starts,
            "mixcfg": mixcfg}


def mix(project_dir: Path, preview: bool = False, record: bool = True, logger=None,
        allow_procedural: bool | None = None) -> dict[str, Any]:
    plan = plan_mix(project_dir, logger)
    cfg, timeline, narr, sound, music = plan["cfg"], plan["timeline"], plan["narr"], plan["sound"], plan["music"]
    total, starts, mixcfg = plan["total"], plan["starts"], plan["mixcfg"]
    total_samples = int(round(total * SR))
    narr_target = float(cfg["narration"]["target_lufs"]) + float(mixcfg.get("narration_gain_db", 0))
    master_target = float(mixcfg.get("target_lufs", cfg["master"]["target_lufs"]))
    tp_target = float(mixcfg.get("true_peak_dbtp", cfg["master"]["true_peak_dbtp"]))
    bed_db = float(mixcfg.get("music_bed_db", cfg["music"]["bed_db_under_narration"]))
    duck = {**cfg["ducking"], **mixcfg.get("ducking", {})}
    min_narr_over_music = abs(float(cfg["music"]["bed_db_under_narration"])) - 5

    # render missing generated files first (deterministic, free)
    missing = [i["id"] for i in synth.project_items(project_dir) if not (project_dir / i["file"]).is_file()]
    if missing:
        if not (synth.procedural_enabled() if allow_procedural is None else allow_procedural):
            raise ac.StudioError(f"procedural cues/tracks {missing} have no audio file, and procedural audio is disabled "
                                 "(the user wants ElevenLabs for all audio): re-plan them with an \"elevenlabs\" block and run "
                                 "elevenlabs_sfx.py / elevenlabs_music.py")
        synth.render_project(project_dir, only=set(missing), logger=logger)

    used_files: list[Path] = []
    out_dir = project_dir / "sound" / "stems" / ("preview" if preview else "")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem_paths = {k: out_dir / f"{k}.wav" for k in (*STEMS, "master")}
    notes: list[str] = []

    # narration
    narr_clips = []
    scene_by_id = {s["id"]: s for s in timeline["scenes"]}
    for seg in narr["segments"]:
        path = ac.resolve_media(project_dir, seg["file"])
        level = ac.loudness(path)["integrated_lufs"]
        if level is None:
            raise ac.StudioError(f"narration {seg['id']} is silent")
        used_files.append(path)
        offset = starts[seg["id"]] + float(scene_by_id[seg["id"]]["audio"]["offset_s"])
        narr_clips.append(Clip(path, offset, f"highpass=f={_f(cfg['narration'].get('highpass_hz', 80))},volume={_f(narr_target - level)}dB",
                               label=seg["id"]))
    if narr.get("provider") != "elevenlabs":
        notes.append(f"narration is a {narr.get('provider')} draft: not deliverable")

    # sfx + ambience
    sfx_clips, amb_clips = [], []
    for cue in (sound or {}).get("cues", []):
        path = ac.resolve_media(project_dir, cue["file"])
        if not path.is_file():
            hint = " (ElevenLabs audio not generated yet: run scripts/audio/elevenlabs_sfx.py)" if "elevenlabs" in cue else ""
            raise ac.StudioError(f"cue {cue['id']}: file {cue['file']} not found{hint}")
        used_files.append(path)
        start, window = synth.cue_window(cue, timeline)
        trim = float(cue.get("trim_in_s") or 0)
        file_len = ac.decoded_duration(path) - trim
        dur = float(cue["duration_s"]) if cue.get("duration_s") else (window if cue["kind"] == "ambience" else file_len)
        loop = bool(cue.get("loop")) and dur > file_len + 1e-3
        chain = [f"atrim=start={_f(trim)}:duration={_f(dur)}", "asetpts=PTS-STARTPTS"]
        if cue["kind"] == "ambience":
            ref = ac.loudness(path)["integrated_lufs"]
            if ref is None:
                notes.append(f"cue {cue['id']} is silent; skipped")
                continue
            gain = (synth.BED_LUFS - ref) + float(cue["gain_db"])
        else:
            peak = ac.peak_dbfs(path)
            if peak is None:
                notes.append(f"cue {cue['id']} is silent; skipped")
                continue
            gain = (synth.SFX_PEAK_DBFS - peak) + float(cue["gain_db"])
        fades(chain, dur, cue.get("fade_in_s"), cue.get("fade_out_s"))
        chain.append(f"volume={_f(gain)}dB")
        clip = Clip(path, start, ",".join(chain), loop=loop, label=cue["id"])
        (amb_clips if cue["kind"] == "ambience" else sfx_clips).append(clip)

    # music (pre-duck)
    music_clips = []
    for track in (music or {}).get("tracks", []):
        path = ac.resolve_media(project_dir, track["file"])
        if not path.is_file():
            hint = " (ElevenLabs audio not generated yet: run scripts/audio/elevenlabs_music.py)" if "elevenlabs" in track else ""
            raise ac.StudioError(f"track {track['id']}: file {track['file']} not found{hint}")
        used_files.append(path)
        start, dur = synth.track_window(track, timeline)
        trim = float(track.get("trim_in_s") or 0)
        ref = ac.loudness(path)["integrated_lufs"]
        if ref is None:
            notes.append(f"track {track['id']} is silent; skipped")
            continue
        loop = ac.decoded_duration(path) - trim < dur - 1e-3
        gain = (narr_target + bed_db - ref) + float(track["gain_db"])
        chain = [f"atrim=start={_f(trim)}:duration={_f(dur)}", "asetpts=PTS-STARTPTS"]
        fades(chain, dur, track.get("fade_in_s"), track.get("fade_out_s"))
        chain.append(f"volume={_f(gain)}dB")
        music_clips.append(Clip(path, start, ",".join(chain), loop=loop, label=track["id"]))
        if loop:
            notes.append(f"track {track['id']} is shorter than its window and was looped")
    windows = [(starts[g["scene_id"]] + g["at_s"], starts[g["scene_id"]] + g["at_s"] + g["duration_s"]) for g in (music or {}).get("silences", [])]

    commands = []
    with tempfile.TemporaryDirectory(prefix="studio-mix-") as tmp:
        work = Path(tmp)
        commands.append(render_stem(narr_clips, stem_paths["narration"], total_samples))
        commands.append(render_stem(sfx_clips, stem_paths["sfx"], total_samples))
        commands.append(render_stem(amb_clips, stem_paths["ambience"], total_samples))
        pre = work / "music_preduck.wav"
        commands.append(render_stem(music_clips, pre, total_samples, silence_envelope(windows) if windows and music_clips else ""))
        if music_clips and duck.get("enabled", True):
            graph = (f"[0:a]asetnsamples=n=1024:p=0[m];[1:a]asetnsamples=n=1024:p=0[k];[m][k]sidechaincompress=threshold={_f(duck['threshold'])}:ratio={_f(duck['ratio'])}:"
                     f"attack={_f(duck['attack_ms'])}:release={_f(duck['release_ms'])},atrim=end_sample={total_samples}[out]")
            cmd = ["-i", str(pre), "-i", str(stem_paths["narration"]), "-filter_complex", graph, "-map", "[out]",
                   "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s24le", str(stem_paths["music"])]
            ac.ffmpeg(*cmd)
            commands.append(["ffmpeg", *cmd])
        else:
            pre.replace(stem_paths["music"])

        # master: sum, then gain + look-ahead limiter until within spec
        summed = work / "sum.wav"
        cmd = [x for k in STEMS for x in ("-i", str(stem_paths[k]))] + [
            "-filter_complex", "[0:a][1:a][2:a][3:a]amix=inputs=4:normalize=0:duration=longest[out]",
            "-map", "[out]", "-ar", str(SR), "-c:a", "pcm_f32le", str(summed)]
        ac.ffmpeg(*cmd)
        commands.append(["ffmpeg", *cmd])
        level = ac.loudness(summed)["integrated_lufs"]
        if level is None:
            raise ac.StudioError("the programme mix is silent")
        gain = master_target - level
        limit_db = tp_target - 0.8
        meas: dict[str, Any] = {}
        for _ in range(3):
            chain = f"volume={_f(gain)}dB,alimiter=limit={_f(ac.db_to_amp(limit_db))}:attack=5:release=50:level=false:latency=true"
            cmd = ["-i", str(summed), "-af", chain + f",atrim=end_sample={total_samples}", "-ar", str(SR), "-ac", "2",
                   "-c:a", "pcm_s24le", str(stem_paths["master"])]
            ac.ffmpeg(*cmd)
            meas = ac.loudness(stem_paths["master"])
            off = master_target - (meas["integrated_lufs"] or master_target)
            tp_over = (meas["true_peak_dbtp"] or -99) - tp_target
            if abs(off) <= 0.3 and tp_over <= 0:
                break
            gain += off
            if tp_over > 0:
                limit_db -= tp_over + 0.2
        commands.append(["ffmpeg", *cmd])

    stems = {}
    for k in STEMS:
        m = ac.loudness(stem_paths[k])
        stems[k] = {**m, "file": ac.rel(project_dir, stem_paths[k])}
    narr_over = None
    if stems["music"]["integrated_lufs"] is not None and stems["narration"]["integrated_lufs"] is not None:
        narr_over = round(stems["narration"]["integrated_lufs"] - stems["music"]["integrated_lufs"], 2)
    master_dur = ac.decoded_duration(stem_paths["master"])
    problems = []
    if meas["integrated_lufs"] is None or abs(meas["integrated_lufs"] - master_target) > LUFS_TOLERANCE:
        problems.append(f"master {meas['integrated_lufs']} LUFS, target {master_target} ±{LUFS_TOLERANCE}")
    if meas["true_peak_dbtp"] is not None and meas["true_peak_dbtp"] > tp_target + 0.05:
        problems.append(f"true peak {meas['true_peak_dbtp']} dBTP over {tp_target}")
    if narr_over is not None and narr_over < min_narr_over_music:
        problems.append(f"narration only {narr_over} LU over the music (want ≥ {min_narr_over_music})")
    if abs(master_dur - total) > 1.0 / timeline["fps"]:
        problems.append(f"master lasts {master_dur:.3f}s, timeline {total:.3f}s")
    report = {
        "measured_at": ac.now_iso(),
        "tool": "scripts/audio/mix.py (ffmpeg loudnorm analysis; true peak)",
        "inputs_hash": inputs_hash(project_dir, ["plans/timeline.json", "narration/narration.json", "sound/sound.json", "sound/music.json"], used_files),
        "targets": {"integrated_lufs": master_target, "true_peak_dbtp": tp_target, "lufs_tolerance": LUFS_TOLERANCE,
                    "min_narration_over_music_lu": min_narr_over_music},
        "master": {"integrated_lufs": meas["integrated_lufs"], "true_peak_dbtp": meas["true_peak_dbtp"], "lra": meas["lra"],
                   "file": ac.rel(project_dir, stem_paths["master"]), "duration_s": round(master_dur, 3)},
        "stems": stems,
        "narration_over_music_lu": narr_over,
        "pass": not problems,
        "problems": problems,
        "notes": "; ".join(notes) if notes else "",
    }
    if report["master"]["lra"] is None:
        del report["master"]["lra"]
    if record and not preview and sound is not None:
        _record(project_dir, sound, report, logger)
    return {"report": report, "commands": commands}


def _comparable(report: dict[str, Any] | None) -> str:
    if not report:
        return ""
    return json.dumps({k: v for k, v in report.items() if k != "measured_at"}, sort_keys=True)


def _record(project_dir: Path, sound: dict[str, Any], report: dict[str, Any], logger) -> None:
    if _comparable(sound.get("mix_report")) == _comparable(report):
        if logger:
            logger.info("mix measurements unchanged; sound.json left as is")
        return
    sound = dict(sound)
    sound["mix_report"] = report
    sound["meta"] = {**sound["meta"], "updated_at": ac.now_iso()}
    ac.write_doc(project_dir / "sound" / "sound.json", sound, "sound")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--preview", action="store_true", help="write to sound/stems/preview/ and record nothing")
    ap.add_argument("--no-record", action="store_true", help="do not write mix_report into sound/sound.json")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    try:
        project_dir = ac.resolve_project(args.project)
        result = mix(project_dir, args.preview, not args.no_record, get_logger(project_dir, args.verbose))
        r = result["report"]
        for k, v in r["stems"].items():
            print(f"{k:9} I={v['integrated_lufs']} LUFS  TP={v['true_peak_dbtp']} dBTP  ({v['file']})")
        m = r["master"]
        print(f"master    I={m['integrated_lufs']} LUFS  TP={m['true_peak_dbtp']} dBTP  LRA={m.get('lra')}  {m['duration_s']}s  ({m['file']})")
        print(f"narration over music: {r['narration_over_music_lu']} LU")
        print("PASS" if r["pass"] else "FAIL: " + "; ".join(r["problems"]))
        if r["notes"]:
            print("notes: " + r["notes"])
        return 0 if r["pass"] else 2
    except ac.StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
