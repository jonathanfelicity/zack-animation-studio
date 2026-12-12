"""Phase 8: `studio.py resume` diagnosis, `studio.py deliver` gating and packaging, production report costs.

All projects here are temp copies of the example. The final-gate approval recorded in the delivery test is a
test fixture inside a temp folder, never a real project's approval.
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

from helpers import EXAMPLE_DIR

import studio  # noqa: E402  (scripts/pipeline is on sys.path via helpers)
from studio_core import delivery, production_report, recovery, schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
from studio_core.paths import StudioError  # noqa: E402
from studio_core.project import Project  # noqa: E402


def tiny_png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = zlib.compress(b"\x00\x1e\x21\x26")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def copy_example(tmp: Path) -> Path:
    dest = tmp / "demo"
    shutil.copytree(EXAMPLE_DIR, dest)
    return dest


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="resume-"))
        self.dir = copy_example(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_interrupted(self) -> None:
        p = Project(self.dir)
        p.start("script", force=True)
        p.done("script", None)
        p.start("render", force=True)  # running, then the machine died
        p.start("sound", force=True)
        p.fail("sound", "ducking pass crashed")
        p.save()
        script = load_json(self.dir / "script/script.json")
        script["meta"]["notes"] = "edited after done"
        write_json_atomic(self.dir / "script/script.json", script)
        render = load_json(self.dir / "render/render.json")
        sc = render["scenes"][0]
        sc.update(status="rendering", frames_rendered=10)
        write_json_atomic(self.dir / "render/render.json", render)
        frames = self.dir / sc["frames_dir"]
        frames.mkdir(parents=True)
        for n in range(1, 11):
            (frames / f"{n:04d}.png").write_bytes(tiny_png())
        (frames / "0011.png").write_bytes(b"")  # Blender placeholder left by a killed render

    def test_diagnoses_interrupted_project_without_changing_it(self):
        self.make_interrupted()
        before = sha256_file(self.dir / "project.json")
        diag = recovery.diagnose(Project(self.dir))
        kinds = {(f["kind"], f["stage"]) for f in diag["findings"]}
        self.assertIn(("stage_running", "render"), kinds)
        self.assertIn(("stage_failed", "sound"), kinds)
        self.assertIn(("stage_stale", "script"), kinds)
        render = next(f for f in diag["findings"] if f["kind"] == "render_incomplete")
        self.assertEqual(render["scene_id"], "s01")
        self.assertIn("zero-byte placeholders 11", render["detail"])
        self.assertEqual(render["frames"]["good"], 10)
        self.assertEqual(render["commands"], ["uv run scripts/rendering/render_scene.py --project demo-hammer-feather --scene s01 --kind final"])
        self.assertFalse(any(f.get("scene_id") == "s02" for f in diag["findings"]))  # not started is not interrupted
        self.assertEqual(sha256_file(self.dir / "project.json"), before)

    def test_cli_json(self):
        self.make_interrupted()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = studio.main(["resume", str(self.dir), "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["slug"], "demo-hammer-feather")
        self.assertTrue(any(f["kind"] == "render_incomplete" for f in data["findings"]))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="deliver-"))
        self.dir = copy_example(self.tmp)
        self.out = self.tmp / "output"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_complete(self, approve: bool = True, verdict: str = "pass_with_warnings") -> Project:
        d = self.dir
        edit = load_json(d / "edit/edit.json")
        video = d / edit["outputs"][0]["file"]
        subprocess.run([shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=108x192:rate=30:duration=1",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(video)], check=True)
        edit["outputs"][0]["status"] = "done"
        write_json_atomic(d / "edit/edit.json", edit)
        srt = d / edit["captions"]["srt_file"]
        srt.parent.mkdir(parents=True, exist_ok=True)
        srt.write_text("1\n00:00:00,250 --> 00:00:02,700\nDrop a hammer and a feather\n", encoding="utf-8")
        render = load_json(d / "render/render.json")
        for sc in render["scenes"]:
            sc.update(status="done", frames_rendered=sc["frames_expected"])
        write_json_atomic(d / "render/render.json", render)
        qc = load_json(d / "qc/qc_report.json")
        blocker_status = "pass" if verdict != "fail" else "fail"
        qc.update(verdict=verdict, deliverable=edit["outputs"][0]["file"], deliverable_sha256=sha256_file(video),
                  checks=[{"id": "aspect_resolution", "category": "aspect", "severity": "blocker", "status": blocker_status, "automated": True, "detail": "test"},
                          {"id": "manual_review_pending", "category": "data", "severity": "major", "status": "warn", "automated": True, "detail": "test"}],
                  summary="test fixture", recommendations=["Human review required: the user watches the full video before the final gate."])
        write_json_atomic(d / "qc/qc_report.json", qc)
        p = Project(d)
        p.start("qc", force=True)
        p.done("qc", "test")
        if approve:
            p.approve("final", "test approval inside a temp test project")
        p.save()
        return Project(d)

    def test_refuses_without_final_approval(self):
        p = self.make_complete(approve=False)
        with self.assertRaises(StudioError) as cm:
            delivery.deliver(p, self.out)
        self.assertIn("final gate is 'pending'", str(cm.exception))
        self.assertFalse((self.out / "final").exists())

    def test_refuses_failed_qc(self):
        p = Project(self.dir)
        problems = delivery.readiness_problems(p)
        self.assertTrue(any("QC verdict is 'fail'" in x for x in problems))
        self.assertTrue(any("QC blockers not passed" in x for x in problems))

    def test_delivers_complete_project_with_manifest(self):
        p = self.make_complete()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = studio.main(["deliver", str(self.dir), "--output-root", str(self.out)])
        self.assertEqual(rc, 0, buf.getvalue())
        dest = self.out / "final" / "demo-hammer-feather"
        manifest = load_json(dest / "manifest.json")
        self.assertEqual(schemas.validate(manifest, "delivery"), [])
        self.assertIs(manifest["published"], False)
        roles = {f["role"] for f in manifest["files"]}
        self.assertTrue({"video", "captions", "credits", "qc_report", "production_report", "research", "production_data"} <= roles)
        for f in manifest["files"]:
            self.assertEqual(sha256_file(dest / f["path"]), f["sha256"], f["path"])
        video = next(f for f in manifest["files"] if f["role"] == "video")
        self.assertEqual(video["sha256"], manifest["qc"]["deliverable_sha256"])
        credits = (dest / "CREDITS.md").read_text(encoding="utf-8")
        self.assertIn("# Credits: The Hammer and the Feather", credits)
        self.assertIn("lc01", credits)
        self.assertTrue((self.out / "reports" / "demo-hammer-feather.md").is_file())
        self.assertEqual(Project(self.dir).state("final")["status"], "done")
        self.assertIn("Nothing was uploaded", buf.getvalue())
        with self.assertRaises(StudioError):  # a second delivery needs --replace
            delivery.deliver(Project(self.dir), self.out)
        delivery.deliver(Project(self.dir), self.out, replace=True)
        self.assertEqual(len(list((self.out / "final").glob("demo-hammer-feather.previous-*"))), 1)

    def test_refuses_when_video_changed_after_qc(self):
        p = self.make_complete()
        video = self.dir / load_json(self.dir / "qc/qc_report.json")["deliverable"]
        with open(video, "ab") as fh:
            fh.write(b"\0")
        with self.assertRaises(StudioError) as cm:
            delivery.deliver(p, self.out)
        self.assertIn("changed after QC", str(cm.exception))


class ProductionReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="report-"))
        self.dir = copy_example(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_costs_and_report(self):
        logs = self.dir / "logs"
        logs.mkdir(exist_ok=True)
        lines = [
            {"ts": now_iso(), "service": "elevenlabs", "operation": "tts_with_timestamps", "scene": "s01", "units": 78, "unit": "characters", "estimated_credits": 78, "status": "ok", "request_id": "r1"},
            {"ts": now_iso(), "service": "elevenlabs", "operation": "tts_with_timestamps", "scene": "s02", "units": 79, "unit": "characters", "estimated_credits": 79, "status": "error", "request_id": "r2"},
            {"ts": now_iso(), "service": "elevenlabs", "operation": "tts_with_timestamps", "scene": "s02", "units": 79, "unit": "characters", "estimated_credits": 79, "status": "ok", "request_id": "r3"},
        ]
        (logs / "costs.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\nnot json\n", encoding="utf-8")
        data = production_report.build(Project(self.dir))
        self.assertEqual(len(data["costs"]), 1)
        c = data["costs"][0]
        self.assertEqual((c["calls"], c["ok_calls"], c["failed_calls"], c["units_ok"], c["estimated_credits"]), (3, 2, 1, 157.0, 236.0))
        self.assertEqual(len(data["cost_log_problems"]), 1)
        out = self.tmp / "output"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(studio.main(["report", str(self.dir), "--full", "--output-root", str(out)]), 0)
        md = (out / "reports" / "demo-hammer-feather.md").read_text(encoding="utf-8")
        self.assertIn("| elevenlabs | characters | 3 (2 / 1) | 157 | 236 |", md)
        self.assertTrue((self.dir / "production_report.md").is_file())
        with contextlib.redirect_stdout(io.StringIO()) as j:
            studio.main(["report", str(self.dir), "--json"])
        self.assertEqual(json.loads(j.getvalue())["costs"][0]["units_ok"], 157.0)


if __name__ == "__main__":
    unittest.main()
