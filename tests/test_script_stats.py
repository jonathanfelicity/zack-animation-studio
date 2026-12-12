import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "templates" / "examples" / "demo-hammer-feather"
STUDIO = ROOT / "scripts" / "pipeline" / "studio.py"


class ScriptStatsTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(STUDIO), "script-stats", *args], capture_output=True, text=True, cwd=ROOT)

    def test_example_numbers(self):
        res = self.run_cli(str(EXAMPLE), "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        script = json.loads((EXAMPLE / "script" / "script.json").read_text())
        self.assertEqual(out["metrics"]["words"], script["word_count"])
        self.assertEqual([s["id"] for s in out["segments"]], [s["id"] for s in script["segments"]])
        self.assertEqual(sum(s["words"] for s in out["segments"]), out["metrics"]["words"])
        self.assertEqual(out["target_duration_s"], 30)
        self.assertIn("estimated", out["basis"])

    def test_writes_nothing(self):
        report = EXAMPLE / "script" / "quality_report.json"
        before = report.stat().st_mtime_ns
        self.assertEqual(self.run_cli(str(EXAMPLE)).returncode, 0)
        self.assertEqual(report.stat().st_mtime_ns, before)

    def test_missing_script_is_an_error(self):
        res = self.run_cli(str(EXAMPLE), "--script", "script/variants/nope.json")
        self.assertEqual(res.returncode, 1)
        self.assertIn("No script", res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
