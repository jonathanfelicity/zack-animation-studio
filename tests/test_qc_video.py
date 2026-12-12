"""Video QC (Phase 8): seeded-defect media, project-level checks, report writing and contact sheets.

Every media test builds a real 3-second 1080×1920 H.264 file with ffmpeg and plants exactly one defect.
"""
from __future__ import annotations

import contextlib
import copy
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "qc"))
sys.path.insert(0, str(ROOT / "scripts" / "editing"))

import check_video  # noqa: E402
import project_checks as pc  # noqa: E402
from contact_sheet import make_contact_sheet  # noqa: E402
from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, write_json_atomic  # noqa: E402
from studio_core.project import Project  # noqa: E402
from video_checks import DeliverySpec, SceneWindow, run_media_checks  # noqa: E402

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
SRT = "1\n00:00:00,000 --> 00:00:01,500\nhello there\n\n2\n00:00:01,500 --> 00:00:03,000\ngeneral test\n"


def make_video(out: Path, size: str = "1080x1920", rate: int = 30, vfx: str = "", audio: str = "clean", subs: Path | None = None, freeze: tuple[int, int] | None = None) -> Path:
    """3 s test pattern; vfx is appended to the video chain; audio: clean | none | loud | gap."""
    v = f"[0:v]setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv{(',' + vfx) if vfx else ''},format=yuv420p[v0]"
    if freeze:
        v += f";[v0]split[a][b];[a][b]freezeframes=first={freeze[0]}:last={freeze[1]}:replace={freeze[0]}[v]"
    else:
        v += ";[v0]null[v]"
    cmd = [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}:duration=3"]
    maps = ["-map", "[v]"]
    if audio != "none":
        cmd += ["-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.5:duration=3:sample_rate=48000:seed=7"]
        chain = {"clean": "loudnorm=I=-14:TP=-2:LRA=7",
                 "loud": "volume=18dB",
                 "gap": "volume=enable='between(t,1.0,2.4)':volume=0,loudnorm=I=-14:TP=-2:LRA=7,aresample=48000"}[audio]
        v += f";[1:a]aformat=channel_layouts=stereo,{chain}[a]"
        maps += ["-map", "[a]"]
    if subs:
        cmd += ["-i", str(subs)]
        maps += ["-map", f"{1 if audio == 'none' else 2}:s", "-c:s", "mov_text"]
    cmd += ["-filter_complex", v] + maps + ["-c:v", "libx264", "-preset", "ultrafast", "-colorspace", "bt709", "-color_primaries", "bt709",
                                             "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart"]
    if audio != "none":
        cmd += ["-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", "-shortest"]
    subprocess.run(cmd + [str(out)], check=True)
    return out


def spec(**kw) -> DeliverySpec:
    base = dict(width=1080, height=1920, fps=30, total_frames=90,
                scenes=[SceneWindow("s01", 0.0, 1.5, 0.25), SceneWindow("s02", 1.5, 3.0, 1.75)])
    base.update(kw)
    return DeliverySpec(**base)


def by_id(checks: list[dict]) -> dict[str, dict]:
    return {c["id"]: c for c in checks}


@unittest.skipUnless(shutil.which("ffmpeg") or Path(FFMPEG).is_file(), "ffmpeg not installed")
class SeededDefectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="qc-media-"))
        srt = cls.tmp / "cues.srt"
        srt.write_text(SRT, encoding="utf-8")
        cls.clean = make_video(cls.tmp / "clean.mp4", subs=srt)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_checks(self, video: Path, sp: DeliverySpec | None = None, stem: Path | None = None) -> dict[str, dict]:
        checks, _ = run_media_checks(video, sp or spec(), "final", stem)
        for c in checks:
            self.assertEqual(schemas.validate({"meta": {"schema": "qc", "version": 1, "project": "x", "created_by": "t", "updated_at": "2026-12-12T00:00:00Z"},
                                               "verdict": "fail", "deliverable": "a.mp4", "checks": [c], "summary": "s"}, "qc"), [], c)
        return by_id(checks)

    def test_clean_file_passes_every_media_check(self):
        checks = self.run_checks(self.clean)
        bad = {k: (c["status"], c["detail"]) for k, c in checks.items() if c["status"] != "pass" and k != "sync_narration_onset"}
        self.assertEqual(bad, {})
        self.assertEqual(checks["sync_narration_onset"]["status"], "skipped")  # no narration stem given
        self.assertEqual(checks["delivery_frame_count"]["measured"]["decoded_frames"], 90)

    def test_black_segment(self):
        v = make_video(self.tmp / "black.mp4", vfx="drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,1.0,1.6)'")
        c = self.run_checks(v)["render_black_frames"]
        self.assertEqual(c["status"], "fail")
        self.assertIn("s01", c["detail"])

    def test_black_segment_inside_planned_dip_passes(self):
        v = make_video(self.tmp / "dip.mp4", vfx="drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,1.3,1.7)'")
        c = self.run_checks(v, spec(planned_dark=[(1.2, 1.8)]))["render_black_frames"]
        self.assertEqual(c["status"], "pass", c["detail"])

    def test_frozen_segment(self):
        v = make_video(self.tmp / "frozen.mp4", freeze=(30, 75))
        c = self.run_checks(v)["render_frozen"]
        self.assertEqual(c["status"], "fail", c["detail"])
        start, end, dur = c["measured"]["freezes"][0]
        self.assertAlmostEqual(start, 1.0, delta=0.05)
        self.assertGreaterEqual(dur, 1.0)

    def test_frozen_inside_planned_hold_passes(self):
        v = make_video(self.tmp / "hold.mp4", freeze=(30, 75))
        c = self.run_checks(v, spec(holds=[(0.9, 2.6)]))["render_frozen"]
        self.assertEqual(c["status"], "pass", c["detail"])

    def test_wrong_resolution(self):
        v = make_video(self.tmp / "720.mp4", size="720x1280")
        c = self.run_checks(v)["aspect_resolution"]
        self.assertEqual((c["status"], c["severity"]), ("fail", "blocker"))

    def test_25_fps(self):
        v = make_video(self.tmp / "25.mp4", rate=25)
        checks = self.run_checks(v)
        self.assertEqual((checks["delivery_fps"]["status"], checks["delivery_fps"]["severity"]), ("fail", "blocker"))
        self.assertEqual(checks["delivery_frame_count"]["status"], "fail")

    def test_silence_gap(self):
        v = make_video(self.tmp / "gap.mp4", audio="gap")
        c = self.run_checks(v)["audio_unexpected_silence"]
        self.assertEqual(c["status"], "fail", c["detail"])

    def test_silence_inside_planned_music_drop_passes(self):
        v = make_video(self.tmp / "gap2.mp4", audio="gap")
        c = self.run_checks(v, spec(planned_silence=[(0.9, 2.5)]))["audio_unexpected_silence"]
        self.assertEqual(c["status"], "pass", c["detail"])

    def test_too_loud(self):
        v = make_video(self.tmp / "loud.mp4", audio="loud")
        checks = self.run_checks(v)
        self.assertEqual(checks["audio_loudness"]["status"], "fail")
        self.assertGreater(checks["audio_loudness"]["measured"]["integrated_lufs"], -13.0)
        self.assertEqual(checks["audio_clipping"]["status"], "fail")

    def test_no_audio_stream(self):
        v = make_video(self.tmp / "mute.mp4", audio="none")
        checks = self.run_checks(v)
        self.assertEqual((checks["audio_present"]["status"], checks["audio_present"]["severity"]), ("fail", "blocker"))

    def test_narration_onsets(self):
        stem = self.tmp / "narration.wav"
        expr = r"if(between(t\,0.25\,1.2)+between(t\,1.75\,2.8)\,0.3*sin(2*PI*220*t)\,0)"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={expr}:s=48000:d=3", str(stem)], check=True)
        ok = self.run_checks(self.clean, stem=stem)["sync_narration_onset"]
        self.assertEqual(ok["status"], "pass", ok["measured"])
        late = self.run_checks(self.clean, spec(scenes=[SceneWindow("s01", 0.0, 1.5, 0.25), SceneWindow("s02", 1.5, 3.0, 1.2)]), stem)["sync_narration_onset"]
        self.assertEqual((late["status"], late["severity"]), ("fail", "blocker"))

    def test_contact_sheet_from_video_and_frames(self):
        out = make_contact_sheet(self.clean, self.tmp / "sheet.png", cols=3, every_s=1.0)
        self.assertEqual(out["tiles"], 3)
        self.assertTrue((self.tmp / "sheet.png").stat().st_size > 0)
        frames = self.tmp / "frames"
        frames.mkdir()
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(self.clean), "-vf", "scale=108:192", str(frames / "%04d.png")], check=True)
        seq = make_contact_sheet(frames, self.tmp / "seq.png", cols=5, every_n=10)
        self.assertEqual(seq["tiles"], 9)
        self.assertEqual(seq["grid"], [5, 2])


class ProjectCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="qc-project-"))
        self.dir = self.tmp / "demo"
        shutil.copytree(EXAMPLE_DIR, self.dir)
        self.project = Project(self.dir)
        self.ctx = pc.load_context(self.project)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ctx_with(self, key: str, doc: dict) -> pc.QCContext:
        docs = dict(self.ctx.docs)
        docs[key] = doc
        return pc.QCContext(self.project, docs)

    def write_srt(self, text: str) -> None:
        srt = self.dir / load_json(self.dir / "edit/edit.json")["captions"]["srt_file"]
        srt.parent.mkdir(parents=True, exist_ok=True)
        srt.write_text(text, encoding="utf-8")

    def script_srt(self, short_first: bool = False) -> str:
        words = [s["text"] for seg in self.ctx.doc("script")["segments"] for s in seg["sentences"]]
        cues, t = [], 0.25
        for n, line in enumerate(words, 1):
            dur = 0.2 if (short_first and n == 1) else 3.0
            cues.append(f"{n}\n00:00:{int(t):02d},{int(t % 1 * 1000):03d} --> 00:00:{int(t + dur):02d},{int((t + dur) % 1 * 1000):03d}\n{line}\n")
            t += dur + 0.3
        return "\n".join(cues)

    def test_missing_srt_is_a_blocker_on_short_form(self):
        c = by_id(pc.captions_checks(self.ctx, 28.8))["captions_present"]
        self.assertEqual((c["status"], c["severity"]), ("fail", "blocker"))
        self.assertIn("SRT", c["detail"])

    def test_srt_checks(self):
        self.write_srt(self.script_srt())
        (self.dir / "edit/captions/overlay").mkdir(parents=True, exist_ok=True)
        (self.dir / "edit/captions/overlay/0001.png").write_bytes(b"x")
        checks = by_id(pc.captions_checks(self.ctx, 40.0))
        self.assertEqual(checks["captions_srt_valid"]["status"], "pass")
        self.assertEqual(checks["captions_text"]["status"], "pass", checks["captions_text"]["detail"])
        self.assertEqual(checks["captions_duration"]["status"], "pass")
        self.assertEqual(checks["captions_timing"]["status"], "fail")  # example captions are a script estimate
        self.write_srt(self.script_srt(short_first=True))
        self.assertEqual(by_id(pc.captions_checks(self.ctx, 40.0))["captions_duration"]["status"], "fail")
        self.write_srt("1\n00:00:01,000 --> 00:00:02,000\n")
        self.assertEqual(by_id(pc.captions_checks(self.ctx, 40.0))["captions_srt_valid"]["status"], "fail")

    def test_draft_narration_provider_is_a_blocker(self):
        nar = copy.deepcopy(self.ctx.doc("narration"))
        nar["provider"] = "macos_say"
        c = by_id(pc.narration_checks(self.ctx_with("narration", nar)))["narration_provider"]
        self.assertEqual((c["status"], c["severity"]), ("fail", "blocker"))
        self.assertEqual(by_id(pc.narration_checks(self.ctx))["narration_provider"]["status"], "pass")

    def test_unverified_or_disputed_claims_block(self):
        self.assertEqual(by_id(pc.facts_checks(self.ctx))["facts_sourced"]["status"], "pass")
        ledger = copy.deepcopy(self.ctx.doc("claims"))
        ledger["claims"][0]["needs_verification"] = True
        c = by_id(pc.facts_checks(self.ctx_with("claims", ledger)))["facts_sourced"]
        self.assertEqual((c["status"], c["severity"]), ("fail", "blocker"))
        ledger = copy.deepcopy(self.ctx.doc("claims"))
        ledger["claims"][0]["disputed"] = True
        self.assertEqual(by_id(pc.facts_checks(self.ctx_with("claims", ledger)))["facts_sourced"]["status"], "fail")
        script = copy.deepcopy(self.ctx.doc("script"))
        script["claims"][0]["hedged"] = True
        ctx = pc.QCContext(self.project, dict(self.ctx.docs, claims=ledger, script=script))
        checks = by_id(pc.facts_checks(ctx))
        self.assertEqual(checks["facts_sourced"]["status"], "pass")
        self.assertEqual(checks["facts_disputed_hedged"]["status"], "warn")

    def test_licensing_blocks_monetized_and_accepts_generated_media(self):
        # Fixture: one character with no library entry and no registry entry (licence unknown).
        cast = copy.deepcopy(self.ctx.doc("cast"))
        cast["characters"][0]["library_id"] = "zz-unlicensed-test-character"
        ctx = self.ctx_with("cast", cast)
        c = by_id(pc.licensing_checks(ctx))["licensing_assets"]
        self.assertEqual((c["status"], c["severity"]), ("warn", "major"))
        self.project.data["brief"]["monetized"] = True
        c = by_id(pc.licensing_checks(ctx))["licensing_assets"]
        self.assertEqual((c["status"], c["severity"]), ("fail", "blocker"))
        self.assertIn("zz-unlicensed-test-character", c["detail"])
        self.assertEqual(by_id(pc.licensing_checks(ctx))["licensing_voice"]["status"], "fail")
        sound = copy.deepcopy(self.ctx.doc("sound"))
        sound["cues"] = sound["cues"][:1]
        sound["cues"][0]["file"] = "sound/generated/whoosh_01.wav"
        rows = by_id(pc.licensing_checks(self.ctx_with("sound", sound)))["licensing_assets"]["measured"]["assets"]
        self.assertEqual(next(r for r in rows if r["kind"] == "sfx")["origin"], "generated")

    def test_audio_source_requires_elevenlabs_while_procedural_is_off(self):
        c = pc.audio_source_check(self.ctx)  # the example's cues and bed are procedural
        self.assertEqual((c["status"], c["severity"]), ("fail", "major"))
        self.assertIn("mus01", c["measured"]["non_elevenlabs"])
        sound, music = copy.deepcopy(self.ctx.doc("sound")), copy.deepcopy(self.ctx.doc("music"))
        for item in sound["cues"] + music["tracks"]:
            item.pop("generated", None)
            item["elevenlabs"] = {"prompt": "test sound", "duration_s": 1.0}
        ctx = self.ctx_with("sound", sound)
        ctx.docs["music"] = music
        self.assertEqual(pc.audio_source_check(ctx)["status"], "pass")

    def test_render_frames_scan(self):
        render = load_json(self.dir / "render/render.json")
        frames = self.dir / render["scenes"][0]["frames_dir"]
        frames.mkdir(parents=True)
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20 + b"IEND\xaeB`\x82"
        for n in range(1, 169):
            (frames / f"{n:04d}.png").write_bytes(png)
        (frames / "0007.png").write_bytes(b"")
        (frames / "0009.png").write_bytes(png[:-8])
        checks = by_id(pc.render_checks(self.ctx, "final"))
        self.assertEqual(checks["render_frames_valid"]["status"], "fail")
        self.assertIn("s01 frames 7", checks["render_frames_valid"]["detail"])
        self.assertIn("s01 frames 9", checks["render_frames_valid"]["detail"])
        self.assertEqual(checks["render_complete"]["status"], "fail")

    def test_full_run_writes_valid_report_and_keeps_manual_checks(self):
        video = self.dir / "edit/demo-hammer-feather_vertical_1080.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=28.8",
                        "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.4:duration=28.8:sample_rate=48000",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                        "-movflags", "+faststart", "-shortest", str(video)], check=True)
        args = check_video.build_parser().parse_args(["--project", str(self.dir)])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_video.run(args), 2)  # the example has no approvals, renders or narration audio
        report = load_json(self.dir / "qc/qc_report.json")
        self.assertEqual(schemas.validate(report, "qc"), [])
        self.assertEqual(report["verdict"], "fail")
        self.assertTrue((self.dir / "qc/qc_report.md").read_text(encoding="utf-8").startswith("# QC Report"))
        self.assertTrue((self.dir / "qc/evidence/contact_sheet.png").is_file())
        ids = {c["id"] for c in report["checks"]}
        for cid in ("aspect_resolution", "delivery_frame_count", "audio_loudness", "approvals_valid", "render_complete", "narration_provider", "captions_present", "manual_review_pending", "human_review"):
            self.assertIn(cid, ids)
        report["checks"].append({"id": "storyboard_match", "category": "storyboard_match", "severity": "major", "status": "pass", "automated": False, "detail": "reviewer note"})
        write_json_atomic(self.dir / "qc/qc_report.json", report)
        md = (self.dir / "qc/qc_report.md").read_text(encoding="utf-8").replace("| Watched in full (date, device) | |", "| Watched in full (date, device) | yes, phone |")
        (self.dir / "qc/qc_report.md").write_text(md, encoding="utf-8")
        args = check_video.build_parser().parse_args(["--project", str(self.dir), "--no-evidence"])
        with contextlib.redirect_stdout(io.StringIO()):
            check_video.run(args)
        report2 = load_json(self.dir / "qc/qc_report.json")
        self.assertIn("storyboard_match", {c["id"] for c in report2["checks"] if not c["automated"]})
        self.assertNotIn("storyboard_match", next(c for c in report2["checks"] if c["id"] == "manual_review_pending")["measured"]["pending"])
        self.assertEqual(report2["meta"]["revision"], report["meta"]["revision"] + 1)
        self.assertIn("yes, phone", (self.dir / "qc/qc_report.md").read_text(encoding="utf-8"))
        with open(video, "ab") as fh:  # a changed deliverable voids every earlier check
            fh.write(b"\0")
        with contextlib.redirect_stdout(io.StringIO()):
            check_video.run(args)
        report3 = load_json(self.dir / "qc/qc_report.json")
        self.assertNotIn("storyboard_match", {c["id"] for c in report3["checks"]})
        self.assertNotIn("yes, phone", (self.dir / "qc/qc_report.md").read_text(encoding="utf-8"))

    def test_verdict_rules(self):
        mk = lambda sev, st: {"id": "x", "category": "data", "severity": sev, "status": st, "detail": ""}  # noqa: E731
        self.assertEqual(check_video.compute_verdict([mk("blocker", "skipped")]), "fail")
        self.assertEqual(check_video.compute_verdict([mk("major", "fail")]), "fail")
        self.assertEqual(check_video.compute_verdict([mk("major", "warn"), mk("blocker", "pass")]), "pass_with_warnings")
        self.assertEqual(check_video.compute_verdict([mk("minor", "fail")]), "pass_with_warnings")
        self.assertEqual(check_video.compute_verdict([mk("info", "warn"), mk("blocker", "pass")]), "pass")


if __name__ == "__main__":
    unittest.main()
