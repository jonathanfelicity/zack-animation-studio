from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "qc"))

import check_script  # noqa: E402
import first_listen_packet  # noqa: E402
from studio_core import schemas  # noqa: E402
from studio_core.crosscheck import ERROR  # noqa: E402
from studio_core.jsonio import sha256_file  # noqa: E402
from studio_core.project import Project  # noqa: E402


def run(main, *args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class ProjectCopy(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-qc-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = self.tmp / "p"
        shutil.copytree(EXAMPLE_DIR, self.dir)

    def load(self, rel):
        return json.loads((self.dir / rel).read_text())

    def save(self, rel, doc):
        (self.dir / rel).write_text(json.dumps(doc, indent=2))

    def edit(self, rel, fn):
        doc = self.load(rel)
        fn(doc)
        self.save(rel, doc)

    def flags(self, report, rule=None, sentence=None):
        return [f for f in report["flags"] if (rule is None or f["rule"] == rule) and (sentence is None or f["sentence_id"] == sentence)]


class CheckerOnExampleTests(ProjectCopy):
    def test_dry_run_report_validates_and_matches_script(self):
        code, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertEqual(schemas.validate(report, "script_quality"), [])
        self.assertEqual(report["script_hash"], sha256_file(self.dir / "script/script.json"))
        m = report["metrics"]
        self.assertEqual((m["words"], m["sentences"], m["first_sentence_words"]), (75, 8, 10))
        self.assertEqual(m["estimated_duration_s"], 30.93)
        self.assertEqual(m["unsupported_claim_sentences"], 0)

    def test_year_is_flagged_minor(self):
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        year = self.flags(json.loads(out), "number_not_tts_friendly", "s03.1")
        self.assertEqual(len(year), 1)
        self.assertEqual(year[0]["severity"], "minor")
        self.assertIn("1971", year[0]["detail"])

    def test_year_with_pronunciation_is_not_flagged(self):
        self.edit("script/script.json", lambda d: d["pronunciations"].append({"term": "1971", "say_as": "nineteen seventy-one"}))
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        self.assertEqual(self.flags(json.loads(out), "number_not_tts_friendly"), [])

    def test_written_report_passes_crosscheck(self):
        code, _, _ = run(check_script.main, str(self.dir))
        self.assertEqual(code, 0)
        _, issues = Project(self.dir).validate()
        self.assertEqual([str(i) for i in issues if i.level == ERROR and "script_quality" in i.docs], [])

    def test_auto_verdict_from_flags(self):
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run", "--auto-verdict")
        self.assertEqual(json.loads(out)["verdict"], "pass_with_warnings")

    def test_new_report_is_not_a_pass_until_reviewed(self):
        (self.dir / "script/quality_report.json").unlink()
        code, _, _ = run(check_script.main, str(self.dir))
        self.assertEqual(code, 0)
        report = self.load("script/quality_report.json")
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["scored_by"], "checker_only")
        self.assertTrue(report["summary"].startswith("Automated check:"))
        self.assertEqual(report["meta"]["revision"], 1)


class CheckerRulesTests(ProjectCopy):
    def make_bad_script(self, doc):
        doc["segments"][0]["sentences"][0]["text"] = "Hey guys, today we're going to delve into gravity."
        doc["segments"][1]["sentences"][1]["text"] = (
            "Air pushes back on the feather far more than it pushes on the hammer because the feather is light and wide "
            "and the hammer is heavy and narrow so it wins."
        )
        doc["segments"][3]["sentences"][0]["text"] = "Gravity basically pulls on everything the same way."
        doc["claims"][0]["ledger_id"] = "lc99"
        del doc["claims"][1]["ledger_id"]

    def test_bad_script_flags_and_fails(self):
        self.edit("script/script.json", self.make_bad_script)
        code, out, _ = run(check_script.main, str(self.dir))
        self.assertEqual(code, 2)
        report = self.load("script/quality_report.json")
        self.assertEqual(schemas.validate(report, "script_quality"), [])
        self.assertEqual(report["verdict"], "fail")
        sev = {(f["rule"], f["sentence_id"]): f["severity"] for f in report["flags"]}
        self.assertEqual(sev[("greeting_or_cta", "s01.1")], "blocker")
        self.assertEqual(sev[("banned_phrase", "s01.1")], "major")
        self.assertEqual(sev[("too_long", "s02.2")], "major")
        self.assertEqual(sev[("filler", "s04.1")], "minor")
        ledger = [f for f in report["flags"] if f["rule"] == "claim_not_in_ledger"]
        self.assertTrue(any(f["severity"] == "blocker" and "lc99" in f["detail"] for f in ledger))
        self.assertTrue(any(f["severity"] == "major" and "c02" in f["detail"] for f in ledger))

    def test_numbers_symbols_and_uncovered_facts(self):
        def edit(doc):
            doc["segments"][1]["sentences"][0]["text"] = "On Earth, it falls 9.8 m/s faster, about 3,500 times more."
        self.edit("script/script.json", edit)
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        report = json.loads(out)
        nums = self.flags(report, "number_not_tts_friendly", "s02.1")
        self.assertEqual(nums[0]["severity"], "major")
        uncovered = self.flags(report, "claim_not_in_ledger", "s02.1")
        self.assertEqual(len(uncovered), 1)
        self.assertEqual(report["metrics"]["unsupported_claim_sentences"], 1)

    def test_low_confidence_and_speculation_must_be_hedged(self):
        self.edit("research/claims.json", lambda d: d["claims"][1].update(kind="speculation", confidence="low"))
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        hedging = self.flags(json.loads(out), "unhedged_low_confidence", "s04.1")
        self.assertGreaterEqual(len(hedging), 2)
        self.assertTrue(all(f["severity"] == "blocker" for f in hedging))

    def test_unverified_ledger_entry_is_its_own_rule(self):
        self.edit("research/claims.json", lambda d: (d.update(status="in_progress"), d["claims"][0].update(needs_verification=True)))
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        report = json.loads(out)
        self.assertEqual(schemas.validate(report, "script_quality"), [])
        unverified = self.flags(report, "claim_unverified")
        self.assertTrue(unverified and all(f["severity"] == "blocker" for f in unverified))
        self.assertEqual(report["verdict"], "fail")

    def test_missing_ledger_file(self):
        (self.dir / "research/claims.json").unlink()
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        missing = self.flags(json.loads(out), "claim_not_in_ledger")
        self.assertTrue(any("does not exist" in f["detail"] for f in missing))

    def test_repeated_transitions(self):
        def edit(doc):
            doc["segments"][3]["sentences"][0]["text"] = "But gravity pulls on everything the same way."
            doc["segments"][3]["sentences"][1]["text"] = "But air was the only thing holding the feather back."
        self.edit("script/script.json", edit)
        _, out, _ = run(check_script.main, str(self.dir), "--dry-run")
        self.assertTrue(self.flags(json.loads(out), "repeated_transition", "s04.2"))


class MergeTests(ProjectCopy):
    def test_rubric_variants_and_reviewer_flags_survive_reruns(self):
        def review(doc):
            doc["rubric"] = {k: 4 for k in doc["rubric"]}
            doc["variants"] = [{"id": "v1", "total": 32, "notes": "selected", "selected": True}]
            doc["flags"].append({"sentence_id": "s02.2", "rule": "jargon_unexplained", "severity": "minor", "detail": "reviewer note"})
        self.edit("script/quality_report.json", review)
        before = self.load("script/quality_report.json")["meta"]["revision"]
        run(check_script.main, str(self.dir))
        run(check_script.main, str(self.dir))
        report = self.load("script/quality_report.json")
        self.assertEqual(report["rubric"], {k: 4 for k in report["rubric"]})
        self.assertEqual(report["variants"][0]["id"], "v1")
        self.assertEqual(report["scored_by"], "checker_and_script_critic")
        self.assertEqual(len(self.flags(report, "jargon_unexplained")), 1)
        self.assertEqual(self.flags(report, "too_long"), [], "automated flags are recomputed, not kept")
        self.assertEqual(report["verdict"], "pass_with_warnings")
        self.assertEqual(report["meta"]["revision"], before + 2)

    def test_script_change_resets_verdict_but_keeps_rubric(self):
        self.edit("script/quality_report.json", lambda d: d.__setitem__("rubric", {k: 5 for k in d["rubric"]}))
        self.edit("script/script.json", lambda d: d["segments"][3]["sentences"][1].__setitem__("text", "Only air held the feather back."))
        code, out, _ = run(check_script.main, str(self.dir))
        report = self.load("script/quality_report.json")
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["rubric"], {k: 5 for k in report["rubric"]})
        self.assertEqual(report["script_hash"], sha256_file(self.dir / "script/script.json"))
        self.assertIn("earlier version", out)

    def test_variant_check_writes_nothing(self):
        variant = self.load("script/script.json")
        variant["variant_of"] = "v2"
        (self.dir / "script/variants").mkdir(parents=True, exist_ok=True)
        self.save("script/variants/v2.json", variant)
        before = (self.dir / "script/quality_report.json").read_bytes()
        code, out, _ = run(check_script.main, str(self.dir), "--script", "script/variants/v2.json")
        self.assertEqual(code, 0)
        self.assertIn("verdict", out)
        self.assertEqual((self.dir / "script/quality_report.json").read_bytes(), before)


class FirstListenPacketTests(ProjectCopy):
    def test_packet_holds_only_narration(self):
        code, out, _ = run(first_listen_packet.main, str(self.dir))
        self.assertEqual(code, 0)
        script = self.load("script/script.json")
        sentences = [s for seg in script["segments"] for s in seg["sentences"]]
        self.assertEqual(out.splitlines(), [f"{s['id']}\t{s['text']}" for s in sentences])
        forbidden = [script["title"]] + [c["text"] for c in script["claims"]]
        forbidden += [s.get("visual_hint", "") for s in sentences] + [s.get("delivery", "") for s in sentences]
        forbidden += [self.load("story/story.json")["central_concept"]]
        for text in filter(None, forbidden):
            self.assertNotIn(text, out)

    def test_write_template(self):
        (self.dir / "script/first_listen.json").unlink()
        code, _, _ = run(first_listen_packet.main, str(self.dir), "--write-template")
        self.assertEqual(code, 0)
        doc = self.load("script/first_listen.json")
        self.assertEqual(schemas.validate(doc, "first_listen"), [])
        self.assertEqual(doc["script_hash"], sha256_file(self.dir / "script/script.json"))
        self.assertEqual(len(doc["sentences"]), 8)
        self.assertEqual(doc["verdict"], "fail")
        code, _, err = run(first_listen_packet.main, str(self.dir), "--write-template")
        self.assertEqual(code, 1)
        self.assertIn("--force", err)

    def answers(self, **overrides):
        script = self.load("script/script.json")
        rows = [{"id": s["id"], "understood": True, "can_picture": True, "subject_clear": True, "connects": True,
                 "unnecessary_complexity": False, "pictured": "something clear"} for seg in script["segments"] for s in seg["sentences"]]
        for sid, values in overrides.items():
            next(r for r in rows if r["id"] == sid.replace("_", ".")).update(values)
        path = self.tmp / "listener.json"
        path.write_text(json.dumps({"sentences": rows, "understood_summary": "Without air, heavy and light things fall together.", "open_questions": []}))
        return path

    def test_record_clean_listen_passes(self):
        code, out, _ = run(first_listen_packet.main, str(self.dir), "--record", str(self.answers()), "--summary-matches", "yes")
        self.assertEqual(code, 0)
        doc = self.load("script/first_listen.json")
        self.assertEqual((doc["verdict"], doc["rewrite_required"]), ("pass", False))
        _, issues = Project(self.dir).validate()
        self.assertEqual([str(i) for i in issues if i.level == ERROR and "first_listen" in i.docs], [])

    def test_record_misunderstood_sentence_requires_rewrite(self):
        path = self.answers(s03_1={"understood": False, "confusion": "who is 'an astronaut'?"})
        run(first_listen_packet.main, str(self.dir), "--record", str(path), "--summary-matches", "yes")
        doc = self.load("script/first_listen.json")
        self.assertEqual((doc["verdict"], doc["rewrite_required"]), ("fail", True))
        self.assertEqual(doc["sentences"][4]["confusion"], "who is 'an astronaut'?")

    def test_record_warnings_and_summary_mismatch(self):
        run(first_listen_packet.main, str(self.dir), "--record", str(self.answers(s02_2={"can_picture": False})), "--summary-matches", "yes")
        self.assertEqual(self.load("script/first_listen.json")["verdict"], "pass_with_warnings")
        run(first_listen_packet.main, str(self.dir), "--record", str(self.answers()), "--summary-matches", "no")
        self.assertEqual(self.load("script/first_listen.json")["verdict"], "fail")

    def test_record_rejects_skipped_or_reordered_sentences(self):
        path = self.answers()
        data = json.loads(path.read_text())
        data["sentences"].reverse()
        path.write_text(json.dumps(data))
        code, _, err = run(first_listen_packet.main, str(self.dir), "--record", str(path), "--summary-matches", "yes")
        self.assertEqual(code, 1)
        self.assertIn("in order", err)


if __name__ == "__main__":
    unittest.main()
