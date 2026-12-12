"""Phase 7 editing: caption overlay renderer and FFmpeg assembler.

Pure helpers run everywhere. The ffmpeg tests need ffmpeg/ffprobe; the end-to-end test also needs
Blender (it renders a real caption overlay). Run alone with:

    uv run python -m unittest discover -s tests -p 'test_editing.py'
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "captions"))
sys.path.insert(0, str(ROOT / "scripts" / "editing"))

import assemble as asm  # noqa: E402
import render_overlay as ro  # noqa: E402

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, sha256_file, write_json_atomic  # noqa: E402

STUDIO = load_json(ROOT / "config" / "studio.json")
FFMPEG = STUDIO["tools"]["ffmpeg"]
FFPROBE = STUDIO["tools"]["ffprobe"]
BLENDER = STUDIO["tools"]["blender"]
HAVE_FFMPEG = Path(FFMPEG).is_file() and Path(FFPROBE).is_file()
HAVE_BLENDER = Path(BLENDER).is_file()


def ff(*args: str, cwd: Path | None = None) -> None:
    subprocess.run([FFMPEG, "-v", "error", "-y", *args], check=True, cwd=cwd)


def count_frames(path: Path) -> int:
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
    return int(out.strip().split(",")[0])


def pixel(video: Path, frame_index: int, x: int, y: int) -> tuple[int, int, int]:
    out = subprocess.run([FFMPEG, "-v", "error", "-i", str(video), "-vf",
                          f"select=eq(n\\,{frame_index}),scale=in_color_matrix=bt709:in_range=tv,format=rgb24,crop=1:1:{x}:{y}",
                          "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return tuple(out[:3])  # type: ignore[return-value]


# ----- pure helpers ----------------------------------------------------------------------------------

class OverlayPlanningTests(unittest.TestCase):
    def test_chunk_frame_range_uses_frame_start_times(self):
        self.assertEqual(ro.chunk_frame_range(0.25, 1.23, 30, 900), (9, 37))   # t=0.2667 … t=1.2
        self.assertEqual(ro.chunk_frame_range(1.23, 2.21, 30, 900), (38, 67))  # no shared frame with the previous chunk
        self.assertEqual(ro.chunk_frame_range(0.0, 0.5, 30, 10), (1, 10))      # clamped to the programme

    def test_active_word_holds_through_gaps_and_clears_after_last_word(self):
        words = [{"w": "a", "start_s": 1.0, "end_s": 1.2}, {"w": "b", "start_s": 1.5, "end_s": 1.8}]
        self.assertEqual(ro.active_word(words, 0.95), -1)
        self.assertEqual(ro.active_word(words, 1.1), 0)
        self.assertEqual(ro.active_word(words, 1.35), 0)
        self.assertEqual(ro.active_word(words, 1.6), 1)
        self.assertEqual(ro.active_word(words, 1.85), -1)

    def test_plan_frames_pop_in_and_highlight(self):
        chunk = {"id": "c001", "start_s": 0.0, "end_s": 0.5, "text": "Two words",
                 "words": [{"w": "Two", "start_s": 0.05, "end_s": 0.25}, {"w": "words", "start_s": 0.25, "end_s": 0.4}]}
        frames, warnings = ro.plan_frames([chunk], 30, 20, pop_in=True, highlight=True)
        self.assertEqual(warnings, [])
        self.assertEqual(frames[0], (0, -1, 0.96))     # t_mid 0.0167: lead-in before the first word, 96 % pop
        self.assertEqual(frames[1], (0, 0, 0.98))      # t_mid 0.05: first word active, 98 % pop
        self.assertEqual(frames[2], (0, 0, 1.0))
        self.assertEqual(frames[9], (0, 1, 1.0))       # t_mid 0.3167 → second word
        self.assertEqual(frames[13], (0, -1, 1.0))     # t_mid 0.45 ≥ last end 0.4 → hold without highlight
        self.assertIsNone(frames[15])                   # after the chunk

    def test_plan_frames_without_highlight_or_pop(self):
        chunk = {"id": "c001", "start_s": 0.1, "end_s": 0.3, "text": "Hi there", "words": [{"w": "Hi", "start_s": 0.1, "end_s": 0.2}, {"w": "there", "start_s": 0.2, "end_s": 0.3}]}
        frames, _ = ro.plan_frames([chunk], 30, 12, pop_in=False, highlight=False)
        self.assertEqual({f for f in frames if f}, {(0, -1, 1.0)})

    def test_token_map_tolerates_punctuation_and_mismatch(self):
        self.assertEqual(ro.token_map("On Earth, the", [{"w": "On"}, {"w": "Earth,"}, {"w": "the"}]), [0, 1, 2])
        self.assertEqual(ro.token_map("In 1971, an", [{"w": "1971"}, {"w": "an"}]), [1, 2])
        self.assertIsNone(ro.token_map("Hello world", [{"w": "Goodbye"}]))

    def test_wrap_tokens_balances_two_lines(self):
        tokens = "Gravity pulls on everything".split()
        lines, overflow = ro.wrap_tokens(tokens, 18, 2)
        self.assertEqual([[tokens[i] for i in li] for li in lines], [["Gravity", "pulls"], ["on", "everything"]])
        self.assertFalse(overflow)
        self.assertEqual(ro.wrap_tokens("short one".split(), 18, 2), ([[0, 1]], False))
        _, overflow = ro.wrap_tokens(["Supercalifragilisticexpialidocious"], 18, 2)
        self.assertTrue(overflow)

    def test_transparent_png_writer_and_header_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "e.png"
            ro.png_rgba_transparent(p, 6, 4)
            self.assertEqual(ro.png_info(p), (6, 4, 6))
            if HAVE_FFMPEG:
                out = subprocess.run([FFMPEG, "-v", "error", "-i", str(p), "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True, check=True).stdout
                self.assertEqual(out, b"\x00" * (6 * 4 * 4))
            p.write_bytes(p.read_bytes()[:-12])
            self.assertIsNone(ro.png_info(p))  # truncated: no IEND


class AssemblerHelperTests(unittest.TestCase):
    def test_frame_ranges(self):
        self.assertEqual(asm.frame_ranges([1, 2, 3, 7, 9, 10]), "0001–0003, 0007, 0009–0010")

    def test_scan_frames_reports_missing_empty_and_extra(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for n in list(range(1, 8)) + [9, 10, 12]:
                (d / f"{n:04d}.png").write_bytes(b"x" if n != 5 else b"")
            start, errors = asm.scan_frames(d, 10, 1)
            self.assertEqual(start, 1)
            self.assertIn("missing frames 0008 (1 of 10)", errors[0])
            self.assertIn("zero-byte frames 0005", errors[1])
            self.assertIn("0012", errors[2])

    def test_scan_frames_accepts_global_numbering(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for n in range(169, 175):
                (d / f"{n:04d}.png").write_bytes(b"x")
            self.assertEqual(asm.scan_frames(d, 6, 169), (169, []))

    def test_transitions_from_storyboard(self):
        timeline = {"scenes": [{"id": "s01", "post_roll_s": 0.35, "pre_roll_s": 0.25}, {"id": "s02", "post_roll_s": 0.35, "pre_roll_s": 0.25},
                               {"id": "s03", "post_roll_s": 0.35, "pre_roll_s": 0.25}]}
        storyboard = {"scenes": [{"id": "s01", "transition_out": {"type": "smash_cut"}}, {"id": "s02", "transition_out": {"type": "dissolve", "duration_s": 0.4}},
                                 {"id": "s03", "transition_out": {"type": "none"}}]}
        warnings: list[str] = []
        trans = asm.plan_transitions(timeline, storyboard, None, 30, warnings)
        self.assertEqual([t.type for t in trans], ["cut", "cut", "dissolve"])
        self.assertEqual(trans[2].frames, 6)
        self.assertEqual(warnings, [])
        storyboard["scenes"][1]["transition_out"]["duration_s"] = 1.0
        asm.plan_transitions(timeline, storyboard, None, 30, warnings)
        self.assertTrue(any("longer than post-roll + pre-roll" in w for w in warnings))

    def test_picture_graph_frame_total(self):
        trans = [asm.Transition("cut", 0, 0), asm.make_transition("dissolve", 0.4, 30), asm.make_transition("dip_to_black", 0.5, 30)]
        filters, label, total = asm.picture_graph([30, 40, 50], trans, 30)
        self.assertEqual((label, total), ("j2", 120))
        self.assertIn("xfade=transition=dissolve:duration=0.400000:offset=0.800000", ";".join(filters))
        self.assertIn("color=0x1E2126", ";".join(filters))

    def test_parse_ebur128_summary(self):
        text = ("[Parsed_ebur128_0 @ 0x1] Summary:\n\n  Integrated loudness:\n    I:         -14.2 LUFS\n    Threshold: -24.4 LUFS\n\n"
                "  Loudness range:\n    LRA:         3.1 LU\n    Threshold: -34.3 LUFS\n    LRA low:   -15.6 LUFS\n    LRA high:  -13.1 LUFS\n\n"
                "  True peak:\n    Peak:       -1.3 dBFS\n")
        self.assertEqual(asm.parse_ebur128(text), {"integrated_lufs": -14.2, "lra": 3.1, "true_peak_dbtp": -1.3})

    def test_mp4_top_atoms(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.mp4"
            p.write_bytes(b"\x00\x00\x00\x10ftypisom\x00\x00\x00\x00" + b"\x00\x00\x00\x08moov" + b"\x00\x00\x00\x0cmdat1234")
            self.assertEqual(asm.mp4_top_atoms(p), ["ftyp", "moov", "mdat"])

    def test_edit_schema_accepts_new_fields_and_example_validates(self):
        doc = load_json(EXAMPLE_DIR / "edit" / "edit.json")
        self.assertEqual(schemas.validate(doc, "edit"), [])
        doc = copy.deepcopy(doc)
        doc["audio"]["programme_source"] = "narration_only"
        doc["previews"] = [{"name": "vertical_1080", "file": "output/previews/x/x_vertical_1080_preview.mp4", "resolution": {"width": 540, "height": 960},
                            "fps": 30, "video_codec": "libx264", "status": "done", "ffmpeg_commands": ["ffmpeg -version"]}]
        self.assertEqual(schemas.validate(doc, "edit"), [])
        doc["audio"]["programme_source"] = "silence"
        self.assertNotEqual(schemas.validate(doc, "edit"), [])


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe not found")
class LengthPreservingTransitionTests(unittest.TestCase):
    def test_dissolve_and_dip_keep_the_programme_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            lengths = [30, 40, 50]
            for i, n in enumerate(lengths):
                ff("-f", "lavfi", "-i", f"testsrc2=s=64x112:r=30,hue=h={90 * i}", "-frames:v", str(n), "-c:v", "prores_ks", "-profile:v", "3",
                   "-pix_fmt", "yuv422p10le", str(d / f"c{i}.mov"))
            trans = [asm.Transition("cut", 0, 0), asm.make_transition("dissolve", 0.4, 30), asm.make_transition("dip_to_black", 0.5, 30)]
            filters, label, total = asm.picture_graph(lengths, trans, 30)
            args = []
            for i in range(3):
                args += ["-i", str(d / f"c{i}.mov")]
            ff(*args, "-filter_complex", ";".join(filters) + f";[{label}]format=yuv420p[v]", "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast",
               str(d / "out.mp4"))
            self.assertEqual(count_frames(d / "out.mp4"), total)
            self.assertEqual(total, 120)


# ----- end to end ------------------------------------------------------------------------------------

def make_mini_project(base: Path, slug: str = "mini-edit-test") -> Path:
    """Three 1-second scenes of flat grey frames, narration-only audio, three captions."""
    p = base / slug
    for sub in ("plans", "render", "edit", "narration/audio", "storyboard"):
        (p / sub).mkdir(parents=True, exist_ok=True)
    project = load_json(EXAMPLE_DIR / "project.json")
    project["slug"] = slug
    project["meta"]["project"] = slug
    write_json_atomic(p / "project.json", project)
    fps = 30
    scenes = []
    for i in range(3):
        sid = f"s0{i + 1}"
        scenes.append({"id": sid, "frame_start": 30 * i + 1, "frame_end": 30 * (i + 1), "duration_s": 1.0, "pre_roll_s": 0.25, "post_roll_s": 0.35,
                       "audio": {"file": f"narration/audio/{sid}.wav", "offset_s": 0.25, "duration_s": 0.4},
                       "sentences": [{"id": f"{sid}.1", "start_s": 0.25, "end_s": 0.65}]})
        ff("-f", "lavfi", "-i", f"sine=f={330 + 110 * i}:d=0.4:r=48000", "-af", "volume=-12dB", str(p / "narration" / "audio" / f"{sid}.wav"))
    timeline = load_json(EXAMPLE_DIR / "plans" / "timeline.json")
    timeline.update({"fps": fps, "total_frames": 90, "total_duration_s": 3.0, "scenes": scenes})
    timeline["meta"]["project"] = slug
    write_json_atomic(p / "plans" / "timeline.json", timeline)
    storyboard = {"scenes": [{"id": "s01", "transition_out": {"type": "dissolve", "duration_s": 0.4}},
                             {"id": "s02", "transition_out": {"type": "dip_to_black", "duration_s": 0.4}}, {"id": "s03", "transition_out": {"type": "none"}}]}
    (p / "storyboard" / "storyboard.json").write_text(json.dumps(storyboard), encoding="utf-8")  # only transition_out is read here
    for kind, rel, size in (("final", "render/render.json", "1080x1920"), ("preview", "render/preview.json", "540x960")):
        doc = load_json(EXAMPLE_DIR / rel)
        doc["meta"]["project"] = slug
        doc["scenes"] = []
        for sc in scenes:
            fdir = ("render/frames/" if kind == "final" else "render/preview/frames/") + sc["id"]
            (p / fdir).mkdir(parents=True, exist_ok=True)
            ff("-f", "lavfi", "-i", f"color=c=0x808080:s={size}:r=30", "-frames:v", "30", str(p / fdir / "%04d.png"))
            doc["scenes"].append({"scene_id": sc["id"], "status": "done", "frames_expected": 30, "frames_rendered": 30, "frames_dir": fdir,
                                  "missing_frames": [], "invalid_frames": [], "attempts": 1, "errors": []})
        write_json_atomic(p / rel, doc)
    captions = load_json(EXAMPLE_DIR / "edit" / "captions.json")
    captions["meta"]["project"] = slug
    captions["timeline_hash"] = sha256_file(p / "plans" / "timeline.json")
    captions["srt_file"] = "edit/captions/captions.srt"
    texts = [("Hello brave world", 0.2, 0.95), ("Second caption", 1.2, 1.95), ("Third one", 2.2, 2.95)]
    captions["chunks"] = []
    for i, (text, a, b) in enumerate(texts):
        toks = text.split()
        step = (b - a - 0.2) / len(toks)
        words = [{"w": w, "start_s": round(a + 0.05 + k * step, 3), "end_s": round(a + 0.05 + (k + 1) * step, 3)} for k, w in enumerate(toks)]
        captions["chunks"].append({"id": f"c00{i + 1}", "scene_id": f"s0{i + 1}", "sentence_id": f"s0{i + 1}.1", "start_s": a, "end_s": b, "text": text, "words": words})
    assert schemas.validate(captions, "captions") == []
    write_json_atomic(p / "edit" / "captions.json", captions)
    return p


@unittest.skipUnless(HAVE_FFMPEG and HAVE_BLENDER, "needs ffmpeg and Blender")
class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="studio-edit-"))
        cls.p = make_mini_project(cls.tmp)
        with contextlib.redirect_stdout(io.StringIO()):
            cls.manifest = ro.build_overlay(str(cls.p))
            cls.result = asm.assemble(str(cls.p), quiet=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_overlay_manifest_and_frames(self):
        m = self.manifest
        self.assertEqual((m["total_frames"], m["resolution"]), (90, [1080, 1920]))
        frames = sorted((self.p / m["overlay_dir"]).glob("*.png"))
        self.assertEqual(len(frames), 90)
        self.assertEqual(ro.png_info(frames[0]), (1080, 1920, 6))
        self.assertGreater(m["states"], 4)
        self.assertEqual(m["hardlinked_frames"] + m["copied_frames"], 90)

    def test_final_passes_every_check(self):
        r = self.result
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["status"], "done")
        self.assertEqual(r["programme_source"], "narration_only")
        self.assertEqual(r["measured"]["frames"], 90)
        self.assertLessEqual(abs(r["measured"]["integrated_lufs"] + 14), 1.0)
        self.assertLessEqual(r["measured"]["true_peak_dbtp"], -1.0)
        doc = load_json(self.p / "edit" / "edit.json")
        self.assertEqual(schemas.validate(doc, "edit"), [])
        self.assertEqual(doc["outputs"][0]["status"], "done")
        self.assertEqual([c.get("transition_in", {}).get("type") for c in doc["clips"]], [None, "dissolve", "dip_to_black"])
        self.assertTrue(any("overlay=0:0" in c for c in doc["ffmpeg_commands"]))
        self.assertFalse(any(str(self.p) in c for c in doc["ffmpeg_commands"]), "commands must use project-relative paths")
        self.assertIn("narration only", doc["meta"]["notes"])
        self.assertTrue((self.p / "edit" / "captions" / "mini-edit-test.srt").is_file())

    def test_caption_box_is_composited_in_the_band(self):
        video = self.p / "edit" / "mini-edit-test_vertical_1080.mp4"
        # frame 15 (t=0.5 s): caption c001 on screen. Box top padding sits above the caps at y≈1222; outside the box y=1000.
        inside = pixel(video, 15, 540, 1222)
        outside = pixel(video, 15, 540, 1000)
        self.assertLess(max(inside), 75)          # 0.3·128 + 0.7·Graphite ≈ (59, 61, 64)
        self.assertGreater(min(outside), 115)     # untouched grey (≈128)
        blank = pixel(video, 31, 540, 1222)        # frame 32 (t≈1.03 s): between captions, no box
        self.assertGreater(min(blank), 115)

    def test_preview_and_missing_frame_and_stale_overlay(self):
        with tempfile.TemporaryDirectory() as out:
            r = asm.assemble(str(self.p), preview=True, preview_dir=Path(out), quiet=True)
            self.assertEqual((r["status"], r["resolution"]), ("done", [540, 960]))
            self.assertEqual(count_frames(Path(out) / "mini-edit-test_vertical_1080_preview.mp4"), 90)
        doc = load_json(self.p / "edit" / "edit.json")
        self.assertEqual(doc["previews"][0]["status"], "done")
        # a missing frame is a hard error naming scene and range
        victim = self.p / "render" / "frames" / "s02" / "0015.png"
        saved = victim.read_bytes()
        victim.unlink()
        try:
            with self.assertRaises(asm.AssembleError) as ctx:
                asm.assemble(str(self.p), quiet=True)
            self.assertIn("s02: missing frames 0015 (1 of 30)", str(ctx.exception))
        finally:
            victim.write_bytes(saved)
        # editing captions.json after the overlay was rendered makes the overlay stale
        cpath = self.p / "edit" / "captions.json"
        original = cpath.read_bytes()
        caps = json.loads(original)
        caps["chunks"][0]["text"] = "Hello brave new"
        caps["chunks"][0]["words"][-1]["w"] = "new"
        write_json_atomic(cpath, caps)
        try:
            with self.assertRaises(asm.AssembleError) as ctx:
                asm.assemble(str(self.p), quiet=True)
            self.assertIn("caption overlay is stale", str(ctx.exception))
        finally:
            cpath.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
