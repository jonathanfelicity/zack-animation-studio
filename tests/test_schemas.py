from __future__ import annotations

import copy
import json
import unittest

from helpers import EXAMPLE_DIR, ROOT, STAGE_TEMPLATES

from studio_core import schemas
from studio_core.crosscheck import ERROR
from studio_core.project import Project, doc_outputs


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class SchemaTests(unittest.TestCase):
    def test_all_schemas_compile_and_resolve(self):
        names = schemas.schema_names()
        self.assertEqual(len(names), 34, names)
        for name in names:
            with self.subTest(schema=name):
                schemas.validator(name).check_schema(schemas.validator(name).schema)

    def test_stage_skeletons_validate(self):
        files = sorted(STAGE_TEMPLATES.glob("*.json"))
        self.assertTrue(files, "templates/stages is empty")
        for path in files:
            with self.subTest(template=path.name):
                self.assertEqual(schemas.validate_file(path, path.stem), [])

    def test_every_stage_schema_has_a_skeleton(self):
        schemas_used = {out["schema"] for out in doc_outputs().values()}
        missing = sorted(name for name in schemas_used if name != "project" and not (STAGE_TEMPLATES / f"{name}.json").is_file())
        self.assertEqual(missing, [], f"no skeleton in templates/stages for {missing}")

    def test_example_documents_validate(self):
        present = 0
        for key, out in doc_outputs().items():
            path = EXAMPLE_DIR / out["path"]
            if path.is_file():
                present += 1
                with self.subTest(doc=out["path"]):
                    self.assertEqual(schemas.validate_file(path, out["schema"]), [])
        self.assertEqual(present, len(doc_outputs()) - 1, "example should hold every stage document except scenes/build_report.json")

    def test_example_project_has_no_crosscheck_errors(self):
        project = Project(EXAMPLE_DIR)
        schema_errors, issues = project.validate()
        self.assertEqual(schema_errors, {})
        errors = [str(i) for i in issues if i.level == ERROR]
        self.assertEqual(errors, [])

    def test_library_entries_validate(self):
        for path in (ROOT / "assets" / "characters").glob("*/character.json"):
            with self.subTest(character=path.parent.name):
                self.assertEqual(schemas.validate_file(path, "character"), [])
        for path in (ROOT / "assets" / "environments").glob("*/environment.json"):
            with self.subTest(environment=path.parent.name):
                self.assertEqual(schemas.validate_file(path, "environment"), [])
        self.assertEqual(schemas.validate_file(ROOT / "assets" / "registry.json", "asset_registry"), [])

    def test_library_templates_validate(self):
        files = sorted((ROOT / "templates" / "library").glob("*.json"))
        self.assertEqual({f.stem for f in files}, {"topic_backlog", "reference_analysis", "analytics", "experiment"})
        for path in files:
            with self.subTest(template=path.name):
                self.assertEqual(schemas.validate_file(path, path.stem), [])


class SchemaRuleTests(unittest.TestCase):
    """Rules enforced by the schemas themselves."""

    def qc_doc(self, verdict, blocker_status):
        return {
            "meta": {"schema": "qc", "version": 1, "project": "t", "created_by": "test", "updated_at": "2026-12-12T12:00:00Z"},
            "verdict": verdict,
            "deliverable": "edit/t_vertical_1080.mp4",
            "checks": [
                {"id": "render_complete", "category": "render", "severity": "blocker", "status": blocker_status, "detail": "x"},
            ],
            "summary": "x",
        }

    def test_qc_cannot_pass_with_failed_blocker(self):
        self.assertTrue(schemas.validate(self.qc_doc("pass", "fail"), "qc"))
        self.assertTrue(schemas.validate(self.qc_doc("pass_with_warnings", "fail"), "qc"))
        self.assertTrue(schemas.validate(self.qc_doc("pass", "skipped"), "qc"))
        self.assertEqual(schemas.validate(self.qc_doc("fail", "fail"), "qc"), [])
        self.assertEqual(schemas.validate(self.qc_doc("pass", "pass"), "qc"), [])

    def test_render_done_cannot_have_missing_frames(self):
        doc = {
            "meta": {"schema": "render", "version": 1, "project": "t", "created_by": "test", "updated_at": "2026-12-12T12:00:00Z"},
            "preset": "eevee_preview", "engine": "BLENDER_EEVEE", "resolution": {"width": 1080, "height": 1920}, "fps": 30,
            "scenes": [{"scene_id": "s01", "status": "done", "frames_expected": 10, "frames_rendered": 9, "frames_dir": "render/frames/s01", "missing_frames": [7]}],
        }
        self.assertTrue(schemas.validate(doc, "render"))
        doc["scenes"][0]["missing_frames"] = []
        self.assertEqual(schemas.validate(doc, "render"), [])

    def test_rel_path_rejects_absolute_and_traversal(self):
        base = {
            "meta": {"schema": "asset_registry", "version": 1, "updated_at": "2026-12-12T12:00:00Z"},
            "assets": [{"id": "x", "type": "sfx", "path": "assets/sounds/x.wav", "source": {"name": "t"},
                        "license": {"name": "CC0-1.0", "commercial_use": "allowed", "attribution_required": False}, "added_at": "2026-12-12"}],
        }
        self.assertEqual(schemas.validate(base, "asset_registry"), [])
        for bad in ("/Users/x/a.wav", "~/a.wav", "assets/../../etc/passwd"):
            doc = copy.deepcopy(base)
            doc["assets"][0]["path"] = bad
            with self.subTest(path=bad):
                self.assertTrue(schemas.validate(doc, "asset_registry"))

    def test_datetime_format_is_enforced(self):
        doc = self.qc_doc("fail", "fail")
        doc["meta"]["updated_at"] = "yesterday"
        self.assertTrue(schemas.validate(doc, "qc"))

    def example(self, rel):
        return load(EXAMPLE_DIR / rel)

    def test_ready_ledger_cannot_hold_unverified_claims(self):
        doc = self.example("research/claims.json")
        self.assertEqual(schemas.validate(doc, "claims"), [])
        doc["claims"][0]["needs_verification"] = True
        self.assertTrue(schemas.validate(doc, "claims"))
        doc["status"] = "in_progress"
        self.assertEqual(schemas.validate(doc, "claims"), [])

    def test_established_fact_needs_a_source(self):
        doc = self.example("research/claims.json")
        doc["claims"][0]["sources"] = []
        self.assertTrue(schemas.validate(doc, "claims"))
        doc["claims"][0]["kind"] = "speculation"
        self.assertEqual(schemas.validate(doc, "claims"), [])

    def test_hooks_need_three_candidates(self):
        doc = self.example("story/hooks.json")
        doc["candidates"] = doc["candidates"][:2]
        self.assertTrue(schemas.validate(doc, "hooks"))

    def test_script_quality_cannot_pass_with_blocker_flag(self):
        doc = self.example("script/quality_report.json")
        doc["flags"][0]["severity"] = "blocker"
        self.assertTrue(schemas.validate(doc, "script_quality"))
        doc["verdict"] = "fail"
        self.assertEqual(schemas.validate(doc, "script_quality"), [])

    def test_first_listen_cannot_pass_with_misunderstood_sentence(self):
        doc = self.example("script/first_listen.json")
        doc["sentences"][3]["understood"] = False
        self.assertTrue(schemas.validate(doc, "first_listen"))
        doc["verdict"] = "fail"
        doc["rewrite_required"] = True
        self.assertEqual(schemas.validate(doc, "first_listen"), [])

    def test_major_style_change_requires_approval(self):
        doc = self.example("design/style.json")
        doc["deviation"] = "major"
        self.assertTrue(schemas.validate(doc, "style"))
        doc["approval_required"] = True
        self.assertEqual(schemas.validate(doc, "style"), [])

    def test_music_none_has_no_tracks_and_other_approaches_need_one(self):
        doc = self.example("sound/music.json")
        doc["approach"] = "none"
        self.assertTrue(schemas.validate(doc, "music"))
        doc["tracks"] = []
        self.assertEqual(schemas.validate(doc, "music"), [])
        doc["approach"] = "subtle_bed"
        self.assertTrue(schemas.validate(doc, "music"))

    def test_public_counts_cannot_carry_private_metrics(self):
        doc = load(ROOT / "templates" / "library" / "analytics.json")
        doc["snapshots"] = [{"captured_at": "2026-12-12", "source": "public_counts", "views": 1000, "avg_view_duration_s": 20}]
        self.assertTrue(schemas.validate(doc, "analytics"))
        doc["snapshots"][0]["source"] = "youtube_studio_export"
        self.assertEqual(schemas.validate(doc, "analytics"), [])
        del doc["snapshots"][0]["avg_view_duration_s"]
        doc["snapshots"][0]["source"] = "public_counts"
        self.assertEqual(schemas.validate(doc, "analytics"), [])

    def test_duration_target_range(self):
        doc = self.example("story/story.json")
        for bad in (10, 901):
            doc["target_duration_s"] = bad
            with self.subTest(duration=bad):
                self.assertTrue(schemas.validate(doc, "story"))
        doc["target_duration_s"] = 45
        self.assertEqual(schemas.validate(doc, "story"), [])

    def test_narration_ok_segment_requires_measured_duration(self):
        if not (EXAMPLE_DIR / "narration" / "narration.json").is_file():
            self.skipTest("example narration not present")
        doc = load(EXAMPLE_DIR / "narration" / "narration.json")
        del doc["segments"][0]["duration_s"]
        self.assertTrue(schemas.validate(doc, "narration"))


if __name__ == "__main__":
    unittest.main()
