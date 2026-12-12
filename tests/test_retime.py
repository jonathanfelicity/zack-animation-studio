import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "plans"))

import retime  # noqa: E402
from studio_core import crosscheck  # noqa: E402
from studio_core.project import Project  # noqa: E402


def scaled_timeline(old, factor):
    """A new timeline whose scenes and sentence times are `factor` × the old ones (as a new narration would give)."""
    new = copy.deepcopy(old)
    cursor = 1
    for sc in new["scenes"]:
        sc["duration_s"] = round(sc["duration_s"] * factor, 4)
        frames = round(sc["duration_s"] * new["fps"])
        sc["frame_start"], sc["frame_end"] = cursor, cursor + frames - 1
        cursor += frames
        sc["audio"]["duration_s"] = round(sc["audio"]["duration_s"] * factor, 3)
        for s in sc.get("sentences", []):
            s["start_s"], s["end_s"] = round(s["start_s"] * factor, 3), round(s["end_s"] * factor, 3)
    new["total_frames"] = cursor - 1
    new["total_duration_s"] = round((cursor - 1) / new["fps"], 4)
    return new


class WarpTest(unittest.TestCase):
    def test_knots_map_exactly_and_interpolate(self):
        w = retime.Warp([0, 1, 2, 4], [0, 2, 3, 3.5])
        self.assertEqual(w(1), 2)
        self.assertEqual(w(2), 3)
        self.assertAlmostEqual(w(1.5), 2.5)
        self.assertAlmostEqual(w(3), 3.25)
        self.assertEqual(w(4), 3.5)

    def test_sentence_change_refuses(self):
        old = json.loads((EXAMPLE_DIR / "plans" / "timeline.json").read_text())
        new = copy.deepcopy(old)
        new["scenes"][1]["sentences"].pop()
        with self.assertRaises(retime.StudioError):
            retime.build_warps(old, new)


class RetimeProjectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.dir = self.tmp / "demo"
        shutil.copytree(EXAMPLE_DIR, self.dir)
        tl = self.dir / "plans" / "timeline.json"
        self.old = json.loads(tl.read_text())
        shutil.copy(tl, self.dir / "plans" / "timeline.previous.json")
        tl.write_text(json.dumps(scaled_timeline(self.old, 0.8), indent=2))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def overruns(self):
        docs, _ = Project(self.dir).load_docs()
        bad = {"shots_coverage", "anim_overrun", "anim_key_overrun", "vfx_overrun", "sound_overrun"}
        return [i for i in crosscheck.run_all(docs) if i.code in bad and i.level == crosscheck.ERROR]

    def fall_lengths(self):
        anim = json.loads((self.dir / "plans" / "animation.json").read_text())
        return {t["id"]: round(t["end_s"] - t["start_s"], 3) for sc in anim["scenes"] for t in sc["tracks"]
                if (t.get("procedural") or {}).get("recipe") in retime.FIXED_LENGTH_RECIPES}

    def test_plans_fit_new_timing_and_sfx_keep_length(self):
        self.assertTrue(self.overruns(), "the shortened timeline should first cause overruns")
        sfx_before = {c["id"]: c["duration_s"] for c in json.loads((self.dir / "sound" / "sound.json").read_text())["cues"]
                      if c["kind"] == "sfx"}
        falls_before = self.fall_lengths()
        report = retime.retime_project(self.dir, self.dir / "plans" / "timeline.previous.json")
        self.assertGreater(report["documents"]["plans/animation.json"], 0)
        self.assertEqual(self.overruns(), [])
        sound = json.loads((self.dir / "sound" / "sound.json").read_text())
        for c in sound["cues"]:
            if c["id"] in sfx_before:
                self.assertEqual(c["duration_s"], sfx_before[c["id"]], c["id"])
        self.assertTrue((self.dir / report["backup"] / "animation.json").is_file())
        self.assertTrue(falls_before)
        self.assertEqual(self.fall_lengths(), falls_before, "a fall at g keeps its physical length")

    def test_dry_run_writes_nothing(self):
        before = (self.dir / "plans" / "shots.json").read_bytes()
        report = retime.retime_project(self.dir, self.dir / "plans" / "timeline.previous.json", dry_run=True)
        self.assertGreater(report["documents"]["plans/shots.json"], 0)
        self.assertEqual((self.dir / "plans" / "shots.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
