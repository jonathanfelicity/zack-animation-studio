"""Phase 5 scene build: headless builds of the demo example, report, inspection and fall physics.

Builds every scene of a temporary copy of templates/examples/demo-hammer-feather once (about
10 s on the M5), then checks the build report, frame ranges, cameras, objects, that Theo is the
MPFB library asset (theo.blend), inspect_scene.py output and that a ballistic fall follows
z = z0 - 0.5 g t^2.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

from studio_core import schemas

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
HAVE_BLENDER = Path(BLENDER).exists()
BUILD = ROOT / "scripts" / "blender" / "build_scene.py"
INSPECT = ROOT / "scripts" / "blender" / "inspect_scene.py"


def blender(script: Path, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run([BLENDER, "--background", "--factory-startup", "--python-exit-code", "1",
                           "--python", str(script), "--", *args], capture_output=True, text=True, timeout=timeout)


@unittest.skipUnless(HAVE_BLENDER, "Blender not installed")
class BlenderBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="blender-build-test-"))
        cls.project = cls.tmp / "zz-h-unit"
        shutil.copytree(EXAMPLE_DIR, cls.project)
        cls.proc = blender(BUILD, "--project", str(cls.project), "--all", "--no-preview")
        report = cls.project / "scenes" / "build_report.json"
        cls.report = json.loads(report.read_text()) if report.exists() else None
        cls.timeline = json.loads((cls.project / "plans" / "timeline.json").read_text())
        cls.inspect_path = cls.tmp / "s04_inspect.json"
        frames = ",".join(str(f) for f in range(1, 199, 3))
        cls.inspect = blender(INSPECT, "--blend", str(cls.project / "scenes" / "s04.blend"), "--frames", frames,
                              "--out", str(cls.inspect_path))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_build_all_succeeds_and_report_validates(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout[-3000:] + self.proc.stderr[-2000:])
        self.assertIn("BUILD_ALL ok", self.proc.stdout)
        self.assertIsNotNone(self.report)
        self.assertEqual(schemas.validate(self.report, "build_report"), [])
        ids = [s["id"] for s in self.timeline["scenes"]]
        self.assertEqual([s["scene_id"] for s in self.report["scenes"]], ids)
        for s in self.report["scenes"]:
            self.assertIn(s["status"], ("ok", "warnings"), s)
            self.assertEqual(s["errors"], [])
            self.assertTrue((self.project / s["blend_file"]).is_file())
            self.assertEqual([p["name"] for p in s["passes"]][-1], "validate")

    def test_frame_ranges_match_timeline(self):
        by_id = {s["scene_id"]: s for s in self.report["scenes"]}
        for sc in self.timeline["scenes"]:
            n = sc["frame_end"] - sc["frame_start"] + 1
            self.assertEqual((by_id[sc["id"]]["frame_start"], by_id[sc["id"]]["frame_end"]), (1, n), sc["id"])

    def test_counts_cameras_and_objects(self):
        for s in self.report["scenes"]:
            self.assertGreaterEqual(s["counts"]["cameras"], 1, s["scene_id"])
            self.assertGreaterEqual(s["counts"]["lights"], 1, s["scene_id"])
            self.assertGreater(s["counts"]["triangles"], 1000, s["scene_id"])

    def test_theo_is_the_library_asset(self):
        by_id = {s["scene_id"]: s for s in self.report["scenes"]}
        for sid in ("s01", "s02"):
            msgs = next(p for p in by_id[sid]["passes"] if p["name"] == "characters")["messages"]
            text = " ".join(msgs) if isinstance(msgs, list) else str(msgs)
            self.assertIn("theo: library asset assets/characters/theo/theo.blend", text, sid)
            self.assertIn("Rigify 930 bones", text, sid)

    def test_inspect_scene_output(self):
        self.assertEqual(self.inspect.returncode, 0, self.inspect.stdout[-2000:] + self.inspect.stderr[-2000:])
        data = json.loads(self.inspect_path.read_text())
        sc = data["scene"]
        self.assertEqual((sc["frame_start"], sc["frame_end"], sc["fps"]), (1, 198, 30))
        self.assertEqual(sc["resolution"], [1080, 1920])
        self.assertTrue(sc["camera"] and sc["camera"].startswith("s04__cam__"))
        self.assertFalse(sc["use_overwrite"])
        self.assertTrue(sc["use_placeholder"])
        names = {o["name"] for o in data["objects"]}
        for needed in ("s04__prop__hammer_replay", "s04__prop__feather_replay", "s04__fx__measure_line",
                       "s04__char__astronaut"):
            self.assertIn(needed, names)
        self.assertTrue(all(o["name"].startswith("s04__") for o in data["objects"]),
                        [o["name"] for o in data["objects"] if not o["name"].startswith("s04__")])
        self.assertTrue(any(c["active"] for c in data["cameras"]))

    def test_ballistic_fall_matches_half_g_t_squared(self):
        data = json.loads(self.inspect_path.read_text())
        obj = next(o for o in data["objects"] if o["name"] == "s04__prop__hammer_replay")
        fall = obj["studio"]["studio_fall"]
        g, t0, z0, scale = fall["g"], fall["t0"], fall["z0"], fall["time_scale"]
        self.assertAlmostEqual(g, 1.62)
        checked = 0
        for frame, sample in data["samples"].items():
            t = (int(frame) - 1) / 30
            if not t0 < t < fall["t_land"] - 1 / 30:
                continue
            z = sample["s04__prop__hammer_replay"]["world_location"][2]
            tau = (t - t0) * scale
            self.assertAlmostEqual(z, z0 - 0.5 * g * tau * tau, delta=2e-3, msg=f"frame {frame}")
            checked += 1
        self.assertGreaterEqual(checked, 10)
        # the hammer and the feather replay land together: same lowest point at every sampled frame
        for frame, sample in data["samples"].items():
            h = sample["s04__prop__hammer_replay"]["bbox"]["min"][2]
            f = sample["s04__prop__feather_replay"]["bbox"]["min"][2]
            if (int(frame) - 1) / 30 < fall["t_land"]:
                self.assertAlmostEqual(h, f, delta=3e-3, msg=f"frame {frame}")

    def test_missing_project_exits_2(self):
        proc = blender(BUILD, "--project", str(self.tmp / "nope"), "--scene", "s01", timeout=120)
        self.assertEqual(proc.returncode, 2, proc.stdout[-1500:] + proc.stderr[-1500:])


if __name__ == "__main__":
    unittest.main()
