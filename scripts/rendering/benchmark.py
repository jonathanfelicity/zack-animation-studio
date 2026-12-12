#!/usr/bin/env python3
"""Measure seconds per frame for each render preset on this machine (lighting-rendering).

    uv run scripts/rendering/benchmark.py [--blend scenes/s01.blend] [--presets eevee_preview,eevee_final] \
        [--frames 5] [--write-config] [--json]

Without --blend it builds the synthetic "bench" scene (scripts/rendering/bench_scene.py: displaced
procedural ground, 40 instanced rocks, a character-sized capsule, sun + rim light, sky world,
AgX - Punchy) at 1080x1920. Each preset renders frames 1..N into a temporary folder through the
same Blender job as render_scene.py. The first frame includes shader compilation and scene sync,
so it is reported separately from the steady per-frame time.
--write-config stores the result under presets.<name>.measured in config/render_presets.json.
Re-run it on a real scene (--blend projects/<slug>/scenes/sNN.blend) before trusting an estimate
for a production.
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))
sys.path.insert(0, str(HERE))

from studio_core.jsonio import load_json, write_json_atomic  # noqa: E402
from studio_core.log import get_logger  # noqa: E402
from studio_core.paths import CONFIG_DIR  # noqa: E402

import render_scene as rs  # noqa: E402

PRESETS_PATH = CONFIG_DIR / "render_presets.json"


def machine_label() -> str:
    cpu = platform.machine()
    if sys.platform == "darwin":
        try:
            cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip() or cpu
        except OSError:
            pass
        return f"{cpu}, macOS {platform.mac_ver()[0]}"
    return f"{cpu}, {platform.platform()}"


def build_bench_blend(blender: str, out: Path) -> None:
    cmd = [blender, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(HERE / "bench_scene.py"),
           "--", "--out", str(out), "--frames", "24", "--kind", "bench", "--size", "1080x1920"]
    subprocess.run(cmd, check=True, capture_output=True)


def measure(blender: str, blend: Path, name: str, preset: dict, common: dict, frames: int, log) -> dict:
    out_dir = Path(tempfile.mkdtemp(prefix=f"bench_{name}_"))
    try:
        common = json.loads(json.dumps(common))
        common["use_overwrite"] = True  # fresh folder every time; never resume in a benchmark
        job = {"preset": preset, "common": common, "frames_dir": str(out_dir), "frames": [1, frames]}
        t0 = time.perf_counter()
        code, info, times, errors, peak = rs.run_blender(blender, blend, job, log)
        wall = time.perf_counter() - t0
        if code != 0 or len(times) != frames:
            return {"preset": name, "ok": False, "errors": errors or [f"exit {code}, {len(times)}/{frames} frames"]}
        ordered = [times[f] for f in sorted(times)]
        steady = ordered[1:] or ordered
        return {
            "preset": name, "ok": True, "engine": preset["engine"], "device": info.get("device"),
            "output": "{}x{}".format(*rs.fr.scaled_size(*info["resolution"], int(preset["resolution_percentage"]))),
            "frames": frames, "first_frame_s": round(ordered[0], 3),
            "steady_s_per_frame": round(statistics.mean(steady), 3),
            "process_wall_s": round(wall, 2), "peak_memory_mb": round(peak, 0) if peak else None,
        }
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--blend", help="scene to benchmark (default: synthetic bench scene)")
    p.add_argument("--presets", help="comma-separated preset names (default: all)")
    p.add_argument("--frames", type=int, default=5, help="frames per preset (default 5; >=2)")
    p.add_argument("--write-config", action="store_true", help="store results in config/render_presets.json")
    p.add_argument("--json", action="store_true")
    p.add_argument("--blender")
    args = p.parse_args(argv)
    log = get_logger(None)
    cfg = load_json(PRESETS_PATH)
    names = args.presets.split(",") if args.presets else list(cfg["presets"])
    unknown = [n for n in names if n not in cfg["presets"]]
    if unknown or args.frames < 2:
        print(f"error: unknown presets {unknown}" if unknown else "error: --frames must be >= 2", file=sys.stderr)
        return 2
    blender = rs.blender_binary(args.blender)
    tmp = Path(tempfile.mkdtemp(prefix="bench_scene_"))
    try:
        if args.blend:
            blend, scene_label = Path(args.blend).resolve(), str(args.blend)
        else:
            blend, scene_label = tmp / "bench.blend", "synthetic bench scene (scripts/rendering/bench_scene.py --kind bench, 1080x1920)"
            build_bench_blend(blender, blend)
        results = []
        for name in names:
            log.info(f"benchmarking {name} ({args.frames} frames)…")
            res = measure(blender, blend, name, cfg["presets"][name], cfg["common"], args.frames, log)
            results.append(res)
            if res["ok"]:
                log.info(f"{name}: first frame {res['first_frame_s']} s, then {res['steady_s_per_frame']} s/frame "
                         f"at {res['output']} ({res['device']}), peak {res['peak_memory_mb']} MB")
            else:
                log.error(f"{name}: failed: {res['errors']}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    machine = machine_label()
    stamp = time.strftime("%Y-%m-%d")
    if args.write_config:
        cfg = load_json(PRESETS_PATH)
        for res in results:
            if res["ok"]:
                cfg["presets"][res["preset"]]["measured"] = {
                    "date": stamp, "scene": scene_label, "machine": machine, "output": res["output"],
                    "device": res["device"], "frames": res["frames"], "first_frame_s": res["first_frame_s"],
                    "steady_s_per_frame": res["steady_s_per_frame"], "peak_memory_mb": res["peak_memory_mb"],
                    "method": "scripts/rendering/benchmark.py: frames 1..N through the render_scene job; steady = mean of frames 2..N",
                }
        write_json_atomic(PRESETS_PATH, cfg)
        log.info(f"wrote measurements to {PRESETS_PATH.relative_to(ROOT)}")
    if args.json:
        print(json.dumps({"scene": scene_label, "machine": machine, "date": stamp, "results": results}, indent=2))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
