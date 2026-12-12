"""Render runner tests: frame inspection, check_frames, and real headless renders (kill + resume).

The Blender tests build small synthetic scenes with scripts/rendering/bench_scene.py and render
them through scripts/rendering/render_scene.py exactly as a production would.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path

from helpers import ROOT

sys.path.insert(0, str(ROOT / "scripts" / "rendering"))

import frames as fr  # noqa: E402

from studio_core import schemas  # noqa: E402

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
HAVE_BLENDER = Path(BLENDER).exists()
HAVE_FFMPEG = Path(FFMPEG).exists()
PY = sys.executable
RENDER = ROOT / "scripts" / "rendering" / "render_scene.py"
CHECK = ROOT / "scripts" / "rendering" / "check_frames.py"
BENCH = ROOT / "scripts" / "rendering" / "bench_scene.py"


def solid_png(path: Path, color: str, size: str = "64x64") -> Path:
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={size}",
                    "-frames:v", "1", str(path)], check=True)
    return path


def make_project(root: Path, frames_per_scene: list[int], slug: str = "zz-i-test") -> Path:
    project = root / slug
    (project / "plans").mkdir(parents=True)
    (project / "scenes").mkdir()
    scenes, g = [], 1
    for i, n in enumerate(frames_per_scene, 1):
        dur = round(n / 30, 3)
        scenes.append({"id": f"s{i:02d}", "frame_start": g, "frame_end": g + n - 1, "duration_s": dur,
                       "pre_roll_s": 0.0, "post_roll_s": 0.0,
                       "audio": {"file": f"narration/audio/s{i:02d}.mp3", "offset_s": 0.0, "duration_s": dur},
                       "sentences": [{"id": f"s{i:02d}.1", "start_s": 0.0, "end_s": dur}]})
        g += n
    timeline = {"meta": {"schema": "timeline", "version": 1, "project": slug, "created_by": "test",
                         "updated_at": "2026-12-12T12:00:00Z"},
                "fps": 30, "total_frames": g - 1, "total_duration_s": round((g - 1) / 30, 3),
                "narration_hash": "0" * 64, "scenes": scenes}
    assert not schemas.validate(timeline, "timeline")
    (project / "plans" / "timeline.json").write_text(json.dumps(timeline))
    return project


def make_blend(path: Path, frames: int, kind: str = "simple", black: bool = False, size: str = "1080x1920") -> None:
    cmd = [BLENDER, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(BENCH), "--",
           "--out", str(path), "--frames", str(frames), "--kind", kind, "--size", size] + (["--black"] if black else [])
    subprocess.run(cmd, check=True, capture_output=True)


def render(project: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(RENDER), "--project", str(project), *extra], capture_output=True, text=True)


class PngInspectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-render-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _png(self, name: str, w: int = 4, h: int = 3) -> Path:
        def chunk(t: bytes, data: bytes) -> bytes:
            return len(data).to_bytes(4, "big") + t + data + (zlib.crc32(t + data) & 0xFFFFFFFF).to_bytes(4, "big")
        raw = b"".join(b"\x00" + b"\x80" * (w * 3) for _ in range(h))
        data = (fr.PNG_SIGNATURE + chunk(b"IHDR", w.to_bytes(4, "big") + h.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0]))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
        p = self.tmp / name
        p.write_bytes(data)
        return p

    def test_valid_png(self):
        info = fr.inspect_png(self._png("ok.png"), deep=True)
        self.assertTrue(info["ok"])
        self.assertEqual((info["width"], info["height"]), (4, 3))

    def test_broken_pngs(self):
        good = self._png("g.png").read_bytes()
        cases = {"zero.png": (b"", "zero_byte"), "text.png": (b"hello world", "not_png"),
                 "cut.png": (good[:-12], "truncated"), "cut_header.png": (good[:20], "truncated")}
        for name, (data, reason) in cases.items():
            p = self.tmp / name
            p.write_bytes(data)
            self.assertEqual(fr.inspect_png(p)["reason"], reason, name)
        flipped = bytearray(good)
        flipped[45] ^= 0xFF  # inside IDAT data: only the deep check notices
        p = self.tmp / "crc.png"
        p.write_bytes(bytes(flipped))
        self.assertTrue(fr.inspect_png(p)["ok"])
        self.assertEqual(fr.inspect_png(p, deep=True)["reason"], "bad_crc")

    def test_ranges(self):
        self.assertEqual(fr.frame_ranges([5, 1, 2, 3, 9, 10]), "1-3, 5, 9-10")
        self.assertEqual(fr.frame_ranges([]), "")
        self.assertEqual(fr.parse_frame_range("4-9"), (4, 9))
        self.assertEqual(fr.parse_frame_range("7"), (7, 7))
        for bad in ("0-3", "9-4", "a-b"):
            with self.assertRaises(ValueError):
                fr.parse_frame_range(bad)
        self.assertEqual(fr.scaled_size(1080, 1920, 50), (540, 960))

    def test_scan_classifies_frames(self):
        d = self.tmp / "frames"
        d.mkdir()
        for n in (1, 2, 5):
            (d / f"{n:04d}.png").write_bytes(self._png("x.png").read_bytes())
        (d / "0003.png").write_bytes(b"")
        (d / "0004.png").write_bytes(self._png("y.png", 8, 8).read_bytes())
        (d / "0009.png").write_bytes(self._png("z.png").read_bytes())
        res = fr.scan_frames(d, range(1, 7), 4, 3)
        self.assertEqual(res.valid, [1, 2, 5])
        self.assertEqual(res.zero_byte, [3])
        self.assertEqual(res.wrong_size, [4])
        self.assertEqual(res.missing, [6])
        self.assertEqual(res.extra, [9])
        self.assertEqual(res.to_render, [3, 4, 6])

    @unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
    def test_black_detection_spares_graphite(self):
        paths = [solid_png(self.tmp / "black.png", "black"), solid_png(self.tmp / "graphite.png", "0x1E2126"),
                 solid_png(self.tmp / "bone.png", "0xF2EDE4"), solid_png(self.tmp / "near.png", "0x0A0A0A")]
        self.assertEqual(fr.detect_black(paths, ffmpeg=FFMPEG), [0, 3])


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class CheckFramesCliTest(unittest.TestCase):
    def test_folder_mode_reports_each_problem(self):
        tmp = Path(tempfile.mkdtemp(prefix="studio-check-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        d = tmp / "s01"
        d.mkdir()
        for n in range(1, 7):
            solid_png(d / f"{n:04d}.png", "0x808080", "32x48")
        solid_png(d / "0002.png", "black", "32x48")
        solid_png(d / "0003.png", "0x808080", "48x48")
        (d / "0004.png").write_bytes(b"")
        (d / "0005.png").write_bytes((d / "0001.png").read_bytes()[:30])
        (d / "0006.png").unlink()
        out = subprocess.run([PY, str(CHECK), "--dir", str(d), "--frames", "1-6", "--size", "32x48", "--json"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 1, out.stderr)
        rep = json.loads(out.stdout)["scenes"][0]
        self.assertEqual((rep["black"], rep["wrong_size"], rep["zero_byte"], rep["unreadable"], rep["missing"]),
                         ([2], [3], [4], [5], [6]))
        self.assertEqual(rep["to_render_ranges"], "2-6")
        ok = subprocess.run([PY, str(CHECK), "--dir", str(d), "--frames", "1", "--size", "32x48"], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(subprocess.run([PY, str(CHECK), "--dir", str(d)], capture_output=True).returncode, 2)


@unittest.skipUnless(HAVE_BLENDER and HAVE_FFMPEG, "Blender and ffmpeg needed")
class RenderRunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-runner-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def manifest(self, project: Path, kind: str = "preview") -> dict:
        doc = json.loads((project / "render" / f"{'preview' if kind == 'preview' else 'render'}.json").read_text())
        self.assertEqual(schemas.validate(doc, "render"), [])
        return doc

    def test_kill_and_resume(self):
        project = make_project(self.tmp, [48])
        make_blend(project / "scenes" / "s01.blend", 48)
        frames_dir = project / "render" / "preview" / "frames" / "s01"
        proc = subprocess.Popen([PY, str(RENDER), "--project", str(project), "--scene", "s01", "--kind", "preview"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        deadline = time.time() + 90
        while time.time() < deadline and len(fr.scan_frames(frames_dir, range(1, 49)).valid) < 10:
            if proc.poll() is not None:
                break
            time.sleep(0.02)
        self.assertIsNone(proc.poll(), "render finished before it could be killed")
        os.killpg(proc.pid, signal.SIGKILL)  # driver and Blender die together, like a crash
        proc.wait()
        time.sleep(0.3)
        killed = fr.scan_frames(frames_dir, range(1, 49), 540, 960)
        self.assertGreaterEqual(len(killed.valid), 10)
        self.assertLess(len(killed.valid), 48)
        mtimes = {f: fr.frame_path(frames_dir, f).stat().st_mtime_ns for f in killed.valid}
        self.assertEqual(self.manifest(project)["scenes"][0]["status"], "rendering")

        out = render(project, "--scene", "s01", "--kind", "preview")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        after = fr.scan_frames(frames_dir, range(1, 49), 540, 960, deep=True)
        self.assertEqual(len(after.valid), 48, after.as_dict())
        for f, mtime in mtimes.items():
            self.assertEqual(fr.frame_path(frames_dir, f).stat().st_mtime_ns, mtime, f"frame {f} was re-rendered")
        scene = self.manifest(project)["scenes"][0]
        self.assertEqual((scene["status"], scene["frames_rendered"], scene["attempts"]), ("done", 48, 2))
        self.assertEqual(scene["missing_frames"] + scene["invalid_frames"], [])
        self.assertGreater(scene["avg_frame_s"], 0)
        self.assertGreater(scene["peak_memory_mb"], 50)

        check = subprocess.run([PY, str(CHECK), "--project", str(project), "--kind", "preview"], capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout)

    def test_preset_change_discards_stale_frames_and_frame_subset_is_partial(self):
        project = make_project(self.tmp, [6, 4])
        make_blend(project / "scenes" / "s01.blend", 6, size="320x568")
        out = render(project, "--scene", "s01", "--kind", "final", "--preset", "workbench_layout", "--frames", "1-3")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)  # 3 of 6 frames: partial
        doc = self.manifest(project, "final")
        self.assertEqual([s["scene_id"] for s in doc["scenes"]], ["s01", "s02"])  # every timeline scene is listed
        s01 = doc["scenes"][0]
        self.assertEqual((s01["status"], s01["frames_rendered"], s01["missing_frames"]), ("partial", 3, [4, 5, 6]))
        self.assertEqual(doc["scenes"][1]["status"], "pending")
        frames_dir = project / s01["frames_dir"]
        before = fr.frame_path(frames_dir, 1).stat().st_mtime_ns
        out = render(project, "--scene", "s01", "--kind", "final", "--preset", "eevee_preview")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("stale", out.stderr)
        self.assertNotEqual(fr.frame_path(frames_dir, 1).stat().st_mtime_ns, before)
        self.assertEqual(self.manifest(project, "final")["scenes"][0]["preset"], "eevee_preview")
        missing = render(project, "--scene", "s02", "--kind", "final")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("missing scenes/s02.blend", missing.stderr)
        # A .blend left over from an earlier build is not rendered when the last build of that scene failed.
        shutil.copy(project / "scenes" / "s01.blend", project / "scenes" / "s02.blend")
        (project / "scenes" / "build_report.json").write_text(json.dumps(
            {"scenes": [{"scene_id": "s01", "status": "ok"}, {"scene_id": "s02", "status": "failed"}]}))
        refused = render(project, "--scene", "s02", "--kind", "final")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("last build failed", refused.stderr)

    def test_scaffolded_skeleton_is_brought_to_the_contract(self):
        project = make_project(self.tmp, [4])
        make_blend(project / "scenes" / "s01.blend", 4, size="320x568")
        skeleton = json.loads((ROOT / "templates" / "stages" / "render.json").read_text())
        skeleton["meta"]["project"] = "zz-i-test"
        skeleton["scenes"].append(dict(skeleton["scenes"][0], scene_id="s09"))
        (project / "render").mkdir()
        (project / "render" / "preview.json").write_text(json.dumps(skeleton))  # what `studio.py stage start preview` writes
        out = render(project, "--scene", "s01", "--kind", "preview", "--preset", "workbench_layout")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        doc = self.manifest(project)
        self.assertEqual(doc["kind"], "preview")
        self.assertEqual([(s["scene_id"], s["frames_dir"], s["frames_expected"]) for s in doc["scenes"]],
                         [("s01", "render/preview/frames/s01", 4)])
        self.assertEqual(len(fr.numbered_frames(project / "render" / "preview" / "frames" / "s01")), 4)

    def test_plan_mismatch_and_black_render_fail(self):
        project = make_project(self.tmp, [8, 5])
        make_blend(project / "scenes" / "s01.blend", 6, size="320x568")  # timeline says 8
        make_blend(project / "scenes" / "s02.blend", 5, black=True, size="320x568")
        out = render(project, "--all", "--kind", "preview", "--preset", "eevee_preview")  # EEVEE: no lights = black
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        s01, s02 = self.manifest(project)["scenes"]
        self.assertEqual(s01["status"], "failed")
        self.assertIn("frame range 1-6 does not match the plan (1-8)", " ".join(s01["errors"]))
        self.assertEqual((s02["status"], s02["frames_rendered"], s02["invalid_frames"]), ("failed", 0, [1, 2, 3, 4, 5]))
        self.assertTrue(any("black frames" in e for e in s02["errors"]))
        allowed = render(project, "--scene", "s02", "--kind", "preview", "--preset", "eevee_preview", "--allow-black")
        self.assertEqual(allowed.returncode, 0, allowed.stderr)


if __name__ == "__main__":
    unittest.main()
