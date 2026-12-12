from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "captions"))

import build_captions as bc  # noqa: E402

from studio_core import schemas  # noqa: E402
from studio_core.crosscheck import ERROR  # noqa: E402
from studio_core.project import Project  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "captions_alignment_synthetic.json"
SRT_LINE = re.compile(r"^(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> (\d{2}):(\d{2}):(\d{2}),(\d{3})$")


def words(text: str, step: float = 0.3) -> list[bc.Word]:
    return [bc.Word(t, "s01.1", "s01", i * step, i * step + step * 0.8) for i, t in enumerate(text.split())]


class ExampleCopyMixin:
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-cap-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        shutil.copytree(EXAMPLE_DIR, self.tmp / "p")
        self.dir = self.tmp / "p"
        (self.dir / "edit" / "captions.json").unlink()

    def run_builder(self, *extra: str) -> dict:
        with contextlib.redirect_stdout(io.StringIO()):
            code = bc.main([str(self.dir), *extra])
        self.assertEqual(code, 0)
        return json.loads((self.dir / "edit" / "captions.json").read_text())

    def caption_issues(self, level=ERROR):
        schema_errors, issues = Project(self.dir).validate()
        self.assertNotIn("captions", schema_errors)
        return [i for i in issues if i.level == level and "captions" in i.docs]


class EstimateModeTests(ExampleCopyMixin, unittest.TestCase):
    def test_estimate_validates_with_no_caption_errors(self):
        doc = self.run_builder("--estimate")
        self.assertEqual(schemas.validate(doc, "captions"), [])
        self.assertEqual(doc["source"], "script_estimate")
        self.assertEqual(self.caption_issues(), [])
        self.assertEqual(self.caption_issues("warning"), [])

    def test_chunks_respect_max_words_and_cover_every_sentence(self):
        doc = self.run_builder("--estimate")
        max_words = doc["style"]["max_words"]
        self.assertLessEqual(max(len(c["text"].split()) for c in doc["chunks"]), max_words)
        script = json.loads((self.dir / "script" / "script.json").read_text())
        for seg in script["segments"]:
            for sent in seg["sentences"]:
                shown = " ".join(c["text"] for c in doc["chunks"] if c["sentence_id"] == sent["id"])
                self.assertEqual(shown, sent["text"], sent["id"])

    def test_words_join_to_text_and_sit_inside_their_chunk(self):
        doc = self.run_builder("--estimate")
        for c in doc["chunks"]:
            self.assertEqual(" ".join(w["w"] for w in c["words"]), c["text"])
            for w in c["words"]:
                self.assertGreaterEqual(w["start_s"], c["start_s"] - 1e-6)
                self.assertLessEqual(w["end_s"], c["end_s"] + 1e-6)

    def test_srt_matches_chunks(self):
        doc = self.run_builder("--estimate")
        srt = (self.dir / "edit" / "captions" / "captions.srt").read_text()
        blocks = srt.strip("\n").split("\n\n")
        self.assertEqual(len(blocks), len(doc["chunks"]))
        for i, (block, chunk) in enumerate(zip(blocks, doc["chunks"]), 1):
            index, times, text = block.split("\n")
            self.assertEqual(int(index), i)
            m = SRT_LINE.match(times)
            self.assertIsNotNone(m, times)
            h, mi, s, ms, h2, mi2, s2, ms2 = map(int, m.groups())
            self.assertAlmostEqual(h * 3600 + mi * 60 + s + ms / 1000, chunk["start_s"], delta=0.0005)
            self.assertAlmostEqual(h2 * 3600 + mi2 * 60 + s2 + ms2 / 1000, chunk["end_s"], delta=0.0005)
            self.assertEqual(text, chunk["text"])
        self.assertNotIn("\r", srt)

    def test_srt_time_format(self):
        self.assertEqual(bc.srt_time(0.25), "00:00:00,250")
        self.assertEqual(bc.srt_time(3725.0049), "01:02:05,005")

    def test_rerun_keeps_manual_position_overrides(self):
        doc = self.run_builder("--estimate")
        doc["chunks"][2]["position_override_y_pct"] = 30
        (self.dir / "edit" / "captions.json").write_text(json.dumps(doc, indent=2))
        again = self.run_builder("--estimate")
        self.assertEqual(again["chunks"][2].get("position_override_y_pct"), 30)
        self.assertEqual(again["meta"]["revision"], doc["meta"]["revision"] + 1)


class ChunkingRuleTests(unittest.TestCase):
    def texts(self, sentence: str, max_words: int = 4, max_chars: int = 22) -> list[str]:
        return [c.text for c in bc.chunk_sentence(words(sentence), max_words, max_chars)]

    def test_numbers_stay_with_their_units(self):
        cases = {
            "It falls at 9.8 metres per second every second.": "9.8 metres per second",
            "Jupiter is about 140,000 kilometres wide.": "140,000 kilometres",
            "Clouds sit at minus 110 degrees Celsius up there.": "minus 110 degrees Celsius",
            "Two hundred kilometres down the pressure soars.": "Two hundred kilometres",
            "Winds reach 600 km/h near the top.": "600 km/h",
        }
        for sentence, group in cases.items():
            with self.subTest(sentence=sentence):
                self.assertTrue(any(group in t for t in self.texts(sentence)), self.texts(sentence))

    def test_no_caption_ends_on_a_weak_word(self):
        for sentence in ["Drop a hammer and a feather at the same time.", "Gravity pulls on everything the same way.",
                         "Air was the only thing holding the feather back."]:
            for text in self.texts(sentence)[:-1]:
                with self.subTest(text=text):
                    self.assertNotIn(bc.norm(text.split()[-1]), bc.WEAK_ENDINGS)

    def test_punctuation_breaks(self):
        self.assertEqual(self.texts("On Earth, the feather loses."), ["On Earth,", "the feather loses."])

    def test_long_pause_forces_a_break(self):
        ws = words("red green blue")
        ws[2].start += 1.0
        ws[2].end += 1.0
        self.assertEqual([c.text for c in bc.chunk_sentence(ws, 4, 22)], ["red green", "blue"])
        nums = words("about two hundred")
        nums[2].start += 1.0
        nums[2].end += 1.0
        self.assertEqual(len(bc.chunk_sentence(nums, 4, 22)), 2)

    def test_frame_snapping_and_no_overlap(self):
        chunks = bc.chunk_sentence(words("alpha beta gamma delta epsilon zeta eta theta", 0.21), 2, 22)
        bc.time_chunks(chunks, 30, 1000)
        for a, b in zip(chunks, chunks[1:]):
            self.assertLessEqual(a.end_f, b.start_f)
            self.assertGreater(a.end_f, a.start_f)


class AlignmentTests(ExampleCopyMixin, unittest.TestCase):
    def test_parser_reads_synthetic_alignment(self):
        doc = json.loads(FIXTURE.read_text())
        got = bc.alignment_words(doc, "Drop a hammer, now.")
        self.assertEqual([w for w, _, _ in got], ["Drop", "a", "hammer,", "now."])
        self.assertAlmostEqual(got[0][1], 0.0)
        self.assertAlmostEqual(got[0][2], 0.28)
        self.assertAlmostEqual(got[2][1], 0.43)
        self.assertAlmostEqual(got[2][2], 0.87)
        self.assertAlmostEqual(got[3][2], 1.19)

    def test_parser_falls_back_to_normalized_alignment(self):
        doc = json.loads(FIXTURE.read_text())
        doc["alignment"]["characters"] = list("XXXX a hammer, now.")[: len(doc["alignment"]["characters"])]
        got = bc.alignment_words(doc, "Drop a hammer, now.")
        self.assertEqual(got[0][0], "Drop")

    def test_pronunciation_substitution_maps_to_script_words(self):
        script_words = [(w, "s01.1") for w in "It hit −180 °C fast.".split()]
        spoken = []
        t = 0.0
        for w in "It hit minus one hundred eighty degrees Celsius fast.".split():
            spoken.append((w, t, t + 0.2))
            t += 0.25
        spans, ratio = bc.map_script_words(script_words, spoken)
        self.assertEqual(len(spans), 5)
        self.assertAlmostEqual(spans[2][0], spoken[2][1])   # '−180' starts with 'minus'
        self.assertAlmostEqual(spans[3][1], spoken[7][2])   # '°C' ends with 'Celsius'
        self.assertAlmostEqual(spans[4][0], spoken[8][1])
        self.assertGreaterEqual(ratio, 0.6)

    def write_synthetic_alignments(self):
        narration = json.loads((self.dir / "narration" / "narration.json").read_text())
        for seg in narration["segments"]:
            chars = list(seg["text_sent"])
            step = seg["duration_s"] / len(chars)
            doc = {"alignment": {"characters": chars,
                                 "character_start_times_seconds": [round(i * step, 4) for i in range(len(chars))],
                                 "character_end_times_seconds": [round((i + 1) * step, 4) for i in range(len(chars))]}}
            path = self.dir / seg["alignment_file"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(doc))

    def test_alignment_mode_end_to_end(self):
        self.write_synthetic_alignments()
        doc = self.run_builder()
        self.assertEqual(doc["source"], "elevenlabs_alignment")
        self.assertEqual(self.caption_issues(), [])
        timeline = json.loads((self.dir / "plans" / "timeline.json").read_text())
        s02 = timeline["scenes"][1]
        first_s02 = next(c for c in doc["chunks"] if c["scene_id"] == "s02")
        expected = (s02["frame_start"] - 1) / timeline["fps"] + s02["audio"]["offset_s"]
        self.assertAlmostEqual(first_s02["words"][0]["start_s"], expected, delta=0.001)

    def test_missing_alignment_falls_back_to_estimate_and_says_so(self):
        doc = self.run_builder()
        self.assertEqual(doc["source"], "script_estimate")
        self.assertIn("no alignment file", doc["meta"]["notes"])


if __name__ == "__main__":
    unittest.main()
