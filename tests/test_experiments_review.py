"""Experiment registry (studio_core.experiments) and the studio review (studio_core.review)."""
from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

from studio_core import experiments, review, schemas
from studio_core.paths import StudioError

TEMPLATE = json.loads((ROOT / "templates" / "library" / "experiment.json").read_text())


def _new(root: Path, title: str = "Faster preview renders") -> Path:
    return experiments.create(title=title, area="efficiency", hypothesis="Lower samples cut preview time by 30 percent.",
                              variable="EEVEE preview samples", existing="16 samples", alternative="8 samples", root=root)


class ExperimentSchemaTest(unittest.TestCase):
    def test_template_validates(self):
        self.assertEqual(schemas.validate(TEMPLATE, "experiment"), [])

    def test_approval_needs_the_users_words_and_a_time(self):
        doc = copy.deepcopy(TEMPLATE)
        doc["approval"] = {"required": True, "status": "approved"}
        self.assertTrue(schemas.validate(doc, "experiment"))
        doc["approval"].update({"at": "2026-12-12T10:00:00Z", "note": "yes, adopt it"})
        self.assertEqual(schemas.validate(doc, "experiment"), [])

    def test_not_required_approval_cannot_be_pending(self):
        doc = copy.deepcopy(TEMPLATE)
        doc["approval"] = {"required": False, "status": "pending"}
        self.assertTrue(schemas.validate(doc, "experiment"))

    def test_not_measured_comparison_carries_no_numbers(self):
        doc = copy.deepcopy(TEMPLATE)
        doc["render_time"].update({"baseline": 2.0, "candidate": 1.5})
        self.assertTrue(schemas.validate(doc, "experiment"))
        doc["render_time"]["basis"] = "measured"
        self.assertEqual(schemas.validate(doc, "experiment"), [])


class ExperimentRegistryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="exp-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_create_numbers_records_in_sequence(self):
        a, b = _new(self.tmp), _new(self.tmp, "Second idea")
        self.assertEqual(a.parent.name, "EXP-0001-faster-preview-renders")
        self.assertEqual(b.parent.name, "EXP-0002-second-idea")
        self.assertEqual(json.loads(b.read_text())["status"], "proposed")
        self.assertEqual(experiments.find("EXP-0002", self.tmp), b)
        self.assertEqual(experiments.check(self.tmp, studio_root=self.tmp), [])

    def test_decide_records_the_note_and_time(self):
        path = _new(self.tmp)
        experiments.decide("EXP-0001", "approved", "yes go ahead", self.tmp)
        doc = json.loads(path.read_text())
        self.assertEqual((doc["approval"]["status"], doc["approval"]["note"]), ("approved", "yes go ahead"))
        self.assertIn("at", doc["approval"])
        self.assertEqual(doc["meta"]["revision"], 2)
        with self.assertRaises(StudioError):
            experiments.decide("EXP-0001", "approved", "", self.tmp)
        with self.assertRaises(StudioError):
            experiments.decide("EXP-0009", "rejected", "no", self.tmp)

    def test_check_flags_missing_evidence_and_unsupported_conclusions(self):
        path = _new(self.tmp)
        doc = json.loads(path.read_text())
        doc.update({"status": "concluded", "results": "", "evidence": ["nowhere/file.json"], "runs": 1,
                    "recommendation": {"decision": "adopt", "rationale": "looked faster"}})
        path.write_text(json.dumps(doc))
        msgs = [(lv, m) for lv, _, m in experiments.check(self.tmp, studio_root=self.tmp)]
        self.assertIn(("error", "evidence path does not exist: nowhere/file.json"), msgs)
        self.assertIn(("error", "concluded without results"), msgs)
        self.assertTrue(any(lv == "warning" and "after 1 run(s)" in m for lv, m in msgs))
        self.assertTrue(any(lv == "warning" and "awaiting the user's approval" in m for lv, m in msgs))
        self.assertTrue(any(lv == "warning" and "nothing is measured" in m for lv, m in msgs))

    def test_check_flags_duplicate_ids_and_bad_json(self):
        path = _new(self.tmp)
        dup = self.tmp / "EXP-0001-copy" / "experiment.json"
        dup.parent.mkdir()
        dup.write_text(path.read_text())
        (self.tmp / "EXP-0003-broken").mkdir()
        (self.tmp / "EXP-0003-broken" / "experiment.json").write_text("{not json")
        msgs = [m for _, _, m in experiments.check(self.tmp, studio_root=self.tmp)]
        self.assertTrue(any("is also used by" in m for m in msgs))
        self.assertTrue(any("EXP-0003-broken" in rel for _, rel, _ in experiments.check(self.tmp, studio_root=self.tmp)))
        with self.assertRaises(StudioError):
            experiments.find("EXP-0001", self.tmp)

    def test_studio_registry_has_no_errors(self):
        errors = [p for p in experiments.check() if p[0] == experiments.ERROR]
        self.assertEqual(errors, [])


class StudioReviewTest(unittest.TestCase):
    NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="review-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.projects = self.tmp / "projects"
        shutil.copytree(EXAMPLE_DIR, self.projects / "demo-hammer-feather")
        logs = self.projects / "demo-hammer-feather" / "logs"
        logs.mkdir(exist_ok=True)
        events = [
            {"at": "2026-12-01T10:00:00Z", "event": "note", "message": "old, outside a day"},
            {"at": "2026-12-12T09:00:00Z", "event": "render_scene", "render_kind": "final", "scene": "s01", "status": "done",
             "frames_this_run": 100, "wall_s": 250.0},
            {"at": "2026-12-12T09:30:00Z", "event": "render_scene", "render_kind": "final", "scene": "s02", "status": "failed",
             "frames_this_run": 0, "wall_s": 3.0},
            {"at": "2026-12-12T10:00:00Z", "event": "stage_failed", "stage": "render", "note": "out of memory"},
        ]
        (logs / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n")
        costs = [
            {"ts": "2026-12-01T10:00:00Z", "service": "elevenlabs", "units": 500, "unit": "characters", "estimated_credits": 500, "status": "ok"},
            {"ts": "2026-12-12T08:00:00Z", "service": "elevenlabs", "units": 80, "unit": "characters", "estimated_credits": 80, "status": "ok"},
        ]
        (logs / "costs.jsonl").write_text("\n".join(json.dumps(c) for c in costs) + "\n")
        self.exp_root = self.tmp / "experiments"
        _new(self.exp_root)

    def build(self, period="day"):
        return review.build(period, projects_dir=self.projects, experiments_root=self.exp_root, now=self.NOW)

    def test_day_window_counts_only_recent_activity(self):
        data = self.build()
        p = data["projects"][0]
        self.assertTrue(p["active"])
        self.assertEqual(p["events"], {"render_scene": 2, "stage_failed": 1})
        self.assertEqual(p["renders"][0]["s_per_frame"], 2.5)
        self.assertIsNone(p["renders"][1]["s_per_frame"])
        self.assertEqual([(c["service"], c["units_ok"]) for c in p["costs"]], [("elevenlabs", 80.0)])
        self.assertEqual(p["stage_failures_in_period"][0]["note"], "out of memory")
        self.assertIn("logs/events.jsonl line 5: invalid JSON", p["problems"])

    def test_findings_name_failures_bottlenecks_costs_and_open_experiments(self):
        texts = {(f["kind"], f["text"]) for f in self.build()["findings"]}
        self.assertIn(("failure", "final render of s02 ended failed"), texts)
        self.assertIn(("bottleneck", "slowest render in period: final s01 at 2.5 s/frame"), texts)
        self.assertIn(("cost", "elevenlabs: 80 characters in 1 ok call(s) (~80 credits)"), texts)
        self.assertIn(("experiment", "EXP-0001 open (proposed): Faster preview renders"), texts)

    def test_month_window_includes_older_costs_and_markdown_renders(self):
        data = self.build("month")
        self.assertEqual(data["projects"][0]["costs"][0]["units_ok"], 580.0)
        md = review.render_markdown(data)
        self.assertIn("## Findings", md)
        self.assertIn("| demo-hammer-feather |", md)
        self.assertIn("EXP-0001", md)
        paths = review.write(data, self.tmp / "out")
        self.assertTrue(all(p.is_file() for p in paths))
        self.assertEqual(paths[0].name, "2026-12-12_month.json")

    def test_since_overrides_period(self):
        start, end = review.window("day", "2026-12-10", self.NOW)
        self.assertEqual((start.day, end.day), (10, 12))
        with self.assertRaises(StudioError):
            review.window("day", "yesterday", self.NOW)


if __name__ == "__main__":
    unittest.main()
