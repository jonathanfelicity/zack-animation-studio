"""ElevenLabs sound effects and music (scripts/audio/elevenlabs_media.py) and the ElevenLabs-only audio policy.

No network: the client gets a scripted urlopen. No credits are spent.
"""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import EXAMPLE_DIR
from test_audio import HAVE_FFMPEG, QUIET, TEST_KEY, FakeHTTP, make_audio, voices_cfg

import audio_common as ac
import elevenlabs_api as api
import elevenlabs_media as em
import mix
import synth
from studio_core import asset_usage


def elevenlabs_project(parent: Path) -> Path:
    """The example with sfx01 (one-shot), amb01 (loop) and mus01 re-planned as ElevenLabs audio, the rest removed."""
    proj = parent / "zz-el"
    shutil.copytree(EXAMPLE_DIR, proj)
    sound = ac.load_json(proj / "sound" / "sound.json")
    keep = []
    for cue in sound["cues"]:
        if cue["id"] not in ("sfx01", "amb01"):
            continue
        cue.pop("generated")
        if cue["id"] == "sfx01":
            cue["elevenlabs"] = {"prompt": "a short soft whoosh as a small object is lifted", "duration_s": 1.2}
        else:
            cue["elevenlabs"] = {"prompt": "quiet suburban garden ambience, distant birds, light breeze", "duration_s": 10, "loop": True}
        cue["file"] = f"sound/elevenlabs/{cue['id']}.wav"
        keep.append(cue)
    sound["cues"] = keep
    ac.write_doc(proj / "sound" / "sound.json", sound, "sound")
    music = ac.load_json(proj / "sound" / "music.json")
    tr = music["tracks"][0]
    tr.pop("generated")
    tr["elevenlabs"] = {"prompt": "calm curious instrumental bed, soft marimba and warm pads, steady pulse"}
    tr["file"] = "sound/elevenlabs/mus01.wav"
    ac.write_doc(proj / "sound" / "music.json", music, "music")
    return proj


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.proj = elevenlabs_project(self.tmp)

    def test_estimates_and_requests(self):
        p = em.plan(self.proj, "sfx")
        rows = {r["id"]: r for r in p["rows"]}
        self.assertEqual(rows["sfx01"]["credits"], 48)          # 40 credits/s × 1.2 s
        self.assertEqual(rows["amb01"]["credits"], 400)
        self.assertTrue(rows["amb01"]["body"]["loop"])
        self.assertEqual(rows["sfx01"]["body"]["duration_seconds"], 1.2)
        self.assertEqual(rows["sfx01"]["body"]["model_id"], "eleven_text_to_sound_v3")
        m = em.plan(self.proj, "music")
        row = m["rows"][0]
        timeline = ac.load_json(self.proj / "plans" / "timeline.json")
        window = synth.track_window(ac.load_json(self.proj / "sound" / "music.json")["tracks"][0], timeline)[1]
        self.assertEqual(row["body"]["music_length_ms"], int(round((int(window + 1.0 + 0.999999)) * 1000)))
        self.assertTrue(row["body"]["force_instrumental"])
        self.assertEqual(row["credits"], -(-api.MUSIC_CREDITS_PER_MIN * row["seconds"] // 60))

    def test_refusals(self):
        sound = ac.load_json(self.proj / "sound" / "sound.json")
        sound["cues"][0]["elevenlabs"]["prompt"] = "a thud in the style of a famous channel"
        ac.write_json_atomic(self.proj / "sound" / "sound.json", sound)
        with self.assertRaisesRegex(ac.StudioError, "neutral terms"):
            em.plan(self.proj, "sfx")
        sound["cues"][0]["elevenlabs"] = {"prompt": "a thud"}
        ac.write_json_atomic(self.proj / "sound" / "sound.json", sound)
        with self.assertRaisesRegex(ac.StudioError, "duration_s"):
            em.plan(self.proj, "sfx")
        sound["cues"][0]["elevenlabs"] = {"prompt": "a thud", "duration_s": 45}
        ac.write_json_atomic(self.proj / "sound" / "sound.json", sound)
        with self.assertRaisesRegex(ac.StudioError, "0.5–30"):
            em.plan(self.proj, "sfx")

    def test_dry_run_writes_nothing_and_gate_is_required(self):
        before = (self.proj / "sound" / "sound.json").read_bytes()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(em.main("sfx", ["--project", str(self.proj)]), 0)
        self.assertIn("DRY RUN", out.getvalue())
        self.assertIn("448 credits", out.getvalue())
        self.assertEqual((self.proj / "sound" / "sound.json").read_bytes(), before)
        self.assertFalse((self.proj / "logs" / "costs.jsonl").exists())
        with self.assertRaisesRegex(ac.StudioError, "storyboard gate"):
            em.check_gate(self.proj, None)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not available")
class GenerateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.proj = elevenlabs_project(self.tmp)
        clip = self.tmp / "clip.mp3"
        make_audio(clip, 1.2, speechy=False, codec="libmp3lame")
        self.audio = clip.read_bytes()

    def client(self, http):
        return api.ElevenLabsClient(voices_cfg()["api"], TEST_KEY, urlopen=http, sleep=lambda s: None)

    def test_generate_writes_wav_doc_and_cost_then_keeps(self):
        p = em.plan(self.proj, "sfx", only={"sfx01"})
        http = FakeHTTP([(200, self.audio, {"Content-Type": "audio/mpeg", "request-id": "req-1"})])
        lic = api.commercial_terms({"tier": "creator", "status": "active"}, "2026-12-12", "sfx")
        summary = em.generate(self.proj, p, self.client(http), lic, None, QUIET)
        self.assertEqual(summary["generated"], ["sfx01"])
        req = http.requests[0]
        self.assertTrue(req.full_url.endswith("/v1/sound-generation?output_format=mp3_44100_128"))
        self.assertEqual(req.get_header("Xi-api-key"), TEST_KEY)
        body = json.loads(req.data)
        self.assertEqual((body["text"], body["duration_seconds"]), ("a short soft whoosh as a small object is lifted", 1.2))
        info = ac.probe_audio(self.proj / "sound" / "elevenlabs" / "sfx01.wav")
        self.assertEqual((info.get("sample_rate"), info.get("channels")), (48000, 2))
        self.assertAlmostEqual(ac.peak_dbfs(self.proj / "sound" / "elevenlabs" / "sfx01.wav"), -1.0, delta=0.3)  # house SFX level
        doc = ac.load_json(self.proj / "sound" / "sound.json")
        self.assertEqual(ac.schemas.validate(doc, "sound"), [])
        block = next(c for c in doc["cues"] if c["id"] == "sfx01")["elevenlabs"]
        self.assertEqual((block["request_id"], block["credits"]), ("req-1", 48.0))
        self.assertEqual(doc["license_check"]["commercial_use"], "allowed")
        cost = [json.loads(line) for line in (self.proj / "logs" / "costs.jsonl").read_text().splitlines()]
        self.assertEqual([(c["operation"], c["item"], c["unit"]) for c in cost], [("sound_generation", "sfx01", "seconds")])
        self.assertNotIn(TEST_KEY, (self.proj / "logs" / "costs.jsonl").read_text())
        again = {r["id"]: r["action"] for r in em.plan(self.proj, "sfx")["rows"]}
        self.assertEqual(again["sfx01"], "keep")
        self.assertEqual(again["amb01"], "generate")  # no file yet

    def test_cues_sharing_a_file_are_generated_and_paid_once(self):
        sound = ac.load_json(self.proj / "sound" / "sound.json")
        twin = json.loads(json.dumps(next(c for c in sound["cues"] if c["id"] == "sfx01")))
        twin.update(id="sfx90", scene_id="s02", at_s=0.5)
        twin.pop("sync_to", None)
        sound["cues"].append(twin)
        ac.write_json_atomic(self.proj / "sound" / "sound.json", sound)
        p = em.plan(self.proj, "sfx", only={"sfx01"})
        rows = {r["id"]: r for r in p["rows"]}
        self.assertEqual((rows["sfx90"]["action"], rows["sfx90"]["credits"], rows["sfx90"]["shared_with"]), ("shared", 0, "sfx01"))
        self.assertEqual(p["credits"], 48)
        http = FakeHTTP([(200, self.audio, {"Content-Type": "audio/mpeg", "request-id": "req-9"})])
        lic = api.commercial_terms({"tier": "creator", "status": "active"}, "2026-12-12", "sfx")
        summary = em.generate(self.proj, p, self.client(http), lic, None, QUIET)
        self.assertEqual((summary["generated"], len(http.requests)), (["sfx01"], 1))
        doc = ac.load_json(self.proj / "sound" / "sound.json")
        blocks = {c["id"]: c["elevenlabs"] for c in doc["cues"]}
        self.assertEqual((blocks["sfx90"]["request_id"], blocks["sfx90"]["credits"]), ("req-9", 0))
        self.assertEqual(blocks["sfx90"]["params_sha256"], blocks["sfx01"]["params_sha256"])
        again = {r["id"]: r["action"] for r in em.plan(self.proj, "sfx")["rows"]}
        self.assertEqual((again["sfx01"], again["sfx90"]), ("keep", "shared"))
        twin_doc = next(c for c in doc["cues"] if c["id"] == "sfx90")
        twin_doc["elevenlabs"]["prompt"] = "a different sound"
        ac.write_json_atomic(self.proj / "sound" / "sound.json", doc)
        with self.assertRaisesRegex(ac.StudioError, "shares sound/elevenlabs/sfx01.wav"):
            em.plan(self.proj, "sfx")

    def test_json_body_is_an_error_not_audio(self):
        p = em.plan(self.proj, "music")
        http = FakeHTTP([(200, b'{"detail": {"status": "bad_prompt", "message": "prompt names an artist"}}',
                          {"Content-Type": "application/json"})])
        summary = em.generate(self.proj, p, self.client(http), api.commercial_terms(None, "2026-12-12", "music"), None, QUIET)
        self.assertEqual(summary["failed"], ["mus01"])
        self.assertFalse((self.proj / "sound" / "elevenlabs" / "mus01.wav").exists())
        self.assertTrue(http.requests[0].full_url.endswith("/v1/music?output_format=mp3_44100_128"))


class PolicyTests(unittest.TestCase):
    def test_elevenlabs_audio_licence_comes_from_the_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = elevenlabs_project(Path(tmp))
            sound = ac.load_json(proj / "sound" / "sound.json")
            music = ac.load_json(proj / "sound" / "music.json")
            music["license_check"] = api.commercial_terms({"tier": "starter", "status": "active"}, "2026-12-12", "music")
            used = {a["id"]: a for a in asset_usage.used_assets({"sound": sound, "music": music})}
            origin, lic, _ = asset_usage.asset_licence(used[music["tracks"][0]["asset_id"]], {})
            self.assertEqual((origin, lic["commercial_use"], lic["attribution_required"]), ("elevenlabs", "allowed", False))
            sfx01 = next(c for c in sound["cues"] if c["id"] == "sfx01")
            origin, lic, _ = asset_usage.asset_licence(used[sfx01["asset_id"]], {})
            self.assertEqual((origin, lic["commercial_use"]), ("elevenlabs", "unknown"))  # no plan read for the sfx doc
            self.assertEqual(lic["attribution_text"], "Sound effects generated with ElevenLabs")  # unverified → credit the tool
            self.assertNotIn("attribution_text", asset_usage.asset_licence(used[music["tracks"][0]["asset_id"]], {})[1])

    def test_procedural_audio_is_switched_off(self):
        self.assertFalse(synth.procedural_enabled(), "the user asked for ElevenLabs on all audio")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(synth.main(["--project", "zz-none"]), 2)
        self.assertIn("ElevenLabs", err.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "zz-mix"
            shutil.copytree(EXAMPLE_DIR, proj)
            narr = ac.load_json(proj / "narration" / "narration.json")
            if HAVE_FFMPEG:
                for seg in narr["segments"]:
                    make_audio(proj / seg["file"], float(seg["duration_s"]), codec="libmp3lame")
                with self.assertRaisesRegex(ac.StudioError, "procedural audio is disabled"):
                    mix.mix(proj, logger=QUIET)


if __name__ == "__main__":
    unittest.main()
