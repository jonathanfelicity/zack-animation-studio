#!/usr/bin/env python3
"""Assemble a production with FFmpeg.

    uv run scripts/editing/assemble.py --project <slug|path> [--delivery vertical_1080] [--preview]
        [--encoder libx264|videotoolbox] [--preview-dir DIR] [--dry-run] [--keep-work]

Steps (all commands are recorded in edit/edit.json, run from the project folder with relative paths):
  1. Preconditions: every timeline scene has a `done` render scene whose frames are complete
     (a missing or empty frame is a hard error naming the scene and range, never padded); the caption
     overlay manifest matches captions.json, the timeline and the delivery; programme audio exists.
  2. Per-scene clips: frames → render/clips/<sNN>.mov (ProRes 422 HQ, BT.709 tagged), or
     render/clips/preview/<sNN>.mov with --preview. Decoded frame count = timeline frames.
  3. Picture: cuts, plus length-preserving dissolves/xfades (cloned handle frames + xfade) and dips to
     Graphite (#1E2126). The programme length always equals timeline.total_frames.
  4. Caption overlay (edit/captions/overlay/NNNN.png, RGBA) composited in RGB, then BT.709 limited
     range, yuv420p, tagged.
  5. Programme audio: sound/stems/master.wav, or (if absent) the narration files placed by the
     timeline; padded/trimmed to the programme length; two-pass loudnorm to the edit.json targets.
  6. Export: H.264 High (libx264 by default), 30 fps CFR, AAC 48 kHz stereo, mov_text captions from
     edit/captions/<slug>.srt (also written as the sidecar), +faststart.
  7. Verify with ffprobe/ebur128 and write the measured values and status into edit/edit.json.

Final deliveries go to edit/<slug>_<delivery>.mp4. Previews (--preview: render/preview.json frames, low
resolution) go to output/previews/<slug>/<slug>_<delivery>_preview.mp4, with a copy at render/preview/<slug>_preview.mp4
for `studio.py qc --preview`. Nothing goes to output/final/.
Exit code 0 only when every check passes.
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "captions"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
from studio_core.paths import OUTPUT_DIR, ROOT, StudioError, resolve_project  # noqa: E402

GRAPHITE = "0x1E2126"
XFADE_TYPES = {"fade": "fade", "dissolve": "dissolve", "wipeleft": "wipeleft", "wiperight": "wiperight",
               "slideup": "slideup", "zoomin": "zoomin", "smoothleft": "smoothleft"}
STORYBOARD_TO_EDIT = {"cut": "cut", "match_cut": "cut", "smash_cut": "cut", "whip_pan": "cut", "zoom_through": "cut",
                      "morph": "cut", "none": "cut", "dissolve": "dissolve", "dip_to_black": "dip_to_black"}
DEFAULT_TRANSITION_S = {"dissolve": 0.4, "fade": 0.4, "dip_to_black": 0.5}
LANG3 = {"en": "eng", "de": "ger", "fr": "fre", "es": "spa", "it": "ita", "pt": "por", "nl": "dut", "sv": "swe",
         "da": "dan", "no": "nor", "fi": "fin", "pl": "pol", "ja": "jpn", "zh": "chi", "ko": "kor", "ar": "ara", "hi": "hin"}
TAGS = "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
FRAME_RE = re.compile(r"^(\d{4,})\.png$")
MANIFEST_REL = "edit/captions/overlay_manifest.json"


class AssembleError(StudioError):
    pass


# ----- pure helpers (unit-tested) -----------------------------------------------------------------------

def frame_ranges(nums: list[int]) -> str:
    """[3,4,5,9] → '0003–0005, 0009'."""
    nums = sorted(nums)
    out: list[str] = []
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(f"{nums[i]:04d}" if i == j else f"{nums[i]:04d}–{nums[j]:04d}")
        i = j + 1
    return ", ".join(out)


def scan_frames(frames_dir: Path, expected: int, global_start: int) -> tuple[int, list[str]]:
    """Return (start_number, errors). Frames are numbered 0001…N (scene-local, the contract) or, tolerated,
    frame_start…frame_end (global)."""
    if not frames_dir.is_dir():
        return 1, [f"frames folder {frames_dir} does not exist"]
    found: dict[int, Path] = {}
    for p in frames_dir.iterdir():
        m = FRAME_RE.match(p.name)
        if m:
            found[int(m.group(1))] = p
    if not found:
        return 1, [f"no NNNN.png frames in {frames_dir}"]
    start = 1
    if 1 not in found and global_start in found:
        start = global_start
    want = range(start, start + expected)
    errors = []
    missing = [n for n in want if n not in found]
    if missing:
        errors.append(f"missing frames {frame_ranges(missing)} ({len(missing)} of {expected})")
    empty = [n for n in want if n in found and found[n].stat().st_size == 0]
    if empty:
        errors.append(f"zero-byte frames {frame_ranges(empty)} (killed render? re-render them)")
    extra = sorted(n for n in found if n not in want)
    if extra:
        errors.append(f"frames outside the timeline range: {frame_ranges(extra)} (timeline expects {expected} frames)")
    return start, errors


@dataclass
class Transition:
    type: str              # cut | dip_to_black | an xfade transition name
    duration_s: float
    frames: int            # k: handle frames per side (xfade) or fade frames per side (dip); 0 for cut

    def as_doc(self) -> dict[str, Any]:
        return {"type": self.type, "duration_s": round(self.duration_s, 3)}


def make_transition(ttype: str, duration_s: float | None, fps: int) -> Transition:
    if ttype == "cut":
        return Transition("cut", 0.0, 0)
    if ttype != "dip_to_black" and ttype not in XFADE_TYPES:
        raise AssembleError(f"unsupported transition '{ttype}'")
    d = duration_s if duration_s and duration_s > 0 else DEFAULT_TRANSITION_S.get(ttype, 0.4)
    k = max(1, round(d * fps / 2))
    return Transition(ttype, 2 * k / fps, k)


def picture_graph(clip_frames: list[int], transitions: list[Transition], fps: int) -> tuple[list[str], str, int]:
    """Filter-graph pieces joining clip inputs [0:v]…[n-1:v]. transitions[i] is the transition INTO clip i
    (transitions[0] ignored). Returns (filters, output label, programme frames). Never shortens the programme."""
    n = len(clip_frames)
    filters: list[str] = []
    for i in range(n):
        tin = transitions[i] if i > 0 else Transition("cut", 0.0, 0)
        tout = transitions[i + 1] if i + 1 < n else Transition("cut", 0.0, 0)
        start_pad = tin.frames if tin.type in XFADE_TYPES else 0
        stop_pad = tout.frames if tout.type in XFADE_TYPES else 0
        chain = ["settb=AVTB", "setpts=PTS-STARTPTS"]
        if start_pad or stop_pad:
            chain.append(f"tpad=start_mode=clone:start={start_pad}:stop_mode=clone:stop={stop_pad}")
        if tin.type == "dip_to_black":
            chain.append(f"fade=t=in:st=0:d={tin.frames / fps:.6f}:color={GRAPHITE}")
        if tout.type == "dip_to_black":
            st = (start_pad + clip_frames[i] - tout.frames) / fps
            chain.append(f"fade=t=out:st={st:.6f}:d={tout.frames / fps:.6f}:color={GRAPHITE}")
        filters.append(f"[{i}:v]{','.join(chain)}[c{i}]")
    acc = "c0"
    cum = clip_frames[0]
    for i in range(1, n):
        t = transitions[i]
        out = f"j{i}"
        if t.type in XFADE_TYPES:
            offset = (cum - t.frames) / fps
            filters.append(f"[{acc}][c{i}]xfade=transition={XFADE_TYPES[t.type]}:duration={2 * t.frames / fps:.6f}:offset={offset:.6f}[{out}]")
        else:
            filters.append(f"[{acc}][c{i}]concat=n=2:v=1:a=0[{out}]")
        acc = out
        cum += clip_frames[i]
    return filters, acc, sum(clip_frames)


def parse_loudnorm(stderr: str) -> dict[str, Any]:
    start, end = stderr.rindex("{"), stderr.rindex("}") + 1
    return json.loads(stderr[start:end])


def parse_ebur128(stderr: str) -> dict[str, float]:
    tail = stderr[stderr.rindex("Summary:"):]
    out: dict[str, float] = {}
    for key, pat in (("integrated_lufs", r"I:\s+(-?[\d.]+|-inf)\s+LUFS"), ("lra", r"LRA:\s+(-?[\d.]+)\s+LU"), ("true_peak_dbtp", r"Peak:\s+(-?[\d.]+|-inf)\s+dBFS")):
        m = re.search(pat, tail)
        if m:
            out[key] = float(m.group(1)) if m.group(1) != "-inf" else float("-inf")
    return out


def mp4_top_atoms(path: Path) -> list[str]:
    atoms = []
    with path.open("rb") as fh:
        while True:
            head = fh.read(8)
            if len(head) < 8:
                break
            size = int.from_bytes(head[:4], "big")
            kind = head[4:8].decode("latin-1")
            atoms.append(kind)
            if size == 1:
                size = int.from_bytes(fh.read(8), "big")
                fh.seek(size - 16, 1)
            elif size == 0:
                break
            else:
                fh.seek(size - 8, 1)
    return atoms


# ----- runner -------------------------------------------------------------------------------------------------

@dataclass
class Runner:
    project_dir: Path
    ffmpeg: str
    ffprobe: str
    dry_run: bool = False
    commands: list[str] = field(default_factory=list)

    def ffmpeg_run(self, args: list[str], capture_info: bool = False) -> str:
        cmd = [self.ffmpeg, "-hide_banner", "-nostdin", "-y", *args]
        if not capture_info:
            cmd[1:1] = ["-v", "error"]
        self.commands.append(shlex.join(["ffmpeg", *cmd[1:]]))
        if self.dry_run:
            return ""
        proc = subprocess.run(cmd, cwd=self.project_dir, capture_output=True, text=True)
        if proc.returncode != 0:
            tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
            raise AssembleError(f"ffmpeg failed (exit {proc.returncode}):\n  {shlex.join(['ffmpeg', *cmd[1:]])}\n{tail}")
        return proc.stderr

    def probe(self, rel: str | Path) -> dict[str, Any]:
        proc = subprocess.run([self.ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(rel)],
                              cwd=self.project_dir, capture_output=True, text=True)
        if proc.returncode != 0:
            raise AssembleError(f"ffprobe failed on {rel}: {proc.stderr.strip()}")
        return json.loads(proc.stdout)

    def packets(self, rel: str | Path) -> int:
        proc = subprocess.run([self.ffprobe, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                               "stream=nb_read_packets", "-of", "csv=p=0", str(rel)], cwd=self.project_dir, capture_output=True, text=True)
        try:
            return int(proc.stdout.strip().split(",")[0])
        except ValueError:
            raise AssembleError(f"could not count frames in {rel}: {proc.stderr.strip()}") from None

    def loudness(self, rel: str | Path) -> dict[str, float]:
        proc = subprocess.run([self.ffmpeg, "-hide_banner", "-nostats", "-i", str(rel), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"],
                              cwd=self.project_dir, capture_output=True, text=True)
        if proc.returncode != 0 or "Summary:" not in proc.stderr:
            raise AssembleError(f"loudness measurement failed on {rel}")
        return parse_ebur128(proc.stderr)


# ----- planning ------------------------------------------------------------------------------------------

def _rel(path: Path, base: Path) -> str:
    return str(path.resolve().relative_to(base.resolve()))


def plan_transitions(timeline: dict, storyboard: dict | None, edit_doc: dict | None, fps: int, warnings: list[str]) -> list[Transition]:
    scenes = timeline["scenes"]
    trans: list[Transition] = [Transition("cut", 0.0, 0)]
    sb_out = {s["id"]: s.get("transition_out") for s in storyboard["scenes"]} if storyboard else {}
    edit_in = {c["scene_id"]: c.get("transition_in") for c in edit_doc.get("clips", [])} if edit_doc else {}
    for i in range(1, len(scenes)):
        prev, cur = scenes[i - 1], scenes[i]
        if storyboard and prev["id"] in sb_out and sb_out[prev["id"]]:
            src = sb_out[prev["id"]]
            ttype = STORYBOARD_TO_EDIT.get(src["type"], "cut")
            dur = src.get("duration_s")
        elif edit_in.get(cur["id"]):
            ttype, dur = edit_in[cur["id"]]["type"], edit_in[cur["id"]].get("duration_s")
        else:
            ttype, dur = "cut", 0.0
        t = make_transition(ttype, dur, fps)
        limit = prev.get("post_roll_s", 0) + cur.get("pre_roll_s", 0)
        if t.type != "cut" and t.duration_s > limit + 1e-6:
            warnings.append(f"{prev['id']}→{cur['id']}: {t.type} of {t.duration_s:.2f} s is longer than post-roll + pre-roll ({limit:.2f} s), so a blend may sit under narration")
        trans.append(t)
    return trans


def default_edit_doc(slug: str, project: dict) -> dict[str, Any]:
    doc = load_json(ROOT / "templates" / "stages" / "edit.json")
    doc["meta"].update({"project": slug, "created_at": now_iso(), "updated_at": now_iso(), "revision": 0})
    doc["outputs"] = []
    doc["clips"] = []
    doc["audio"]["narration"] = []
    doc["captions"]["srt_file"] = f"edit/captions/{slug}.srt"
    doc["captions"]["enabled"] = bool(project.get("settings", {}).get("captions", True))
    doc["ffmpeg_commands"] = []
    return doc


def ensure_output(edit_doc: dict, slug: str, delivery: str, dspec: dict, fps: int) -> dict[str, Any]:
    for out in edit_doc["outputs"]:
        if out["name"] == delivery:
            return out
    out = {"name": delivery, "file": f"edit/{slug}_{delivery}.mp4", "aspect": dspec["aspect"],
           "resolution": {"width": dspec["width"], "height": dspec["height"]}, "fps": fps,
           "video_codec": "libx264", "audio_codec": "aac", "crf": 18, "status": "pending"}
    edit_doc["outputs"].append(out)
    return out


# ----- main assembly -------------------------------------------------------------------------------------

def assemble(project_arg: str, delivery: str | None = None, preview: bool = False, encoder: str = "libx264",
             preview_dir: Path | None = None, dry_run: bool = False, keep_work: bool = False, quiet: bool = False) -> dict[str, Any]:
    t_start = time.time()
    project_dir = resolve_project(project_arg)
    project = load_json(project_dir / "project.json")
    slug = project["slug"]
    timeline = load_json(project_dir / "plans" / "timeline.json")
    fps = int(timeline["fps"])
    total_frames = int(timeline["total_frames"])
    total_s = total_frames / fps
    studio = load_json(ROOT / "config" / "studio.json")
    presets = load_json(ROOT / "config" / "render_presets.json")
    audio_cfg = load_json(ROOT / "config" / "audio.json")
    edit_path = project_dir / "edit" / "edit.json"
    edit_doc = load_json(edit_path) if edit_path.is_file() else default_edit_doc(slug, project)
    storyboard_path = project_dir / "storyboard" / "storyboard.json"
    storyboard = load_json(storyboard_path) if storyboard_path.is_file() else None

    if delivery is None:
        delivery = edit_doc["outputs"][0]["name"] if edit_doc.get("outputs") else f"{project.get('brief', {}).get('aspect', 'vertical')}_1080"
    if delivery not in presets["deliveries"]:
        raise AssembleError(f"unknown delivery '{delivery}' (config/render_presets.json → deliveries)")
    dspec = presets["deliveries"][delivery]
    out_entry = ensure_output(edit_doc, slug, delivery, dspec, fps)

    errors: list[str] = []
    warnings: list[str] = []
    runner = Runner(project_dir, studio["tools"]["ffmpeg"], studio["tools"]["ffprobe"], dry_run)

    # 1. preconditions: render manifest and frames
    render_rel = "render/preview.json" if preview else "render/render.json"
    render_doc = load_json(project_dir / render_rel)
    by_scene = {s["scene_id"]: s for s in render_doc["scenes"]}
    scene_frames: list[int] = []
    starts: list[int] = []
    frame_res: tuple[int, int] | None = None
    for sc in timeline["scenes"]:
        n = sc["frame_end"] - sc["frame_start"] + 1
        scene_frames.append(n)
        rs = by_scene.get(sc["id"])
        if rs is None:
            errors.append(f"{sc['id']}: not in {render_rel}")
            starts.append(1)
            continue
        if rs["status"] != "done":
            errors.append(f"{sc['id']}: {render_rel} status is '{rs['status']}', not 'done' (render it with the render runner first)")
        start, ferrs = scan_frames(project_dir / rs["frames_dir"], n, sc["frame_start"])
        starts.append(start)
        errors += [f"{sc['id']}: {e} in {rs['frames_dir']}" for e in ferrs]
        if not ferrs and frame_res is None:
            st = runner.probe(Path(rs["frames_dir"]) / f"{start:04d}.png")["streams"][0]
            frame_res = (int(st["width"]), int(st["height"]))
    if frame_res is None and not errors:
        errors.append("no readable frames")
    if frame_res:
        for sc, start in zip(timeline["scenes"], starts):
            rs = by_scene.get(sc["id"])
            if rs is None:
                continue
            first = project_dir / rs["frames_dir"] / f"{start:04d}.png"
            if first.is_file() and first.stat().st_size:
                st = runner.probe(Path(rs["frames_dir"]) / f"{start:04d}.png")["streams"][0]
                if (int(st["width"]), int(st["height"])) != frame_res:
                    errors.append(f"{sc['id']}: frames are {st['width']}x{st['height']}, other scenes are {frame_res[0]}x{frame_res[1]}")
        if not preview and frame_res != (dspec["width"], dspec["height"]):
            errors.append(f"final frames are {frame_res[0]}x{frame_res[1]}, delivery {delivery} needs {dspec['width']}x{dspec['height']} (render at 100%)")
    if frame_res and (frame_res[0] % 2 or frame_res[1] % 2):
        errors.append(f"frame size {frame_res[0]}x{frame_res[1]} is odd; yuv420p needs even dimensions")

    # captions
    caps_cfg = edit_doc["captions"]
    captions_enabled = bool(caps_cfg.get("enabled", True)) and bool(project.get("settings", {}).get("captions", True))
    burn_in = captions_enabled and caps_cfg.get("burn_in", True)
    captions_doc = None
    overlay_rel = None
    srt_rel = caps_cfg.get("srt_file") or f"edit/captions/{slug}.srt"
    if captions_enabled:
        cpath = project_dir / "edit" / "captions.json"
        if not cpath.is_file():
            errors.append("captions are enabled but edit/captions.json is missing (run scripts/captions/build_captions.py)")
        else:
            captions_doc = load_json(cpath)
            if captions_doc.get("timeline_hash") and captions_doc["timeline_hash"] != sha256_file(project_dir / "plans" / "timeline.json"):
                errors.append("edit/captions.json is stale: the timeline changed after captions were timed (rebuild captions)")
            if burn_in:
                mpath = project_dir / MANIFEST_REL
                if not mpath.is_file():
                    errors.append("caption overlay missing: run scripts/captions/render_overlay.py --project <slug>")
                else:
                    man = load_json(mpath)
                    if man["captions_sha256"] != sha256_file(cpath):
                        errors.append("caption overlay is stale: captions.json changed (re-run render_overlay.py)")
                    if man["timeline_sha256"] != sha256_file(project_dir / "plans" / "timeline.json"):
                        errors.append("caption overlay is stale: timeline.json changed (re-run render_overlay.py)")
                    if man["delivery"] != delivery:
                        errors.append(f"caption overlay was rendered for {man['delivery']}, not {delivery} (render_overlay.py --delivery {delivery})")
                    if man["total_frames"] != total_frames:
                        errors.append(f"caption overlay has {man['total_frames']} frames, timeline has {total_frames}")
                    overlay_rel = man["overlay_dir"]
                    _, oerrs = scan_frames(project_dir / overlay_rel, total_frames, 1)
                    errors += [f"caption overlay: {e}" for e in oerrs]

    # audio
    master_rel = edit_doc["audio"].get("mix_file") or "sound/stems/master.wav"
    narration_files = [sc["audio"]["file"] for sc in timeline["scenes"]]
    if (project_dir / master_rel).is_file():
        programme_source = "master_mix"
    else:
        programme_source = "narration_only"
        missing_vo = [f for f in narration_files if not (project_dir / f).is_file()]
        if missing_vo:
            errors.append(f"no programme audio: {master_rel} is missing and narration files are missing: {', '.join(missing_vo)}")

    if errors:
        raise AssembleError("cannot assemble:\n  " + "\n  ".join(errors))

    transitions = plan_transitions(timeline, storyboard, edit_doc, fps, warnings)
    work = project_dir / "edit" / "work"
    if not dry_run:
        work.mkdir(parents=True, exist_ok=True)
    work_rel = "edit/work"

    # 2. per-scene clips
    clip_dir_rel = "render/clips/preview" if preview else "render/clips"
    if not dry_run:
        (project_dir / clip_dir_rel).mkdir(parents=True, exist_ok=True)
    clip_files: list[str] = []
    for sc, n, start in zip(timeline["scenes"], scene_frames, starts):
        rs = by_scene[sc["id"]]
        clip_rel = f"{clip_dir_rel}/{sc['id']}.mov"
        runner.ffmpeg_run(["-framerate", str(fps), "-start_number", str(start), "-i", f"{rs['frames_dir']}/%04d.png",
                           "-frames:v", str(n), "-vf", f"scale=out_color_matrix=bt709:out_range=tv,format=yuv422p10le,{TAGS}",
                           "-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0", "-r", str(fps), clip_rel])
        if not dry_run:
            got = runner.packets(clip_rel)
            if got != n:
                raise AssembleError(f"{sc['id']}: clip {clip_rel} has {got} frames, timeline expects {n}")
        clip_files.append(clip_rel)

    # 3+4. picture with captions
    out_w, out_h = (frame_res if preview else (dspec["width"], dspec["height"]))  # type: ignore[misc]
    filters, label, prog_frames = picture_graph(scene_frames, transitions, fps)
    if prog_frames != total_frames:
        raise AssembleError(f"clips add up to {prog_frames} frames, timeline total is {total_frames}")
    inputs: list[str] = []
    for c in clip_files:
        inputs += ["-i", c]
    if burn_in and overlay_rel:
        inputs += ["-framerate", str(fps), "-start_number", "1", "-i", f"{overlay_rel}/%04d.png"]
        oi = len(clip_files)
        ov_chain = f"[{oi}:v]format=rgba"
        man = load_json(project_dir / MANIFEST_REL)
        if tuple(man["resolution"]) != (out_w, out_h):
            ov_chain += f",scale={out_w}:{out_h}:flags=lanczos"
        filters.append(ov_chain + "[ov]")
        filters.append(f"[{label}]scale=in_color_matrix=bt709:in_range=tv,format=gbrp[pic]")
        filters.append("[pic][ov]overlay=0:0:format=gbrp:eof_action=pass[comp]")
        filters.append(f"[comp]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,{TAGS}[v]")
    else:
        filters.append(f"[{label}]scale=in_color_matrix=bt709:in_range=tv:out_color_matrix=bt709:out_range=tv,format=yuv420p,{TAGS}[v]")
    if encoder == "videotoolbox":
        venc = ["-c:v", "h264_videotoolbox", "-q:v", "60" if preview else "70", "-profile:v", "high", "-allow_sw", "0"]
        video_codec = "h264_videotoolbox"
    elif preview:
        venc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-profile:v", "high"]
        video_codec = "libx264"
    else:
        venc = ["-c:v", "libx264", "-preset", "slow", "-crf", str(out_entry.get("crf", 18)), "-profile:v", "high", "-level:v", "4.2" if out_h * out_w <= 1920 * 1088 else "5.1"]
        video_codec = "libx264"
    picture_rel = f"{work_rel}/picture.mp4"
    runner.ffmpeg_run([*inputs, "-filter_complex", ";".join(filters), "-map", "[v]", "-frames:v", str(total_frames),
                       *venc, "-g", str(2 * fps), "-bf", "2", "-r", str(fps), "-fps_mode", "cfr", "-an", picture_rel])

    # 5. programme audio
    loud = {**{"target_lufs": audio_cfg["master"]["target_lufs"], "true_peak_dbtp": audio_cfg["master"]["true_peak_dbtp"],
               "lra": audio_cfg["master"]["lra"], "two_pass": True}, **edit_doc["audio"].get("loudnorm", {})}
    raw_rel = f"{work_rel}/programme_raw.wav"
    if programme_source == "master_mix":
        runner.ffmpeg_run(["-i", master_rel, "-af", f"aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={total_s:.6f}",
                           "-t", f"{total_s:.6f}", "-c:a", "pcm_s24le", raw_rel])
    else:
        ain: list[str] = []
        parts = []
        for i, sc in enumerate(timeline["scenes"]):
            ain += ["-i", sc["audio"]["file"]]
            delay_ms = round(((sc["frame_start"] - 1) / fps + sc["audio"]["offset_s"]) * 1000)
            parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={delay_ms}:all=1[a{i}]")
        n = len(timeline["scenes"])
        mix = "".join(f"[a{i}]" for i in range(n)) + (f"amix=inputs={n}:normalize=0:dropout_transition=0" if n > 1 else "anull")
        parts.append(f"{mix},apad=whole_dur={total_s:.6f}[aout]")
        runner.ffmpeg_run([*ain, "-filter_complex", ";".join(parts), "-map", "[aout]", "-t", f"{total_s:.6f}", "-c:a", "pcm_s24le", raw_rel])

    norm_rel = f"{work_rel}/programme.wav"
    lang = LANG3.get(project.get("brief", {}).get("language", "en")[:2], "und")
    if captions_enabled and captions_doc is not None and not dry_run:
        from build_captions import to_srt  # noqa: E402  (scripts/captions)
        (project_dir / srt_rel).parent.mkdir(parents=True, exist_ok=True)
        (project_dir / srt_rel).write_text(to_srt(captions_doc["chunks"]), encoding="utf-8", newline="\n")

    if preview:
        dest_dir = (preview_dir or OUTPUT_DIR / "previews" / slug)
        final_rel = f"{work_rel}/{slug}_{delivery}_preview.mp4"
    else:
        final_rel = out_entry["file"]
    abitrate = "128k" if preview else "192k"
    tp_target = float(loud["true_peak_dbtp"])
    measured: dict[str, Any] = {}
    problems: list[str] = []
    for attempt in range(2):
        info = runner.ffmpeg_run(["-nostats", "-i", raw_rel, "-af", f"loudnorm=I={loud['target_lufs']}:TP={tp_target}:LRA={loud['lra']}:print_format=json",
                                  "-f", "null", "-"], capture_info=True)
        if dry_run:
            m = {"input_i": "<I>", "input_tp": "<TP>", "input_lra": "<LRA>", "input_thresh": "<TH>", "target_offset": "<OFF>"}
        else:
            m = parse_loudnorm(info)
            if m["input_i"] in ("-inf", "inf") or float(m["input_i"]) < -70:
                raise AssembleError(f"programme audio is silent ({programme_source}: input_i {m['input_i']} LUFS)")
        info2 = runner.ffmpeg_run(["-nostats", "-i", raw_rel, "-af",
                                   f"loudnorm=I={loud['target_lufs']}:TP={tp_target}:LRA={loud['lra']}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
                                   f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=json",
                                   "-ar", "48000", "-c:a", "pcm_s24le", norm_rel], capture_info=True)
        if not dry_run and parse_loudnorm(info2).get("normalization_type") != "linear":
            warnings.append("loudnorm fell back to dynamic normalisation (peaks too hot for a linear gain): check the mix")
        # 6. mux
        mux = ["-i", picture_rel, "-i", norm_rel]
        maps = ["-map", "0:v:0", "-map", "1:a:0"]
        sub_args: list[str] = []
        if captions_enabled and captions_doc is not None:
            mux += ["-i", srt_rel]
            maps += ["-map", "2:s:0"]
            sub_args = ["-c:s", "mov_text", "-metadata:s:s:0", f"language={lang}"]
        runner.ffmpeg_run([*mux, *maps, "-c:v", "copy", "-c:a", "aac", "-b:a", abitrate, "-ar", "48000", "-ac", "2", *sub_args,
                           "-metadata:s:a:0", f"language={lang}", "-movflags", "+faststart", final_rel])
        if dry_run:
            break
        measured = runner.loudness(final_rel)
        overshoot = measured.get("true_peak_dbtp", -99) - float(loud["true_peak_dbtp"])
        if overshoot > 0 and attempt == 0:
            tp_target = round(float(loud["true_peak_dbtp"]) - overshoot - 0.3, 2)
            warnings.append(f"true peak {measured['true_peak_dbtp']} dBTP after AAC encoding; re-normalised with TP target {tp_target}")
            continue
        break

    result: dict[str, Any] = {"delivery": delivery, "preview": preview, "file": final_rel, "warnings": warnings, "commands": runner.commands}
    if dry_run:
        return result

    # 7. verify
    probe = runner.probe(final_rel)
    streams = probe["streams"]
    v = next((s for s in streams if s["codec_type"] == "video"), None)
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    s_ = next((s for s in streams if s["codec_type"] == "subtitle"), None)
    tol = 1.0 / fps + 1e-3
    if v is None:
        problems.append("no video stream")
    else:
        checks = [
            ("codec", v.get("codec_name"), "h264"), ("profile", v.get("profile"), "High"),
            ("resolution", f"{v.get('width')}x{v.get('height')}", f"{out_w}x{out_h}"), ("pix_fmt", v.get("pix_fmt"), "yuv420p"),
            ("r_frame_rate", v.get("r_frame_rate"), f"{fps}/1"), ("avg_frame_rate", v.get("avg_frame_rate"), f"{fps}/1"),
            ("color_range", v.get("color_range"), "tv"), ("color_space", v.get("color_space"), "bt709"),
            ("color_transfer", v.get("color_transfer"), "bt709"), ("color_primaries", v.get("color_primaries"), "bt709"),
        ]
        for name, got, want in checks:
            if got != want:
                problems.append(f"video {name} is {got}, expected {want}")
        if v.get("sample_aspect_ratio") not in (None, "1:1", "0:1"):
            problems.append(f"sample aspect ratio is {v.get('sample_aspect_ratio')}, expected 1:1")
        frames = int(v.get("nb_frames") or runner.packets(final_rel))
        if frames != total_frames:
            problems.append(f"video has {frames} frames, timeline has {total_frames}")
        measured["frames"] = frames
        vdur = float(v.get("duration", 0))
        if abs(vdur - total_s) > tol:
            problems.append(f"video lasts {vdur:.3f} s, timeline {total_s:.3f} s")
    if a is None:
        problems.append("no audio stream")
    else:
        if a.get("codec_name") != "aac" or int(a.get("sample_rate", 0)) != 48000 or int(a.get("channels", 0)) != 2:
            problems.append(f"audio is {a.get('codec_name')} {a.get('sample_rate')} Hz {a.get('channels')} ch, expected aac 48000 Hz 2 ch")
        if v is not None and abs(float(a.get("duration", 0)) - float(v.get("duration", 0))) > tol:
            problems.append(f"A/V length differs by {abs(float(a.get('duration', 0)) - float(v.get('duration', 0))):.3f} s (> 1 frame)")
    if captions_enabled and captions_doc is not None and (s_ is None or s_.get("codec_name") != "mov_text"):
        problems.append("mov_text caption track missing")
    duration = float(probe["format"]["duration"])
    if abs(duration - total_s) > tol:
        problems.append(f"container lasts {duration:.3f} s, timeline {total_s:.3f} s (±1 frame)")
    atoms = mp4_top_atoms(project_dir / final_rel)
    if "moov" not in atoms or "mdat" not in atoms or atoms.index("moov") > atoms.index("mdat"):
        problems.append(f"not faststart: top-level atoms {atoms}")
    il, tp = measured.get("integrated_lufs"), measured.get("true_peak_dbtp")
    if il is None or abs(il - float(loud["target_lufs"])) > 1.0:
        problems.append(f"integrated loudness {il} LUFS, target {loud['target_lufs']} ± 1")
    if tp is None or tp > float(loud["true_peak_dbtp"]) + 1e-9:
        problems.append(f"true peak {tp} dBTP above {loud['true_peak_dbtp']}")
    measured["duration_s"] = round(duration, 3)
    measured["size_bytes"] = (project_dir / final_rel).stat().st_size
    status = "failed" if problems else "done"

    # write deliverable location for previews
    if preview:
        # The project copy at render/preview/<slug>_preview.mp4 is what `studio.py qc --preview` measures;
        # the copy under output/previews/<slug>/ is the one the user watches.
        qc_copy = project_dir / "render" / "preview" / f"{slug}_preview.mp4"
        qc_copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project_dir / final_rel, qc_copy)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{slug}_{delivery}_preview.mp4"
        shutil.move(str(project_dir / final_rel), dest)
        try:
            preview_file = str(dest.resolve().relative_to(ROOT.resolve()))
        except ValueError:
            preview_file = dest.name
        result["file"] = preview_file

    # 8. edit.json
    edit_doc["meta"]["updated_at"] = now_iso()
    edit_doc["meta"]["revision"] = int(edit_doc["meta"].get("revision", 0)) + 1
    edit_doc["meta"]["created_by"] = "video-editor"
    edit_doc["meta"]["project"] = slug
    clips_doc = [{"scene_id": sc["id"], "file": clip, "in_s": 0, "out_s": round(n / fps, 6),
                  **({"transition_in": t.as_doc()} if i > 0 else {})}
                 for i, (sc, n, t, clip) in enumerate(zip(timeline["scenes"], scene_frames, transitions, clip_files))]
    if not preview or [c["scene_id"] for c in edit_doc.get("clips", [])] != [sc["id"] for sc in timeline["scenes"]]:
        edit_doc["clips"] = clips_doc  # a preview only fills clips when the edit has none for this timeline yet
    edit_doc["audio"]["narration"] = narration_files
    edit_doc["audio"]["programme_source"] = programme_source
    if programme_source == "master_mix":
        edit_doc["audio"]["mix_file"] = master_rel
    else:
        edit_doc["audio"].pop("mix_file", None)
    if (project_dir / "sound" / "sound.json").is_file():
        edit_doc["audio"]["sound_timeline"] = "sound/sound.json"
    edit_doc["audio"]["loudnorm"] = {"target_lufs": float(loud["target_lufs"]), "true_peak_dbtp": float(loud["true_peak_dbtp"]),
                                     "lra": float(loud["lra"]), "two_pass": True}
    caps = edit_doc["captions"]
    caps["enabled"] = captions_enabled
    if captions_enabled and captions_doc is not None:
        caps["srt_file"] = srt_rel
        caps["burn_in"] = bool(burn_in)
        caps["method"] = "blender_overlay" if burn_in else "soft_subtitle_track"
        caps["source"] = captions_doc["source"]
    run_measured = {k: v_ for k, v_ in measured.items() if k in ("duration_s", "size_bytes", "integrated_lufs", "true_peak_dbtp", "frames")}
    if preview:
        entry = {"name": delivery, "file": result["file"], "resolution": {"width": out_w, "height": out_h}, "fps": fps,
                 "video_codec": video_codec, "status": status, "created_at": now_iso(), "measured": run_measured,
                 "ffmpeg_commands": runner.commands}
        edit_doc["previews"] = [p for p in edit_doc.get("previews", []) if p["name"] != delivery] + [entry]
    else:
        out_entry.update({"video_codec": video_codec, "audio_codec": "aac", "status": status, "measured": run_measured})
        edit_doc["ffmpeg_commands"] = runner.commands
    notes = [n for n in [edit_doc["meta"].get("notes")] if n and "Illustrative example" not in n]
    if programme_source == "narration_only":
        notes.append("Programme audio is narration only: sound/stems/master.wav did not exist at assembly.")
    if notes:
        edit_doc["meta"]["notes"] = " ".join(dict.fromkeys(notes))
    else:
        edit_doc["meta"].pop("notes", None)
    verrs = schemas.validate(edit_doc, "edit")
    if verrs:
        raise AssembleError("edit.json would be invalid:\n  " + "\n  ".join(verrs))
    write_json_atomic(edit_path, edit_doc)
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    result.update({"status": status, "problems": problems, "measured": run_measured, "programme_source": programme_source,
                   "seconds": round(time.time() - t_start, 1), "resolution": [out_w, out_h]})
    if not quiet:
        print(f"{'preview' if preview else delivery}: {result['file']} — {status}; {run_measured.get('frames')} frames, "
              f"{run_measured.get('duration_s')} s, {run_measured.get('integrated_lufs')} LUFS, {run_measured.get('true_peak_dbtp')} dBTP, "
              f"audio {programme_source}, {result['seconds']} s")
        for w in warnings:
            print(f"warning: {w}")
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project_pos", nargs="?", metavar="project", help="slug under projects/ or a path (same as --project)")
    parser.add_argument("--project", help="slug under projects/ or a path to a project folder")
    parser.add_argument("--delivery", help="delivery name from config/render_presets.json (default: first edit.json output)")
    parser.add_argument("--preview", action="store_true", help="assemble the low-res preview from render/preview.json frames")
    parser.add_argument("--encoder", choices=["libx264", "videotoolbox"], default="libx264", help="H.264 encoder (default libx264)")
    parser.add_argument("--preview-dir", type=Path, help="where previews go (default output/previews/<slug>/)")
    parser.add_argument("--dry-run", action="store_true", help="check preconditions and print the ffmpeg commands; run nothing")
    parser.add_argument("--keep-work", action="store_true", help="keep edit/work/ intermediates")
    args = parser.parse_args(argv)
    project_arg = args.project or args.project_pos
    if not project_arg:
        parser.error("--project is required")
    try:
        result = assemble(project_arg, args.delivery, args.preview, args.encoder, args.preview_dir, args.dry_run, args.keep_work)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.dry_run:
        for c in result["commands"]:
            print(c)
        for w in result["warnings"]:
            print(f"warning: {w}")
        return 0
    return 0 if result["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
