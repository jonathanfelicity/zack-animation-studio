#!/usr/bin/env python3
"""Resumable per-scene render runner (lighting-rendering).

    uv run scripts/rendering/render_scene.py --project <slug|path> (--scene sNN | --all) \
        --kind preview|final [--preset NAME] [--frames a-b]

For each scene it opens scenes/<sNN>.blend in headless Blender, applies a preset from
config/render_presets.json and renders a PNG sequence into the contract folder
(render/preview/frames/<sNN>/ or render/frames/<sNN>/, NNNN.png scene-local) with overwrite off
and placeholders on. Running it again resumes: zero-byte placeholders and truncated or
wrong-size PNGs left by a crash are deleted first, and finished frames are skipped (Blender does
not overwrite them). If the .blend or the preset changed since the frames were rendered, the old
frames are stale and are removed before rendering (keep them with --keep-stale). Black frames
(>=99% of pixels below luma 12) count as invalid but are kept; --redo-black renders them again.

The manifest render/preview.json or render/render.json records status, frames_rendered,
missing/invalid frames, attempts, errors and measured seconds per frame.
Exit codes: 0 every requested scene done, 1 a scene is partial or failed (manifest written),
2 bad arguments or missing input.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))
sys.path.insert(0, str(HERE))

from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
from studio_core.log import event, get_logger  # noqa: E402
from studio_core.paths import CONFIG_DIR, StudioError, rel_to_root, resolve_project  # noqa: E402

import frames as fr  # noqa: E402

JOB_SCRIPT = HERE / "blender_render_job.py"
MANIFEST = {"preview": "render/preview.json", "final": "render/render.json"}
FRAMES_ROOT = {"preview": "render/preview/frames", "final": "render/frames"}
EXIT_OK, EXIT_PARTIAL, EXIT_INPUT = 0, 1, 2


class InputError(Exception):
    """Missing input or bad arguments (exit 2)."""


def studio_config() -> dict:
    return load_json(CONFIG_DIR / "studio.json")


def render_presets() -> dict:
    return load_json(CONFIG_DIR / "render_presets.json")


def blender_binary(cli_value: str | None) -> str:
    return cli_value or os.environ.get("STUDIO_BLENDER") or studio_config()["tools"]["blender"]


def ffmpeg_binary() -> str:
    return studio_config()["tools"].get("ffmpeg", "ffmpeg")


def project_slug(project_dir: Path) -> str:
    pj = project_dir / "project.json"
    if pj.exists():
        try:
            return load_json(pj)["slug"]
        except (StudioError, KeyError):
            pass
    return project_dir.name


def default_preset(project_dir: Path, kind: str) -> str:
    if kind == "final":
        style = project_dir / "design" / "style.json"
        if style.exists():
            try:
                return load_json(style).get("render_preset_final") or "eevee_final"
            except StudioError:
                pass
        return "eevee_final"
    return studio_config()["defaults"].get("render_preset", "eevee_preview")


def load_timeline(project_dir: Path) -> dict | None:
    path = project_dir / "plans" / "timeline.json"
    return load_json(path) if path.exists() else None


def timeline_frames(timeline: dict | None) -> dict[str, int]:
    if not timeline:
        return {}
    return {s["id"]: s["frame_end"] - s["frame_start"] + 1 for s in timeline["scenes"]}


def scene_ids(args, project_dir: Path, timeline: dict | None) -> list[str]:
    if args.scene:
        return [args.scene]
    if timeline:
        return [s["id"] for s in timeline["scenes"]]
    found = sorted(p.stem for p in (project_dir / "scenes").glob("s[0-9][0-9]*.blend"))
    if not found:
        raise InputError("no plans/timeline.json and no scenes/sNN.blend files to render")
    return found


def default_resolution(project_dir: Path) -> dict:
    cfg = studio_config()["defaults"]
    aspect = cfg.get("aspect", "vertical")
    pj = project_dir / "project.json"
    if pj.exists():
        try:
            aspect = load_json(pj).get("brief", {}).get("aspect", aspect)
        except StudioError:
            pass
    res = cfg["resolution"].get(aspect) or cfg["resolution"]["vertical"]
    return {"width": res["width"], "height": res["height"]}


def load_manifest(project_dir: Path, kind: str, slug: str, timeline: dict | None, preset_name: str, preset: dict, log=None) -> dict:
    path = project_dir / MANIFEST[kind]
    if path.exists():
        doc = load_json(path)
        # `studio.py stage start` scaffolds this file from templates/stages/render.json, which serves both
        # manifests: bring it to the contract (kind, frames folders, timeline scenes only).
        doc["kind"] = kind
        tl_ids = set(timeline_frames(timeline))
        if tl_ids:
            dropped = [s["scene_id"] for s in doc["scenes"] if s["scene_id"] not in tl_ids]
            if dropped and log:
                log.info(f"manifest: dropping scenes not in the timeline: {', '.join(dropped)}")
            doc["scenes"] = [s for s in doc["scenes"] if s["scene_id"] in tl_ids]
        for s in doc["scenes"]:
            want = f"{FRAMES_ROOT[kind]}/{s['scene_id']}"
            if s["frames_dir"] != want:
                if log:
                    log.info(f"manifest: {s['scene_id']} frames_dir {s['frames_dir']} → {want} (media contract)")
                s["frames_dir"] = want
    else:
        doc = {
            "meta": {
                "schema": "render", "version": 1, "project": slug, "created_by": "lighting-rendering",
                "created_at": now_iso(), "updated_at": now_iso(), "revision": 1,
            },
            "kind": kind,
            "preset": preset_name,
            "engine": preset["engine"],
            "device": "METAL",
            "resolution": default_resolution(project_dir),
            "resolution_percentage": int(preset["resolution_percentage"]),
            "fps": (timeline or {}).get("fps", studio_config()["defaults"].get("fps", 30)),
            "scenes": [],
        }
    known = {s["scene_id"] for s in doc["scenes"]}
    for sid, n in timeline_frames(timeline).items():  # the manifest lists every timeline scene
        if sid not in known:
            doc["scenes"].append(_new_scene(sid, n, kind))
            known.add(sid)
    return doc


def _new_scene(sid: str, n: int, kind: str) -> dict:
    return {
        "scene_id": sid, "status": "pending", "frames_expected": n, "frames_rendered": 0,
        "frames_dir": f"{FRAMES_ROOT[kind]}/{sid}", "attempts": 0, "errors": [],
    }


def scene_entry(doc: dict, sid: str, n: int, kind: str) -> dict:
    for s in doc["scenes"]:
        if s["scene_id"] == sid:
            return s
    entry = _new_scene(sid, n, kind)
    doc["scenes"].append(entry)
    doc["scenes"].sort(key=lambda s: s["scene_id"])
    return entry


def save_manifest(project_dir: Path, kind: str, doc: dict) -> None:
    doc["meta"]["updated_at"] = now_iso()
    doc["meta"]["revision"] = int(doc["meta"].get("revision", 1)) + 1
    write_json_atomic(project_dir / MANIFEST[kind], doc)


def write_job(job: dict) -> Path:
    fd, path = tempfile.mkstemp(prefix="render_job_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(job, fh)
    return Path(path)


def run_blender(blender: str, blend: Path, job: dict, log, on_line=None) -> tuple[int, dict, dict[int, float], list[str], float | None]:
    """Run one Blender job. Returns (exit code, info, frame seconds, errors, peak MB)."""
    job_path = write_job(job)
    cmd = [blender, "--background", "--factory-startup", str(blend), "--python-exit-code", "1",
           "--python", str(JOB_SCRIPT), "--", "--job", str(job_path)]
    info: dict = {}
    times: dict[int, float] = {}
    errors: list[str] = []
    tail: list[str] = []
    peak: float | None = None
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            tail = (tail + [line])[-40:]
            if line.startswith("STUDIO_INFO "):
                info = json.loads(line[len("STUDIO_INFO "):])
            elif line.startswith("STUDIO_FRAME_DONE "):
                _, frame, secs = line.split()
                times[int(frame)] = float(secs)
                if on_line:
                    on_line(int(frame), float(secs))
            elif line.startswith("STUDIO_ERROR "):
                errors.append(line[len("STUDIO_ERROR "):])
                log.error(line[len("STUDIO_ERROR "):])
        # wait4 gives this child's own resource usage: its peak resident memory is the render's peak.
        _, status, usage = os.wait4(proc.pid, 0)
        code = os.waitstatus_to_exitcode(status)
        proc.returncode = code
        peak = usage.ru_maxrss / (1024 * 1024 if sys.platform == "darwin" else 1024)
    except KeyboardInterrupt:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        errors.append("interrupted by the user")
        code = 130
    finally:
        job_path.unlink(missing_ok=True)
    if code not in (0, 3) and not errors:
        errors.append(f"Blender exited with code {code}; last output: " + " | ".join(tail[-6:]))
    return code, info, times, errors, peak


def remove_frames(frames_dir: Path, numbers, log, why: str) -> int:
    count = 0
    for f in sorted(set(numbers)):
        p = fr.frame_path(frames_dir, f)
        if p.exists():
            p.unlink()
            count += 1
    if count:
        log.info(f"removed {count} {why} frame(s): {fr.frame_ranges(numbers)}")
    return count


def build_status(project_dir: Path, sid: str) -> str | None:
    """The scene's status in scenes/build_report.json (ok, warnings, failed), or None if unrecorded."""
    report = project_dir / "scenes" / "build_report.json"
    if not report.is_file():
        return None
    try:
        scenes = json.loads(report.read_text(encoding="utf-8")).get("scenes", [])
    except (OSError, ValueError):
        return None
    return next((s.get("status") for s in scenes if s.get("scene_id") == sid), None)


def render_one(args, project_dir: Path, kind: str, sid: str, doc: dict, timeline: dict | None,
               preset_name: str, preset: dict, common: dict, log) -> str:
    """Render one scene; returns its final status. Raises InputError for missing input."""
    expected_n = timeline_frames(timeline).get(sid)
    blend = project_dir / "scenes" / f"{sid}.blend"
    if not blend.exists():
        raise InputError(f"{sid}: missing {blend.relative_to(project_dir)} (run the scene_build stage first)")
    built = build_status(project_dir, sid)
    if built == "failed":
        raise InputError(f"{sid}: scenes/build_report.json says the last build failed; fix and rebuild it "
                         f"(scenes/{sid}.failed.blend) before rendering")
    blender = blender_binary(args.blender)

    # 1. Inspect the .blend (frame range, camera, fps, base resolution) without rendering.
    probe_job = {"info_only": True, "preset": preset, "common": common,
                 "expected_frames": expected_n, "expected_fps": (timeline or {}).get("fps")}
    code, info, _, errors, _ = run_blender(blender, blend, probe_job, log)
    if expected_n is None and info:
        expected_n = info["frame_end"] - info["frame_start"] + 1 if info.get("frame_start") == 1 else None
    entry = scene_entry(doc, sid, expected_n or 0, kind)
    frames_dir = project_dir / entry["frames_dir"]
    if code != 0 or not info:
        entry.update(status="failed", attempts=entry.get("attempts", 0) + 1, errors=errors or [f"probe exited {code}"],
                     finished_at=now_iso())
        return "failed"
    if expected_n is None:
        raise InputError(f"{sid}: no timeline and the .blend frame range does not start at 1")
    entry["frames_expected"] = expected_n
    base_w, base_h = info["resolution"]
    out_w, out_h = fr.scaled_size(base_w, base_h, int(preset["resolution_percentage"]))
    doc["resolution"] = {"width": base_w, "height": base_h}

    # 2. Stale frames: the scene was rebuilt or the preset changed since they were rendered.
    blend_hash = sha256_file(blend)
    present = fr.numbered_frames(frames_dir)
    changed = []
    if entry.get("blend_sha256") and entry["blend_sha256"] != blend_hash:
        changed.append("the .blend changed")
    if entry.get("preset") and entry["preset"] != preset_name:
        changed.append(f"the preset changed ({entry['preset']} → {preset_name})")
    if present and changed and not args.keep_stale:
        remove_frames(frames_dir, present.keys(), log, "stale (" + ", ".join(changed) + ")")

    # 3. Resume: drop placeholders and broken frames left by a crash.
    first, last = (1, expected_n)
    if args.frames:
        first, last = fr.parse_frame_range(args.frames)
        if last > expected_n:
            raise InputError(f"{sid}: --frames {args.frames} is outside 1-{expected_n}")
    pre = fr.scan_frames(frames_dir, range(first, last + 1), out_w, out_h)
    remove_frames(frames_dir, pre.zero_byte, log, "zero-byte placeholder")
    remove_frames(frames_dir, pre.unreadable, log, "truncated/unreadable")
    remove_frames(frames_dir, pre.wrong_size, log, f"wrong-size (want {out_w}×{out_h})")
    if args.redo_black and pre.valid:
        fr.add_black(pre, frames_dir, ffmpeg=ffmpeg_binary())
        remove_frames(frames_dir, pre.black, log, "black")
    todo = len(pre.missing) + len(pre.zero_byte) + len(pre.unreadable) + len(pre.wrong_size) + len(pre.black)
    now = fr.scan_frames(frames_dir, range(1, expected_n + 1), out_w, out_h)
    entry.update(frames_rendered=len(now.valid), missing_frames=now.missing, invalid_frames=now.invalid)

    entry.update(preset=preset_name, blend_file=f"scenes/{sid}.blend", blend_sha256=blend_hash)
    if todo:
        entry.update(status="rendering", attempts=entry.get("attempts", 0) + 1, started_at=now_iso(), errors=[])
        entry.pop("finished_at", None)
    save_manifest(project_dir, kind, doc)
    log.info(f"{sid}: rendering {todo} of {last - first + 1} frame(s) [{first}-{last}] with {preset_name} "
             f"({preset['engine']}, {out_w}×{out_h}) → {entry['frames_dir']}")

    # 4. Render (Blender skips frames that already exist).
    times: dict[int, float] = {}
    peak = None
    wall = 0.0
    if todo:
        frames_dir.mkdir(parents=True, exist_ok=True)
        job = {"preset": preset, "common": common, "frames_dir": str(frames_dir.resolve()),
               "frames": [first, last], "expected_frames": expected_n, "expected_fps": (timeline or {}).get("fps")}
        t0 = time.perf_counter()
        done_count = [0]

        def progress(frame: int, secs: float) -> None:
            done_count[0] += 1
            if done_count[0] == 1 or done_count[0] % 25 == 0 or done_count[0] == todo:
                log.info(f"{sid}: frame {frame} in {secs:.2f} s ({done_count[0]}/{todo})")

        code, info2, times, errors, peak = run_blender(blender, blend, job, log, on_line=progress)
        wall = time.perf_counter() - t0
        info = info2 or info
        entry["errors"] = errors
    else:
        log.info(f"{sid}: every frame in range is already rendered")

    # 5. Verify the whole scene and record the result.
    post = fr.scan_frames(frames_dir, range(1, expected_n + 1), out_w, out_h)
    if not args.allow_black and post.valid:
        fr.add_black(post, frames_dir, ffmpeg=ffmpeg_binary())
    usable = post.usable
    entry["frames_rendered"] = len(usable)
    entry["missing_frames"] = post.missing
    entry["invalid_frames"] = post.invalid
    if post.black:
        entry["errors"].append(f"black frames (≥{fr.BLACK_AMOUNT}% pixels below luma {fr.BLACK_THRESHOLD}): "
                               f"{fr.frame_ranges(post.black)}; check lights/camera, or pass --allow-black")
    if times:
        entry["avg_frame_s"] = round(sum(times.values()) / len(times), 4)
    entry["render_time_s"] = round(float(entry.get("render_time_s", 0)) + wall, 3)
    if peak is not None:
        entry["peak_memory_mb"] = round(max(peak, float(entry.get("peak_memory_mb", 0))), 1)
    entry["finished_at"] = now_iso()
    if len(usable) == expected_n:
        entry["status"] = "done"
    elif usable:
        entry["status"] = "partial"
    else:
        entry["status"] = "failed"
    doc.update(engine=preset["engine"], preset=preset_name, resolution_percentage=int(preset["resolution_percentage"]),
               device=info.get("device", doc.get("device", "METAL")), blender_version=info.get("blender_version", doc.get("blender_version", "")))
    if not doc["blender_version"]:
        doc.pop("blender_version")
    others = {s.get("preset") for s in doc["scenes"] if s["scene_id"] != sid and s.get("frames_rendered") and s.get("preset")}
    if others - {preset_name}:
        log.warning(f"manifest mixes presets: {sorted(others | {preset_name})}; re-render scenes so they match before assembly")
    rest = fr.frame_ranges(sorted(set(post.missing) | set(post.invalid)))
    log.info(f"{sid}: {entry['status']} {len(usable)}/{expected_n} frames"
             + (f", {len(times)} rendered at {entry.get('avg_frame_s', 0):.2f} s/frame" if times else "")
             + (f"; to re-render: {rest}" if rest else ""))
    event(project_dir, "render_scene", render_kind=kind, scene=sid, status=entry["status"], preset=preset_name,
          frames_rendered=len(usable), frames_expected=expected_n, frames_this_run=len(times), wall_s=round(wall, 2))
    return entry["status"]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--project", required=True, help="project slug or path")
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--scene", help="scene id, e.g. s01")
    target.add_argument("--all", action="store_true", help="every scene in plans/timeline.json")
    p.add_argument("--kind", choices=("preview", "final"), required=True)
    p.add_argument("--preset", help="preset name in config/render_presets.json (default: studio preview preset, or style.json render_preset_final)")
    p.add_argument("--frames", help="scene-local frame range to render, a or a-b (default: whole scene)")
    p.add_argument("--keep-stale", action="store_true", help="keep frames rendered from an older .blend or another preset")
    p.add_argument("--allow-black", action="store_true", help="do not treat black frames as invalid")
    p.add_argument("--redo-black", action="store_true", help="delete black frames before rendering so they are rendered again")
    p.add_argument("--blender", help="Blender binary (default: config/studio.json tools.blender)")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT
    log = get_logger(project_dir, args.verbose)
    kind = args.kind
    presets = render_presets()
    preset_name = args.preset or default_preset(project_dir, kind)
    if preset_name not in presets["presets"]:
        log.error(f"unknown preset '{preset_name}' (have: {', '.join(presets['presets'])})")
        return EXIT_INPUT
    preset = presets["presets"][preset_name]
    try:
        timeline = load_timeline(project_dir)
        sids = scene_ids(args, project_dir, timeline)
        if timeline and args.scene and args.scene not in timeline_frames(timeline):
            raise InputError(f"scene {args.scene} is not in plans/timeline.json")
        if args.frames and not args.scene:
            raise InputError("--frames needs --scene")
        doc = load_manifest(project_dir, kind, project_slug(project_dir), timeline, preset_name, preset, log)
    except (InputError, StudioError, ValueError) as exc:
        log.error(str(exc))
        return EXIT_INPUT
    if not timeline:
        log.warning("no plans/timeline.json: frame counts come from each .blend's frame range")
    statuses: dict[str, str] = {}
    exit_code = EXIT_OK
    for sid in sids:
        try:
            statuses[sid] = render_one(args, project_dir, kind, sid, doc, timeline, preset_name, preset, presets["common"], log)
        except (InputError, ValueError) as exc:
            log.error(str(exc))
            statuses[sid] = "missing input"
            exit_code = EXIT_INPUT
        except KeyboardInterrupt:
            statuses[sid] = "interrupted"
            save_manifest(project_dir, kind, doc)
            log.error("interrupted; run the same command again to resume")
            return 130
        save_manifest(project_dir, kind, doc)
    if exit_code == EXIT_OK and any(s != "done" for s in statuses.values()):
        exit_code = EXIT_PARTIAL
    log.info("summary: " + ", ".join(f"{k} {v}" for k, v in statuses.items())
             + f" → {rel_to_root(project_dir / MANIFEST[kind])}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
