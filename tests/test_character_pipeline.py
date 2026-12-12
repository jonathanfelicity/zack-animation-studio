"""Character pipeline (docs/decisions/0008): spec checks without Blender, then one headless MPFB build.

The build test runs scripts/blender/build_character.py --id theo --no-renders into a temporary folder
(about 40 s on the M5) and opens the saved .blend in a second Blender process to check that it is a
self-contained, rigged, expressive asset. It is skipped when Blender or the MPFB extension is missing.
"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

sys.path.insert(0, str(ROOT / "scripts" / "blender"))
from charbuild import spec  # noqa: E402  (pure Python: no bpy import)

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
MPFB_DIR = Path.home() / "Library/Application Support/Blender/5.2/extensions/user_default/mpfb"
HAVE_MPFB = Path(BLENDER).exists() and MPFB_DIR.is_dir()
BUILD = ROOT / "scripts" / "blender" / "build_character.py"


class SpecTest(unittest.TestCase):
    def setUp(self):
        self.doc, self.build, self.sha = spec.load("theo")

    def bad(self, mutate, needle):
        doc, build = copy.deepcopy(self.doc), copy.deepcopy(self.build)
        mutate(doc, build)
        with self.assertRaises(spec.SpecError) as cm:
            spec.check(doc, build)
        self.assertIn(needle, str(cm.exception))

    def test_age_macro_matches_makehuman_anchors(self):
        for age, macro in ((1, 0.0), (11, 0.1875), (25, 0.5), (90, 1.0)):
            self.assertAlmostEqual(spec.age_to_macro(age), macro)
        self.assertAlmostEqual(spec.age_to_macro(28), 0.5 + 3 / 65 * 0.5)
        with self.assertRaises(spec.SpecError):
            spec.age_to_macro(95)

    def test_theo_resolves_with_defaults(self):
        self.assertEqual(self.build["generator"], "mpfb")
        self.assertEqual(len(self.sha), 64)
        self.assertIn("leg_scale", self.build["stylise"])
        self.assertEqual({c["id"] for c in self.build["clips"]}, {"idle", "walk", "talk"})
        self.assertIn(self.doc["appearance"]["default_wardrobe"], self.build["wardrobes"])

    def test_rejections(self):
        self.bad(lambda d, b: b.update(generator="charmorph"), "CharMorph adapter is not built")
        self.bad(lambda d, b: b["stylise"].update(head_scale=1.6), "stylise.head_scale")
        self.bad(lambda d, b: b["stylise"].update(leg_scale=0.7), "stylise.leg_scale")
        self.bad(lambda d, b: b["body"].update(weight=1.4), "body.weight")
        self.bad(lambda d, b: b["wardrobes"].update(tuxedo={"assets": [{"mpfb": "x"}]}), "not a wardrobe")
        self.bad(lambda d, b: b["wardrobes"]["utility_jacket"]["assets"][0]["recolour"].append({"name": "r", "to": "#FFFFFF"}),
                 "needs 'to' and 'parts' or 'from'")
        self.bad(lambda d, b: b["wardrobes"]["utility_jacket"]["assets"][0]["recolour"].append(
            {"name": "r", "parts": [0], "to": "orange"}), "must be #RRGGBB")
        self.bad(lambda d, b: b["clips"].append({"id": "x", "source": "mixamo-download", "action": "A"}), "unknown source")
        self.bad(lambda d, b: b["clips"].append(dict(b["clips"][0])), "duplicate clip id")
        self.bad(lambda d, b: d["appearance"].update(default_wardrobe="spacesuit_white"), "has no build.wardrobes entry")

    def test_clip_sources_exist_and_are_registered(self):
        reg = {a["id"]: a for a in json.loads((ROOT / "assets" / "registry.json").read_text())["assets"]}
        for sid, (path, bone_map, fps) in spec.CLIP_SOURCES.items():
            self.assertTrue((ROOT / path).is_file(), path)
            self.assertTrue((ROOT / bone_map).is_file(), bone_map)
            self.assertIn(sid, reg, f"{sid} must be in assets/registry.json before use")
            self.assertEqual(reg[sid]["path"], path)
            self.assertIn(reg[sid]["license"]["commercial_use"], ("allowed", "not_allowed", "unknown"))
            self.assertGreater(fps, 0)

    def test_retarget_maps_are_consistent(self):
        for f in sorted((ROOT / "config" / "retarget").glob("*.json")):
            m = json.loads(f.read_text())
            targets = [t for _, t in m["bones"]] if isinstance(m["bones"], list) else list(m["bones"].values())
            self.assertEqual(len(targets), len(set(targets)), f"{f.name}: a target control is mapped twice")
            for b in m.get("align_exclude", []):
                self.assertIn(b, targets, f"{f.name}: align_exclude {b} is not a mapped target")
            for tgt in m.get("twist_refs", {}):
                self.assertIn(tgt, targets, f"{f.name}: twist_refs {tgt} is not a mapped target")
            self.assertTrue(m["meta"].get("tested"), f"{f.name}: meta.tested must say whether it was run")

    def test_expression_recipes_cover_the_house_keys(self):
        recipes = spec.expression_recipes()
        house = json.loads((ROOT / "assets" / "characters" / "theo" / "character.json").read_text())["rig"]["shape_keys"]
        self.assertFalse(set(house) - set(recipes), "every house expression key needs a recipe")
        for name, r in recipes.items():
            if name != "vis_rest":  # the rest viseme is the neutral mouth on purpose
                self.assertTrue(r["units"], name)
            self.assertTrue(all(isinstance(w, (int, float)) for w in r["units"].values()), name)


@unittest.skipUnless(HAVE_MPFB, "Blender or the MPFB extension is not installed")
class MpfbBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="charbuild-test-"))
        cls.proc = subprocess.run(["uv", "run", str(BUILD), "--id", "theo", "--no-renders", "--out", str(cls.tmp)],
                                  capture_output=True, text=True, timeout=600, cwd=ROOT)
        rep = cls.tmp / "build_report.json"
        cls.report = json.loads(rep.read_text()) if rep.exists() else None

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_build_succeeds_and_measures_to_house_proportions(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout[-3000:] + self.proc.stderr[-3000:])
        self.assertEqual(self.report["status"], "ok")
        for k in ("head_height_m", "hand_length_m", "hip_height_m", "eye_width_m", "expression_keys"):
            self.assertTrue(self.report["checks"][k]["ok"], (k, self.report["checks"][k]))
        self.assertEqual(self.report["rig"]["bones"], 930)

    def test_clips_are_grounded(self):
        self.assertEqual(set(self.report["clips"]), {"idle", "walk", "talk"})
        for cid, c in self.report["clips"].items():
            self.assertEqual(c["missing_pairs"], [], cid)
            self.assertLess(abs(c["feet"]["clip_lowest_m"]), 0.05, (cid, c["feet"]))
            self.assertLess(abs(c["feet"]["rest_lowest_m"]), 0.02, (cid, c["feet"]))

    def test_saved_asset_is_self_contained_and_rigged(self):
        blend = self.tmp / "theo.blend"
        self.assertTrue(blend.is_file())
        probe = self.tmp / "probe.py"
        probe.write_text(
            "import bpy, json, sys\n"
            "rig = bpy.data.objects['theo__rig']; body = bpy.data.objects['theo__body']\n"
            "coll = bpy.data.collections['CHAR_theo']\n"
            "kb = body.data.shape_keys.key_blocks\n"
            "dg = bpy.context.evaluated_depsgraph_get()\n"
            "def verts():\n"
            "    dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg); me = ev.to_mesh()\n"
            "    out = [v.co.copy() for v in me.vertices]; ev.to_mesh_clear(); return out\n"
            "a = verts(); kb['smile'].value = 1.0; bpy.context.view_layer.update(); b = verts()\n"
            "moved = max((p - q).length for p, q in zip(a, b))\n"
            "missing = [i.filepath for i in bpy.data.images if i.source == 'FILE' and not i.packed_file\n"
            "           and not __import__('os').path.exists(bpy.path.abspath(i.filepath))]\n"
            "print('PROBE ' + json.dumps({'asset': coll.asset_data is not None, 'props': sorted(k for k in rig.keys() if k.startswith('studio_')),\n"
            "  'actions': sorted(a.name for a in bpy.data.actions), 'smile_moved_m': moved, 'missing_images': missing,\n"
            "  'rest': rig.animation_data is None or rig.animation_data.action is None}))\n")
        proc = subprocess.run([BLENDER, "--background", "--factory-startup", str(blend), "--python-exit-code", "1",
                               "--python", str(probe)], capture_output=True, text=True, timeout=120)
        line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("PROBE ")), None)
        self.assertIsNotNone(line, proc.stdout[-2000:] + proc.stderr[-2000:])
        got = json.loads(line[6:])
        self.assertTrue(got["asset"], "CHAR_theo must be marked as an asset")
        self.assertTrue({"studio_character", "studio_spec_sha256", "studio_clips"} <= set(got["props"]), got["props"])
        self.assertEqual(len(got["actions"]), 3, got["actions"])
        self.assertGreater(got["smile_moved_m"], 0.002, "the smile key must visibly move the face")
        self.assertEqual(got["missing_images"], [], "textures must sit next to the .blend")
        self.assertTrue(got["rest"], "the asset must be saved in its rest pose")


if __name__ == "__main__":
    unittest.main()
