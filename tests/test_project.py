from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import EXAMPLE_DIR

from studio_core import project as project_mod
from studio_core.crosscheck import ERROR
from studio_core.log import redact
from studio_core.paths import StudioError
from studio_core.jsonio import sha256_file
from studio_core.project import Project, create_project, stage_def


def copy_example_doc(rel: str, project_dir: Path, slug: str) -> Path:
    src = EXAMPLE_DIR / rel
    dst = project_dir / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix == ".json":
        doc = json.loads(src.read_text(encoding="utf-8"))
        doc["meta"]["project"] = slug
        if "script_hash" in doc and (project_dir / "script/script.json").is_file():
            doc["script_hash"] = sha256_file(project_dir / "script/script.json")
        dst.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    else:
        shutil.copy(src, dst)
    return dst


def run_stage(p: Project, stage: str, edit=None) -> None:
    """Copy the example's outputs for a stage into the project, optionally edit them, then start and finish it."""
    for out in stage_def(stage)["outputs"]:
        if out["path"] != "project.json":
            copy_example_doc(out["path"], p.dir, p.slug)
    if edit:
        edit(p.dir)
    p.start(stage)
    p.done(stage, None)


def edit_json(path: Path, fn) -> None:
    doc = json.loads(path.read_text())
    fn(doc)
    path.write_text(json.dumps(doc, indent=2))


class ProjectLifecycleTests(unittest.TestCase):
    slug = "test-film"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-test-"))
        patcher = mock.patch.object(project_mod, "PROJECTS_DIR", self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = create_project(self.slug, "Test Film", "make a test film", 30, "vertical")

    def to_script_gate(self, first_listen_edit=None) -> Project:
        p = Project(self.dir)
        run_stage(p, "topic")
        p.approve("topic", None)
        for stage in ("research", "story", "script", "script_qc"):
            run_stage(p, stage)
        run_stage(p, "first_listen", first_listen_edit)
        return p

    def to_style(self, style_edit=None) -> Project:
        p = self.to_script_gate()
        p.approve("script", None)
        run_stage(p, "storyboard")
        p.approve("storyboard", None)
        run_stage(p, "style", style_edit)
        return p

    def test_new_project_is_valid_with_brief_done(self):
        p = Project(self.dir)
        self.assertEqual(p.state("brief")["status"], "done")
        self.assertEqual(p.data["brief"]["resolution"], {"width": 1080, "height": 1920})
        self.assertEqual(set(p.data["approvals"]), {"topic", "script", "storyboard", "style", "final"})
        runnable, awaiting = p.next_stages()
        self.assertEqual(runnable, ["topic"])
        self.assertEqual(awaiting, [])
        for sub in ("research/sources", "story", "script/variants", "storyboard/contact_sheets", "plans", "render/frames", "logs"):
            self.assertTrue((self.dir / sub).is_dir(), sub)

    def test_duplicate_slug_rejected(self):
        with self.assertRaises(StudioError):
            create_project(self.slug, "Again", "again", 30, "vertical")

    def test_duration_must_be_in_range(self):
        for bad in (10, 901):
            with self.subTest(duration=bad), self.assertRaises(StudioError):
                create_project(f"d{bad}", "D", "d", bad, "vertical")
        create_project("d45", "D", "d", 45, "vertical")

    def test_research_blocked_until_topic_approved(self):
        p = Project(self.dir)
        run_stage(p, "topic")
        self.assertEqual(p.next_stages(), ([], ["topic"]))
        self.assertEqual(p.stage_label("topic"), "Requires approval")
        with self.assertRaises(StudioError) as ctx:
            p.start("research")
        self.assertIn("topic", str(ctx.exception))

    def test_start_scaffolds_skeleton(self):
        p = Project(self.dir)
        scaffolded = p.start("topic")
        self.assertIn("research/topic.json", scaffolded)
        doc = json.loads((self.dir / "research/topic.json").read_text())
        self.assertEqual(doc["meta"]["project"], self.slug)
        self.assertEqual(p.stage_label("topic"), "Running")

    def test_done_rejects_missing_or_invalid_outputs(self):
        p = Project(self.dir)
        run_stage(p, "topic")
        p.approve("topic", None)
        p.start("research")
        with self.assertRaises(StudioError):  # report.md missing
            p.done("research", None)
        (self.dir / "research/report.md").write_text("# report")
        (self.dir / "research/claims.json").write_text(json.dumps({"meta": {}}))
        with self.assertRaises(StudioError):  # invalid json document
            p.done("research", None)

    def test_topic_gate_approval_and_invalidation(self):
        p = Project(self.dir)
        run_stage(p, "topic")
        p.approve("topic", "looks good")
        p.save()
        p = Project(self.dir)
        self.assertEqual(p.gate_status("topic"), "approved")
        self.assertEqual(p.stage_label("topic"), "Completed")
        self.assertIn("research", p.next_stages()[0])
        edit_json(self.dir / "research/topic.json", lambda d: d.__setitem__("selection_rationale", "Changed after approval, by hand."))
        self.assertEqual(p.gate_status("topic"), "void")
        self.assertTrue(any("edited since done" in f for f in p.stage_flags("topic")))
        self.assertNotIn("research", p.next_stages()[0])

    def test_script_gate_needs_script_qc_and_first_listen(self):
        p = Project(self.dir)
        run_stage(p, "topic")
        p.approve("topic", None)
        for stage in ("research", "story", "script"):
            run_stage(p, stage)
        with self.assertRaises(StudioError) as ctx:
            p.approve("script", None)
        self.assertIn("script_qc", str(ctx.exception))
        self.assertNotIn("script", p.next_stages()[1])
        run_stage(p, "script_qc")
        run_stage(p, "first_listen")
        self.assertIn("script", p.next_stages()[1])
        p.approve("script", None)
        self.assertEqual(p.gate_status("script"), "approved")

    def test_script_gate_refuses_failed_first_listen(self):
        def fail(project_dir):
            edit_json(project_dir / "script/first_listen.json", lambda d: d.update(verdict="fail", rewrite_required=True))
        p = self.to_script_gate(first_listen_edit=fail)
        with self.assertRaises(StudioError) as ctx:
            p.approve("script", None)
        self.assertIn("verdict is 'fail'", str(ctx.exception))

    def test_stale_script_review_blocks_first_listen(self):
        p = Project(self.dir)
        run_stage(p, "topic")
        p.approve("topic", None)
        for stage in ("research", "story", "script"):
            run_stage(p, stage)

        def stale(project_dir):
            edit_json(project_dir / "script/first_listen.json", lambda d: d.__setitem__("script_hash", "1" * 64))
        with self.assertRaises(StudioError) as ctx:
            run_stage(p, "first_listen", stale)
        self.assertIn("first_listen_stale", str(ctx.exception))

    def test_style_gate_not_required_for_house_style(self):
        p = self.to_style()
        self.assertEqual(p.gate_status("style"), "not_required")
        self.assertEqual(p.stage_label("style"), "Completed")
        self.assertEqual(p.blockers("characters"), [])

    def test_style_gate_required_for_major_change(self):
        def major(project_dir):
            edit_json(project_dir / "design/style.json", lambda d: d.update(deviation="major", approval_required=True))
        p = self.to_style(major)
        self.assertEqual(p.gate_status("style"), "pending")
        self.assertEqual(p.stage_label("style"), "Requires approval")
        self.assertIn("style", p.next_stages()[1])
        self.assertTrue(any("style" in r for r in p.blockers("characters")))
        p.approve("style", None)
        self.assertEqual(p.blockers("characters"), [])

    def test_final_gate_requires_passing_qc(self):
        p = Project(self.dir)
        with self.assertRaises(StudioError):
            p.approve("final", None)

    def test_upstream_change_marks_downstream_stale(self):
        p = Project(self.dir)
        run_stage(p, "topic")
        p.approve("topic", None)
        run_stage(p, "research")
        run_stage(p, "story")
        self.assertEqual(p.stage_flags("story"), [])
        (self.dir / "research/report.md").write_text("# edited")
        self.assertTrue(any("stale" in f for f in p.stage_flags("story")))

    def test_fail_reset_and_timing(self):
        p = Project(self.dir)
        p.start("topic")
        p.fail("topic", "model refused")
        self.assertEqual(p.state("topic")["status"], "failed")
        self.assertEqual(p.stage_label("topic"), "Failed")
        p.reset("topic")
        self.assertEqual(p.state("topic")["status"], "pending")
        self.assertEqual(p.state("topic")["attempts"], 1)
        run_stage(p, "topic")
        row = next(r for r in p.timing() if r["stage"] == "topic")
        self.assertEqual(row["attempts"], 2)
        self.assertGreaterEqual(row["seconds"], 0)


class CrossCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-xc-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        shutil.copytree(EXAMPLE_DIR, self.tmp / "p")
        self.dir = self.tmp / "p"

    def edit(self, rel, fn):
        edit_json(self.dir / rel, fn)

    def codes(self):
        _, issues = Project(self.dir).validate()
        return {i.code for i in issues if i.level == ERROR}

    def test_baseline_has_no_errors(self):
        self.assertEqual(self.codes(), set())

    def test_uncovered_sentence_is_an_error(self):
        def drop(doc):
            scene = doc["scenes"][0]
            scene["beats"] = [b for b in scene["beats"] if "s01.2" not in b["sentence_ids"]]
        self.edit("storyboard/storyboard.json", drop)
        self.assertIn("storyboard_uncovered_sentence", self.codes())

    def test_storyboard_beat_estimates(self):
        self.edit("storyboard/storyboard.json", lambda d: d["scenes"][0]["beats"][0].update(est_start_s=3.0, est_end_s=2.0))
        self.assertIn("storyboard_beat_time_order", self.codes())

    def test_storyboard_beat_overrun_is_a_warning(self):
        self.edit("storyboard/storyboard.json", lambda d: d["scenes"][0]["beats"][-1].update(est_end_s=99.0))
        _, issues = Project(self.dir).validate()
        self.assertIn("storyboard_beat_time_overrun", {i.code for i in issues if i.level != ERROR})
        self.assertNotIn("storyboard_beat_time_overrun", self.codes())

    def test_timeline_gap_is_an_error(self):
        self.edit("plans/timeline.json", lambda d: d["scenes"][1].__setitem__("frame_start", d["scenes"][1]["frame_start"] + 1))
        self.assertIn("timeline_gap", self.codes())

    def test_shot_gap_is_an_error(self):
        def gap(doc):
            doc["scenes"][-1]["shots"][-1]["end_s"] -= 1.0
        self.edit("plans/shots.json", gap)
        self.assertIn("shots_coverage", self.codes())

    def test_qc_pass_with_unrendered_scenes_is_an_error(self):
        def make_pass(doc):
            doc["verdict"] = "pass"
            for c in doc["checks"]:
                c["status"] = "pass"
        self.edit("qc/qc_report.json", make_pass)
        self.assertIn("qc_pass_with_failed_scenes", self.codes())

    def test_unknown_environment_is_an_error(self):
        self.edit("storyboard/storyboard.json", lambda d: d["scenes"][0]["environment"].__setitem__("ref", "nowhere"))
        self.assertIn("env_missing", self.codes())

    def test_script_edit_makes_reviews_stale(self):
        self.edit("script/script.json", lambda d: d["segments"][0]["sentences"][0].__setitem__("text", "Drop a hammer and a feather together."))
        self.assertTrue({"script_quality_stale", "first_listen_stale"} <= self.codes())

    def test_unverified_ledger_claim_in_script_is_an_error(self):
        self.edit("research/claims.json", lambda d: (d.__setitem__("status", "in_progress"), d["claims"][0].__setitem__("needs_verification", True)))
        self.assertIn("script_claim_unverified", self.codes())

    def test_speculation_must_be_hedged(self):
        self.edit("research/claims.json", lambda d: d["claims"][1].__setitem__("kind", "speculation"))
        self.assertIn("script_claim_speculation", self.codes())

    def test_script_claim_pointing_nowhere_is_an_error(self):
        self.edit("script/script.json", lambda d: d["claims"][0].__setitem__("ledger_id", "lc99"))
        self.assertIn("script_claim_unknown_ledger", self.codes())

    def test_topic_selection_must_be_a_candidate(self):
        self.edit("research/topic.json", lambda d: d.__setitem__("selected_id", "t0099"))
        self.assertIn("topic_selected_unknown", self.codes())

    def test_first_listen_must_cover_every_sentence(self):
        self.edit("script/first_listen.json", lambda d: d["sentences"].pop())
        self.assertIn("first_listen_coverage", self.codes())

    def test_overlapping_captions_are_an_error(self):
        self.edit("edit/captions.json", lambda d: d["chunks"][1].__setitem__("start_s", d["chunks"][0]["start_s"]))
        self.assertIn("captions_overlap", self.codes())

    def test_vfx_past_scene_end_is_an_error(self):
        self.edit("plans/vfx.json", lambda d: d["scenes"][2]["effects"][0].__setitem__("end_s", 30.0))
        self.assertIn("vfx_overrun", self.codes())

    def test_music_in_unknown_scene_is_an_error(self):
        self.edit("sound/music.json", lambda d: d["tracks"][0].__setitem__("start_scene", "s09"))
        self.assertIn("music_unknown_scene", self.codes())

    def test_preview_manifest_must_be_kind_preview(self):
        self.edit("render/preview.json", lambda d: d.__setitem__("kind", "final"))
        self.assertIn("render_kind", self.codes())

    def test_preview_review_pass_needs_rendered_preview(self):
        def make_pass(doc):
            doc["verdict"] = "pass"
            for c in doc["checks"]:
                c["status"] = "pass"
        self.edit("qc/preview_review.json", make_pass)
        self.assertIn("qc_pass_with_failed_scenes", self.codes())


class SecretTests(unittest.TestCase):
    def test_redaction_of_env_values_and_key_patterns(self):
        with mock.patch.dict(os.environ, {"SOME_API_KEY": "supersecretvalue123"}):
            out = redact("calling with supersecretvalue123 and xi-api-key: abcdef123456 and sk_" + "a" * 24)
        self.assertNotIn("supersecretvalue123", out)
        self.assertNotIn("abcdef123456", out)
        self.assertNotIn("a" * 24, out)

    def test_event_log_stays_valid_json_after_redaction(self):
        from studio_core.log import event

        tmp = Path(tempfile.mkdtemp(prefix="studio-ev-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        event(tmp, "note", message="calling with xi-api-key: abcdef123456")
        line = (tmp / "logs" / "events.jsonl").read_text().strip()
        record = json.loads(line)
        self.assertNotIn("abcdef123456", line)
        self.assertEqual(record["event"], "note")

    def test_doctor_never_prints_key(self):
        from studio_core.doctor import check_secrets

        with mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": "sk_testvalue_do_not_print_1234"}):
            detail = check_secrets()[0].detail
        self.assertNotIn("sk_testvalue", detail)
        self.assertIn("environment", detail)


if __name__ == "__main__":
    unittest.main()
