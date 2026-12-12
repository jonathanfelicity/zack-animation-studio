import copy
import json
import unittest

from helpers import EXAMPLE_DIR

from studio_core import crosscheck


def load(name):
    return json.loads((EXAMPLE_DIR / name).read_text(encoding="utf-8"))


class GeneratedAudioRegistryTest(unittest.TestCase):
    """Studio-generated audio (a `generated` recipe block) needs no registry entry; third-party audio does."""

    def docs(self, sound, music, monetized=False):
        project = load("project.json")
        project["brief"]["monetized"] = monetized
        data = {"project": project, "sound": sound, "music": music, "timeline": load("plans/timeline.json")}
        return crosscheck.Docs(project_dir=EXAMPLE_DIR, data=data, paths={})

    def codes(self, issues, code):
        return [i for i in issues if i.code == code]

    def test_generated_cues_and_tracks_are_not_flagged(self):
        sound, music = load("sound/sound.json"), load("sound/music.json")
        self.assertTrue(all("generated" in c for c in sound["cues"]))
        d = self.docs(sound, music, monetized=True)
        self.assertEqual(self.codes(crosscheck.check_sound(d), "sound_unregistered"), [])
        self.assertEqual(self.codes(crosscheck.check_music(d), "music_unregistered"), [])

    def test_third_party_audio_still_needs_registration(self):
        sound, music = copy.deepcopy(load("sound/sound.json")), copy.deepcopy(load("sound/music.json"))
        sound["cues"][0].pop("generated")
        music["tracks"][0].pop("generated", None)
        d = self.docs(sound, music, monetized=True)
        self.assertEqual(len(self.codes(crosscheck.check_sound(d), "sound_unregistered")), 1)
        unreg = self.codes(crosscheck.check_music(d), "music_unregistered")
        self.assertEqual(len(unreg), 1)
        self.assertEqual(unreg[0].level, crosscheck.ERROR)  # monetized → error


if __name__ == "__main__":
    unittest.main()
