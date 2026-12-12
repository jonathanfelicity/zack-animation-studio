"""Phase 4 tools: storyboard.md generator, ffmpeg contact-sheet grids, blocking stills, style sheet."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "storyboard"))
sys.path.insert(0, str(ROOT / "scripts" / "rendering"))

import frames as fr  # noqa: E402
import grid  # noqa: E402
import render_md  # noqa: E402
import style_sheet  # noqa: E402

BLENDER = Path("/Applications/Blender.app/Contents/MacOS/Blender")
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
HAVE_BLENDER = BLENDER.exists()
HAVE_FFMPEG = Path(FFMPEG).exists()
PY = sys.executable


def pixel(png: Path, x: int, y: int) -> str:
    out = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-i", str(png), "-vf", f"crop=1:1:{x}:{y},format=rgb24",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return out.hex().upper()


def close(hex_a: str, hex_b: str, tol: int = 2) -> bool:
    a = [int(hex_a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(hex_b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return all(abs(x - y) <= tol for x, y in zip(a, b))


class ExampleProjectMixin:
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-board-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = self.tmp / "zz-board-test"
        shutil.copytree(EXAMPLE_DIR, self.dir)


class RenderMarkdownTest(ExampleProjectMixin, unittest.TestCase):
    def run_md(self) -> str:
        out = subprocess.run([PY, str(ROOT / "scripts" / "storyboard" / "render_md.py"), "--project", str(self.dir)],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return (self.dir / "storyboard" / "storyboard.md").read_text(encoding="utf-8")

    def test_board_follows_template_and_is_deterministic(self):
        text = self.run_md()
        self.assertEqual(text, self.run_md())
        sb = json.loads((self.dir / "storyboard" / "storyboard.json").read_text())
        self.assertTrue(text.startswith(f"# Storyboard: {sb['title']}\n"))
        rev = sb["meta"]["revision"]
        self.assertIn(f"**For approval** · vertical 1080×1920 · 30 fps · 4 scenes · est. 30.9 s · revision {rev}", text)
        self.assertIn("**Places:** backyard-lawn (s01–s02), moon-surface (s03–s04)", text)
        self.assertIn("**Characters:** theo; astronaut ✱ (new)", text)  # theo is in assets/characters/
        for scene in sb["scenes"]:
            self.assertIn(f"## {scene['id']} · {scene['title']} ·", text)
            for beat in scene["beats"]:
                self.assertIn(f"**{beat['id']}**", text)
        for row in ("Where", "Who", "Camera", "Light & colour", "Effects", "Sound", "Out", "Build", "Assets"):
            self.assertEqual(text.count(f"| **{row}** |"), 4, row)
        self.assertIn(f"revision {rev + 1}", text)  # the decision prompt offers the next revision
        self.assertNotIn("contact_sheets/", text)  # no image link until a sheet exists

    def test_links_existing_contact_sheet_and_escapes_pipes(self):
        sheets = self.dir / "storyboard" / "contact_sheets"
        sheets.mkdir(parents=True, exist_ok=True)
        (sheets / "blocking_s02.png").write_bytes(b"png")
        sb_path = self.dir / "storyboard" / "storyboard.json"
        sb = json.loads(sb_path.read_text())
        sb["scenes"][0]["environment"]["description"] = "Lawn | fence"
        sb_path.write_text(json.dumps(sb))
        text = self.run_md()
        self.assertIn("![s02 blocking stills](contact_sheets/blocking_s02.png)", text)
        self.assertNotIn("blocking_s01.png", text)
        self.assertIn("Lawn \\| fence", text)

    def test_helpers(self):
        self.assertEqual(render_md.scene_ranges(["s01", "s02", "s04", "s05", "s07"]), "s01–s02, s04–s05, s07")
        self.assertEqual(render_md.effect_text({"type": "ghost_trail", "description": "Ghost Trail: three copies."}),
                         "Ghost Trail: three copies")
        self.assertEqual(render_md.lower_first("In front of Theo"), "in front of Theo")
        self.assertEqual(render_md.lower_first("UFO lands"), "UFO lands")


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class GridTest(unittest.TestCase):
    def test_rows_with_different_lengths(self):
        tmp = Path(tempfile.mkdtemp(prefix="studio-grid-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        imgs = []
        for i, color in enumerate(("red", "green", "blue")):
            p = tmp / f"{i}.png"
            subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={color}:s=90x160",
                            "-frames:v", "1", str(p)], check=True)
            imgs.append(p)
        out = grid.compose_rows([imgs[:2], imgs[2:]], tmp / "sheet.png", (45, 80), pad=5)
        info = fr.inspect_png(out)
        self.assertEqual((info["width"], info["height"]), (2 * 55, 2 * 90))
        self.assertTrue(close(pixel(out, 80, 40), "008000"))  # second cell of row 1 is green (scaling may round)
        self.assertTrue(close(pixel(out, 80, 130), grid.GRAPHITE.replace("0x", "")))  # empty cell is filled
        single = grid.compose_rows([[imgs[0]]], tmp / "one.png", (45, 80), pad=5)
        self.assertEqual(fr.inspect_png(single)["width"], 55)


@unittest.skipUnless(HAVE_BLENDER and HAVE_FFMPEG, "Blender and ffmpeg needed")
class BlockingTest(ExampleProjectMixin, unittest.TestCase):
    def test_example_storyboard_blocking_sheets(self):
        out = subprocess.run([PY, str(ROOT / "scripts" / "blender" / "blocking.py"), "--project", str(self.dir)],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        sheets = self.dir / "storyboard" / "contact_sheets"
        sb = json.loads((self.dir / "storyboard" / "storyboard.json").read_text())
        stills = []
        for scene in sb["scenes"]:
            for beat in scene["beats"]:
                info = fr.inspect_png(sheets / "beats" / f"{beat['id']}.png")
                self.assertTrue(info["ok"], beat["id"])
                self.assertEqual((info["width"], info["height"]), (540, 960))
                stills.append(sheets / "beats" / f"{beat['id']}.png")
            sheet = fr.inspect_png(sheets / f"blocking_{scene['id']}.png")
            self.assertEqual((sheet["width"], sheet["height"]), (len(scene["beats"]) * 556, 976))
        board = fr.inspect_png(sheets / "blocking_board.png")
        self.assertEqual((board["width"], board["height"]), (2 * 282, 4 * 492))
        self.assertEqual(fr.detect_black(stills, ffmpeg=FFMPEG), [])
        # the label band (bottom 20%) is dark; the frame above it is not one flat colour
        band = pixel(sheets / "beats" / "s01.b1.png", 270, 940)
        self.assertTrue(all(int(band[i:i + 2], 16) < 60 for i in (0, 2, 4)), band)
        # the markdown board now links the sheets
        subprocess.run([PY, str(ROOT / "scripts" / "storyboard" / "render_md.py"), "--project", str(self.dir)], check=True,
                       capture_output=True)
        self.assertIn("contact_sheets/blocking_s03.png", (self.dir / "storyboard" / "storyboard.md").read_text())


@unittest.skipUnless(HAVE_BLENDER and HAVE_FFMPEG, "Blender and ffmpeg needed")
class StyleSheetTest(ExampleProjectMixin, unittest.TestCase):
    def test_swatches_match_hex_and_markdown_lists_roles(self):
        out = subprocess.run([PY, str(ROOT / "scripts" / "storyboard" / "style_sheet.py"), "--project", str(self.dir)],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        png = self.dir / "design" / "style_sheet.png"
        info = fr.inspect_png(png)
        self.assertEqual((info["width"], info["height"]), (style_sheet.SHEET_W, style_sheet.SHEET_H))
        style = json.loads((self.dir / "design" / "style.json").read_text())
        house = style_sheet.house_palette(ROOT / "config" / "house-style.md")
        sw = style_sheet.swatches(style, house)
        self.assertEqual(len(house), 6)
        for i, s in enumerate(sw):
            x, y = 60 + (i % 5) * (184 + 46) + 92, 210 + (i // 5) * (184 + 140) + 92
            self.assertTrue(close(pixel(png, x, y), s["hex"]), f"{s['name']}: {pixel(png, x, y)} vs {s['hex']}")
        md = (self.dir / "design" / "style_sheet.md").read_text()
        self.assertIn("| Accent | Ember Orange `#FF6A2B` |", md)
        self.assertIn("| Intensity (0–10) | 4 | 4 | 7 | 3 |", md)
        self.assertIn("style_sheet.png", md)


if __name__ == "__main__":
    unittest.main()
