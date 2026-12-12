from __future__ import annotations

import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "research"))

import backlog  # noqa: E402
import fetch_reference  # noqa: E402
import import_analytics  # noqa: E402
import ledger  # noqa: E402

from studio_core import schemas  # noqa: E402
from studio_core.paths import StudioError  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, doc) -> None:
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-research-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


class BacklogTests(TempDirTest):
    def setUp(self):
        super().setUp()
        self.path = self.tmp / "backlog.json"
        backlog.init_backlog(self.path)
        self.topic = load(EXAMPLE_DIR / "research" / "topic.json")

    def test_keywords_drop_stopwords_and_plurals(self):
        self.assertEqual(backlog.normalise_keywords("What happens if you fall into Jupiter's clouds?"), ["cloud", "fall", "jupiter"])

    def test_add_then_duplicates_are_skipped(self):
        doc = backlog.load_backlog(self.path)
        for cand in self.topic["candidates"]:
            new_id, _ = backlog.add_idea(doc, cand, "shortlisted", project="demo-hammer-feather", today="2026-12-12")
            self.assertEqual(new_id, cand["id"])
        backlog.save_backlog(doc, self.path)
        doc = backlog.load_backlog(self.path)
        self.assertEqual([e["idea"]["id"] for e in doc["ideas"]], ["t0001", "t0002"])
        self.assertEqual(doc["next_id"], 3)
        new_id, dupes = backlog.add_idea(doc, self.topic["candidates"][0], "proposed")
        self.assertIsNone(new_id)
        self.assertEqual(dupes[0]["id"], "t0001")
        self.assertEqual(len(doc["ideas"]), 2)

    def test_reworded_title_is_flagged_and_unrelated_is_not(self):
        doc = backlog.load_backlog(self.path)
        backlog.add_idea(doc, self.topic["candidates"][0], "selected")
        self.assertEqual(backlog.find_duplicates(doc, "Hammer and feather on the Moon")[0]["id"], "t0001")
        self.assertEqual(backlog.find_duplicates(doc, "Why is the ocean salty?"), [])

    def test_id_collision_gets_next_free_id(self):
        doc = backlog.load_backlog(self.path)
        backlog.add_idea(doc, self.topic["candidates"][0], "selected")
        other = copy.deepcopy(self.topic["candidates"][1])
        other["id"] = "t0001"
        new_id, _ = backlog.add_idea(doc, other, "proposed")
        self.assertEqual(new_id, "t0002")
        self.assertEqual(backlog.next_ids(doc, 2), ["t0003", "t0004"])
        backlog.save_backlog(doc, self.path)

    def test_force_adds_a_duplicate(self):
        doc = backlog.load_backlog(self.path)
        backlog.add_idea(doc, self.topic["candidates"][0], "selected")
        new_id, dupes = backlog.add_idea(doc, self.topic["candidates"][0], "parked", force=True)
        self.assertEqual(new_id, "t0002")
        self.assertTrue(dupes)

    def test_status_changes_and_rejection_needs_reason(self):
        doc = backlog.load_backlog(self.path)
        backlog.add_idea(doc, self.topic["candidates"][1], "proposed")
        with self.assertRaises(StudioError):
            backlog.set_status(doc, "t0002", "rejected")
        backlog.set_status(doc, "t0002", "rejected", reason="counterfactual needs too much hedging")
        backlog.set_status(doc, "t0002", "parked")
        backlog.save_backlog(doc, self.path)
        entry = backlog.load_backlog(self.path)["ideas"][0]
        self.assertEqual(entry["status"], "parked")
        self.assertIn("hedging", entry["rejection_reason"])
        with self.assertRaises(StudioError):
            backlog.set_status(doc, "t0099", "parked")

    def test_cli_add_and_check(self):
        topic_path = EXAMPLE_DIR / "research" / "topic.json"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(backlog.main(["--backlog", str(self.path), "add", "--topic", str(topic_path), "--project", "demo-hammer-feather"]), 0)
            self.assertEqual(backlog.main(["--backlog", str(self.path), "check-duplicate", "--text", "the hammer and the feather"]), 1)
            self.assertEqual(backlog.main(["--backlog", str(self.path), "check-duplicate", "--text", "how volcanoes form islands"]), 0)
        statuses = {e["idea"]["id"]: e["status"] for e in backlog.load_backlog(self.path)["ideas"]}
        self.assertEqual(statuses, {"t0001": "selected", "t0002": "shortlisted"})
        self.assertIn("title overlap 1.0", out.getvalue())


class LedgerTests(TempDirTest):
    def project_copy(self) -> Path:
        dst = self.tmp / "p"
        shutil.copytree(EXAMPLE_DIR, dst)
        return dst

    def test_example_summary_has_nothing_blocking(self):
        s = ledger.summarise(EXAMPLE_DIR)
        self.assertEqual(s["total"], 4)
        self.assertEqual(s["by_confidence"], {"high": 4})
        self.assertEqual(s["blocking"], [])
        self.assertEqual(s["script_claims_unlinked"], [])
        self.assertEqual(s["unused_by_script"], [])
        self.assertEqual(s["sources_without_url"], 5)

    def test_unverified_used_claim_blocks_and_unlinked_is_listed(self):
        p = self.project_copy()
        claims = load(p / "research/claims.json")
        claims["status"] = "in_progress"
        claims["claims"][0]["needs_verification"] = True
        claims["claims"][2]["confidence"] = "low"
        write(p / "research/claims.json", claims)
        script = load(p / "script/script.json")
        del script["claims"][3]["ledger_id"]
        script["claims"][1]["ledger_id"] = "lc42"
        write(p / "script/script.json", script)
        s = ledger.summarise(p)
        self.assertEqual(s["needs_verification"], ["lc01"])
        self.assertEqual(s["script_claims_unlinked"], ["c04"])
        self.assertEqual(s["script_claims_missing_ledger"], [{"script_claim": "c02", "ledger_id": "lc42"}])
        self.assertEqual(sorted(s["unused_by_script"]), ["lc02", "lc04"])
        joined = " ".join(s["blocking"])
        self.assertIn("lc01", joined)
        self.assertIn("lc03 is low confidence", joined)
        self.assertIn("lc42", joined)

    def test_add_sources_dedupes_by_url_and_links(self):
        p = self.project_copy()
        claims = load(p / "research/claims.json")
        url = "https://nssdc.gsfc.nasa.gov/planetary/lunar/apollo_15_feather_drop.html"
        claims["claims"][0]["sources"][0]["url"] = url
        claims["claims"][2]["sources"].append({"title": "Same page again", "url": url, "type": "government_agency"})
        write(p / "research/claims.json", claims)
        lib = self.tmp / "sources.json"
        result = ledger.add_sources(p, lib, link=True)
        self.assertEqual(result["added"], ["src0001"])
        entries = load(lib)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["claims"], ["demo-hammer-feather:lc01", "demo-hammer-feather:lc03"])
        updated = load(p / "research/claims.json")
        self.assertEqual(updated["source_library_ids"], ["src0001"])
        self.assertEqual(schemas.validate(updated, "claims"), [])
        again = ledger.add_sources(p, lib)
        self.assertEqual(again["added"], [])
        self.assertEqual(len(load(lib)), 1)

    def test_no_urls_writes_no_library(self):
        lib = self.tmp / "sources.json"
        result = ledger.add_sources(self.project_copy(), lib)
        self.assertEqual(result["added"], [])
        self.assertFalse(lib.exists())


class ImportAnalyticsTests(TempDirTest):
    table = FIXTURES / "youtube_studio_table_synthetic.csv"
    retention = FIXTURES / "youtube_studio_retention_synthetic.csv"

    def run_import(self, **kw):
        defaults = dict(slug="demo-hammer-feather", captured_at="2026-12-12", video_id="SYNTH00001", project_dir=EXAMPLE_DIR,
                        videos_dir=self.tmp / "videos", imports_dir=self.tmp / "imports")
        defaults.update(kw)
        return import_analytics.import_export(self.table, **defaults)

    def test_parsers(self):
        self.assertEqual(import_analytics.parse_int("1,234"), 1234)
        self.assertIsNone(import_analytics.parse_int(""))
        self.assertEqual(import_analytics.parse_duration("0:00:21"), 21.0)
        self.assertEqual(import_analytics.parse_duration("1:05"), 65.0)
        self.assertEqual(import_analytics.parse_percent("72.4%"), 72.4)
        self.assertEqual(import_analytics.parse_date("Dec 1, 2026"), "2026-12-01")
        self.assertIsNone(import_analytics.parse_date("sometime"))

    def test_import_maps_present_columns_only(self):
        result = self.run_import(retention_csv=self.retention)
        record = load(self.tmp / "videos" / "demo-hammer-feather.json")
        self.assertEqual(schemas.validate(record, "analytics"), [])
        snap = record["snapshots"][0]
        self.assertEqual(snap["views"], 1234)
        self.assertEqual(snap["avg_view_duration_s"], 21.0)
        self.assertEqual(snap["days_since_publish"], 11)
        self.assertNotIn("viewed_vs_swiped_pct", snap)
        self.assertIn("viewed_vs_swiped_pct", result["absent"])
        self.assertEqual(snap["retention_curve"][1], {"t_s": 7.2, "pct": 81.5})
        self.assertEqual(record["published_at"], "2026-12-01")
        self.assertEqual(record["attributes"]["topic_category"], "physics")
        self.assertEqual(record["attributes"]["hook_category"], "misconception_reversal")
        self.assertEqual(record["attributes"]["duration_s"], 28.8)
        self.assertTrue((self.tmp / "imports" / "demo-hammer-feather_2026-12-12.csv").is_file())
        self.assertTrue((self.tmp / "imports" / "demo-hammer-feather_2026-12-12_retention.csv").is_file())

    def test_reimport_same_day_replaces_and_new_day_appends(self):
        self.run_import()
        self.run_import()
        self.run_import(captured_at="2026-12-19")
        record = load(self.tmp / "videos" / "demo-hammer-feather.json")
        self.assertEqual([s["captured_at"] for s in record["snapshots"]], ["2026-12-12", "2026-12-19"])

    def test_ambiguous_row_and_missing_attributes_fail(self):
        with self.assertRaises(StudioError):
            self.run_import(video_id=None)
        empty_project = self.tmp / "empty"
        empty_project.mkdir()
        with self.assertRaises(StudioError) as ctx:
            self.run_import(project_dir=empty_project)
        self.assertIn("missing", str(ctx.exception))
        self.assertFalse((self.tmp / "videos" / "demo-hammer-feather.json").exists())

    def test_dry_run_writes_nothing(self):
        self.run_import(dry_run=True)
        self.assertFalse((self.tmp / "videos").exists())


class TranscriptParsingTests(unittest.TestCase):
    # "<SP>" marks the whitespace-only line YouTube puts at the start of a cue (editors strip trailing spaces).
    VTT = """WEBVTT
Kind: captions
Language: en

00:00:00.080 --> 00:00:02.629 align:start position:0%
<SP>
Uh<00:00:00.400><c> Jim,</c><00:00:00.719><c> we</c><00:00:00.880><c> copied</c>

00:00:02.629 --> 00:00:02.639 align:start position:0%
Uh Jim, we copied
<SP>

00:00:02.639 --> 00:00:06.010 align:start position:0%
Uh Jim, we copied
uh<00:00:03.040><c> penetrometer</c><00:00:03.840><c> drum.</c>
""".replace("<SP>", " ")

    def test_rolling_auto_captions_collapse_with_original_timing(self):
        rows = fetch_reference.vtt_to_timed_text(self.VTT)
        self.assertEqual(rows, [(0.08, 2.629, "Uh Jim, we copied"), (2.639, 6.01, "uh penetrometer drum.")])

    def test_caption_language_prefers_manual(self):
        info = {"subtitles": {"en-GB": [{}]}, "automatic_captions": {"en": [{}], "en-orig": [{}]}}
        self.assertEqual(fetch_reference.pick_caption_language(info, "en"), ("manual", "en-GB"))
        info["subtitles"] = {}
        self.assertEqual(fetch_reference.pick_caption_language(info, "en"), ("auto", "en"))
        self.assertIsNone(fetch_reference.pick_caption_language({"automatic_captions": {"fr": [{}]}}, "en"))

    def test_next_reference_id(self):
        tmp = Path(tempfile.mkdtemp(prefix="studio-ref-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "ref0004.json").write_text("{}")
        (tmp / "ref0002.vtt").write_text("")
        self.assertEqual(fetch_reference.next_reference_id(tmp), "ref0005")


if __name__ == "__main__":
    unittest.main()
