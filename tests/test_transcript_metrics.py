import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "research"))
sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))

import transcript_metrics as tm  # noqa: E402

PUNCTUATED = """\
[00:00.0–00:02.0] We're running out of water. By 2030,
[00:02.0–00:04.0] we need more. [Music]
[00:04.5–00:06.0] Rain keeps falling.
"""

ROLLING = """\
[00:00.0–00:02.0] we are ranking strange planets
[00:02.0–00:02.0] >> [music]
[00:02.0–00:03.0] >> first there is this place
[00:02.0–00:03.0] >> first there is this place
[00:03.0–00:04.0] first there is this place
[00:05.0–00:06.0] which is very hot
"""


class TranscriptMetricsTest(unittest.TestCase):
    def test_punctuated_transcript(self):
        m = tm.measure(tm.parse_transcript(PUNCTUATED))
        self.assertEqual(m["sentences_basis"], "punctuation")
        self.assertEqual(m["sentences"], 3)
        self.assertEqual(m["first_sentence"], "We're running out of water.")
        self.assertEqual(m["words"], 13)
        self.assertAlmostEqual(m["spoken_duration_s"], 6.0)
        self.assertAlmostEqual(m["words_per_second"], round(13 / 6.0, 2))
        self.assertEqual(m["non_speech_tags"], ["Music"])
        self.assertAlmostEqual(m["longest_pause_s"], 0.5)

    def test_rolling_duplicates_and_speaker_marks_are_removed(self):
        lines = tm.parse_transcript(ROLLING)
        speech = [ln["speech"] for ln in lines if ln["speech"]]
        self.assertEqual(speech, ["we are ranking strange planets", "first there is this place", "which is very hot"])
        m = tm.measure(lines)
        self.assertEqual(m["words"], 14)
        self.assertEqual(m["sentences_basis"], "estimated_from_pauses")
        self.assertEqual(m["sentences"], 2)

    def test_no_speech(self):
        m = tm.measure(tm.parse_transcript("[00:00.0–00:05.0] [Music]\n"))
        self.assertEqual(m["words"], 0)
        self.assertEqual(m["non_speech_tags"], ["Music"])

    def test_missing_transcript_is_a_clear_error(self):
        with self.assertRaises(tm.StudioError):
            tm.resolve_transcript("ref9999")


if __name__ == "__main__":
    unittest.main()
