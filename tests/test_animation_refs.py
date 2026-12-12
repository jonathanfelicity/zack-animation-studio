import copy
import json
import unittest

from helpers import EXAMPLE_DIR

from studio_core import crosscheck


def load(name):
    return json.loads((EXAMPLE_DIR / name).read_text(encoding="utf-8"))


class AnimationRefsTest(unittest.TestCase):
    """Placements and constraint tracks must name characters, hands and objects the storyboard has."""

    def issues(self, anim):
        d = crosscheck.Docs(project_dir=EXAMPLE_DIR, data={"animation": anim, "storyboard": load("storyboard/storyboard.json")}, paths={})
        return crosscheck.check_animation_refs(d)

    def test_example_is_clean(self):
        self.assertEqual(self.issues(load("plans/animation.json")), [])

    def test_seeded_bad_references_are_caught(self):
        anim = copy.deepcopy(load("plans/animation.json"))
        s01 = anim["scenes"][0]
        held = [t for t in s01["tracks"] if t["type"] == "constraint"]
        held[0]["constraint"]["parent"] = "astronaut.hand_R"   # not in s01
        held[1]["constraint"]["parent"] = "theo.hand_X"        # no such hand
        held[1]["target"] = "wrench"                           # not a storyboard object
        s04 = anim["scenes"][3]
        copy_pl = next(p for p in s04["placements"] if "copy_of" in p)
        copy_pl["copy_of"] = "anvil"
        codes = sorted(i.code for i in self.issues(anim))
        self.assertEqual(codes, ["anim_constraint_parent", "anim_constraint_parent", "anim_constraint_target", "anim_copy_unknown"])


if __name__ == "__main__":
    unittest.main()
