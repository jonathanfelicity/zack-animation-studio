"""scripts/research/rea_breakdown.py (rea-video wrapper) and the reference_analysis fields it feeds."""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT

from studio_core import schemas
from studio_core.paths import StudioError

sys.path.insert(0, str(ROOT / "scripts" / "research"))
import rea_breakdown  # noqa: E402

HAVE_REA = shutil.which("rea-video") is not None or (Path.home() / ".local/bin/rea-video").is_file()
HAVE_SANDBOX = Path(rea_breakdown.SANDBOX).is_file()


class CommandTest(unittest.TestCase):
    def test_default_is_offline_without_paid_or_downloading_steps(self):
        cmd = rea_breakdown.build_command("rea", Path("v.mp4"), Path("out"), sandbox=sys.executable)
        self.assertEqual(cmd[:3], [sys.executable, "-p", rea_breakdown.NO_NETWORK])
        for flag in ("--no-vlm", "--no-stems", "--no-asr", "--no-speakers"):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--lang") + 1], "en")

    def test_opt_ins_change_only_their_flags(self):
        cmd = rea_breakdown.build_command("rea", Path("v.mp4"), Path("out"), vlm=True, stems=True, allow_network=True, sandbox=sys.executable)
        self.assertEqual(cmd[0], "rea")
        self.assertIn("--vlm", cmd)
        self.assertNotIn("--no-stems", cmd)
        self.assertIn("--no-asr", cmd)

    def test_last_json_reads_the_trailing_summary(self):
        out = 'INFO detected 2 shots\nINFO done\n{\n  "shots": 2,\n  "verdict": "x"\n}\n'
        self.assertEqual(rea_breakdown.last_json(out)["shots"], 2)
        self.assertIsNone(rea_breakdown.last_json("no json here"))

    def test_arguments_that_would_spend_or_download_are_refused(self):
        self.assertEqual(rea_breakdown.main(["--video", "v.mp4", "--out", "o", "--vlm"]), 2)
        self.assertEqual(rea_breakdown.main(["--video", "v.mp4", "--out", "o", "--ref", "ref0001"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "v.mp4"
            video.write_bytes(b"x")
            with mock.patch.dict(os.environ, {"HOME": tmp}), self.assertRaises(StudioError):
                rea_breakdown.run(video, Path(tmp) / "out", stems=True)


class ReferenceSchemaFieldsTest(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / "templates/library/reference_analysis.json").read_text())

    def test_production_method_and_breakdown_tool_validate(self):
        doc = copy.deepcopy(self.doc)
        doc["shots"] = [{"n": 1, "start_s": 0, "end_s": 2.5, "basis": "measured",
                         "production_method": {"label": "cg_3d", "confidence": 0.9, "source": "rea-video + agent review", "evidence": "clean geometry"},
                         "our_method": {"route": "blender", "notes": "push-in on a library character"}}]
        doc["breakdown_tool"] = {"name": "rea-video", "version": "0.1.0", "mode": "offline", "reviewed": True,
                                 "reviewed_by": "claude_code", "report": "research/references/ref0001/rea/report.md",
                                 "videomd": "research/references/ref0001/rea/VIDEO.md", "corrections": ["shot 1 still_motion -> cg_3d"]}
        self.assertEqual(schemas.validate(doc, "reference_analysis"), [])
        doc["shots"][0]["production_method"]["label"] = "probably_ai"
        self.assertTrue(schemas.validate(doc, "reference_analysis"))

    def test_existing_analyses_still_validate(self):
        for path in sorted((ROOT / "research/analyses").glob("*.json")):
            self.assertEqual(schemas.validate(json.loads(path.read_text()), "reference_analysis"), [], path.name)


@unittest.skipUnless(HAVE_REA and HAVE_SANDBOX and shutil.which("ffmpeg"), "rea-video, sandbox-exec or ffmpeg missing")
class OfflineRunTest(unittest.TestCase):
    """A real rea-video run on a 3 s generated clip: two shots, network blocked, nothing downloaded."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="rea-test-"))
        cls.video = cls.tmp / "tiny.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=1.5",
                        "-f", "lavfi", "-i", "color=c=0x3366aa:size=360x640:rate=30:duration=1.5",
                        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a",
                        "-t", "3", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", str(cls.video)], check=True)
        models = Path.home() / ".cache/rea-video/models"
        cls.models_before = sorted(p.name for p in models.glob("*")) if models.is_dir() else []
        cls.record = rea_breakdown.run(cls.video, cls.tmp / "out")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_breakdown_finds_both_shots_offline(self):
        self.assertEqual(self.record["exit_code"], 0)
        self.assertEqual(self.record["network"], "blocked (sandbox-exec)")
        self.assertEqual(self.record["summary"]["shots"], 2)
        for name in ("breakdown.json", "VIDEO.md", "report.md", "storyboard.jpg", "studio_run.json", "review_tasks.json"):
            self.assertTrue((self.tmp / "out" / name).is_file(), name)

    def test_nothing_was_downloaded(self):
        models = Path.home() / ".cache/rea-video/models"
        after = sorted(p.name for p in models.glob("*")) if models.is_dir() else []
        self.assertEqual(after, self.models_before)


if __name__ == "__main__":
    unittest.main()
