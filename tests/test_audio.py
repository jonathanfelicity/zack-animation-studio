"""Phase 6 audio tooling: ElevenLabs client and TTS (HTTP mocked, no network), local draft TTS, timeline, synth, mix.

    uv run python -m unittest discover -s tests -p 'test_audio.py'
"""
from __future__ import annotations

import base64
import contextlib
import io
import json
import logging
import math
import shutil
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from helpers import EXAMPLE_DIR, ROOT

sys.path.insert(0, str(ROOT / "scripts" / "audio"))

import audio_common as ac  # noqa: E402
import elevenlabs_api as api  # noqa: E402
import elevenlabs_tts as tts  # noqa: E402
import list_voices  # noqa: E402
import local_tts  # noqa: E402
import mix  # noqa: E402
import synth  # noqa: E402
import timeline  # noqa: E402
from studio_core import schemas  # noqa: E402

QUIET = logging.getLogger("test_audio.quiet")
QUIET.addHandler(logging.NullHandler())
QUIET.propagate = False

TEST_KEY = "test-key-not-real-0001"

TINY_SCRIPT = {
    "words_per_minute": 165,
    "pronunciations": [{"term": "NASA", "say_as": "nassa"}],
    "segments": [
        {"id": "s01", "sentences": [{"id": "s01.1", "text": "Drop a hammer  and a feather.", "pause_after_s": 0.2},
                                    {"id": "s01.2", "text": "Which lands first?"}]},
        {"id": "s02", "sentences": [{"id": "s02.1", "text": "On the Moon, NASA says both."}]},
        {"id": "s03", "sentences": [{"id": "s03.1", "text": "No air, no drag."}]},
    ],
}


def have_ffmpeg() -> bool:
    try:
        ac.tool_path("ffmpeg")
        ac.tool_path("ffprobe")
        return True
    except ac.StudioError:
        return False


HAVE_FFMPEG = have_ffmpeg()
HAVE_SAY = Path(local_tts.SAY).is_file()


def voices_cfg(**profile_overrides) -> dict:
    prof = {"voice_id": "voice123", "voice_name": "Test Voice", "model_id": "eleven_multilingual_v2",
            "output_format": "mp3_44100_128", "settings": {"stability": 0.45, "similarity_boost": 0.8, "speed": 1.0},
            "use_timestamps": True, "use_request_stitching": True,
            "voice_choice": {"status": "confirmed", "note": "test"}}
    prof.update(profile_overrides)
    return {"api": {"base_url": "https://api.example.test", "timeout_s": 5, "max_retries": 2, "retry_backoff_s": [1, 3]},
            "profiles": {"narrator_default": prof}}


def make_project(parent: Path, name: str = "zz-test", script: dict | None = None) -> Path:
    proj = parent / name
    (proj / "script").mkdir(parents=True)
    pj = ac.load_json(EXAMPLE_DIR / "project.json")
    pj["slug"] = name
    ac.write_json_atomic(proj / "project.json", pj)
    ac.write_json_atomic(proj / "script" / "script.json", script or TINY_SCRIPT)
    return proj


def make_audio(path: Path, duration: float, speechy: bool = True, codec: str | None = None) -> None:
    """Deterministic test audio: syllable-modulated band-limited noise (speech-like loudness) or a sine."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if speechy:
        src = f"anoisesrc=c=pink:a=0.5:d={duration}:seed=7:r=48000"
        af = "bandpass=f=1000:w=1500,volume='0.55+0.45*sin(2*PI*4*t)':eval=frame"
    else:
        src = f"sine=f=220:d={duration}:r=48000"
        af = "volume=0.5"
    codec_args = ["-c:a", codec] if codec else []
    ac.ffmpeg("-f", "lavfi", "-i", src, "-af", af, *codec_args, str(path))


class FakeResp:
    def __init__(self, status: int, body: bytes, headers: dict[str, str]):
        self.status, self._body, self.headers = status, body, headers

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHTTP:
    """Stands in for urllib.request.urlopen: each call pops the next scripted response, error or responder."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        item = self.responses.pop(0)
        if callable(item) and not isinstance(item, Exception):
            item = item(req)
        if isinstance(item, Exception):
            raise item
        status, body, headers = item
        return FakeResp(status, body, headers)


def http_error(code: int, body, headers: dict | None = None) -> urllib.error.HTTPError:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return urllib.error.HTTPError("https://api.example.test/x", code, "error", headers or {}, io.BytesIO(raw))


def tts_responder(audio: bytes, bodies: list):
    def respond(req):
        body = json.loads(req.data)
        bodies.append(body)
        text = body["text"]
        n = len(text)
        block = {"characters": list(text),
                 "character_start_times_seconds": [round(0.9 * i / n, 4) for i in range(n)],
                 "character_end_times_seconds": [round(0.9 * (i + 1) / n, 4) for i in range(n)]}
        payload = {"audio_base64": base64.b64encode(audio).decode(), "alignment": block, "normalized_alignment": block}
        return 200, json.dumps(payload).encode(), {"request-id": f"req-{len(bodies)}", "character-cost": str(n)}
    return respond


# ----------------------------------------------------------------------------------------------

class TextPreparationTests(unittest.TestCase):
    def test_pronunciations_whole_word_and_case(self):
        prons = [{"term": "NASA", "say_as": "nassa"}, {"term": "kg", "say_as": "kilograms"}]
        self.assertEqual(ac.apply_pronunciations("NASA weighs 5 kg, not kgs.", prons), "Nassa weighs 5 kilograms, not kgs.")

    def test_segment_texts_joins_sentences_and_normalises_spaces(self):
        segs = ac.segment_texts(TINY_SCRIPT)
        self.assertEqual(segs[0]["text_sent"], "Drop a hammer and a feather. Which lands first?")
        self.assertEqual(segs[0]["sentences"][0]["pause_after_s"], 0.2)
        self.assertEqual(segs[1]["text_sent"], "On the Moon, Nassa says both.")

    def test_sentence_spans_exact(self):
        text = "Hello there. Bye now."
        block = {"characters": list(text), "character_start_times_seconds": [i * 0.1 for i in range(len(text))],
                 "character_end_times_seconds": [(i + 1) * 0.1 for i in range(len(text))]}
        spans = ac.sentence_spans(text, ["Hello there.", "Bye now."], {"alignment": block})
        self.assertAlmostEqual(spans[0][0], 0.0)
        self.assertAlmostEqual(spans[0][1], 1.2)
        self.assertAlmostEqual(spans[1][0], 1.3)
        self.assertAlmostEqual(spans[1][1], 2.1)

    def test_sentence_spans_through_provider_normalisation(self):
        sent = "Hello there. It weighs 5 kg."
        aligned = "Hello there. It weighs five kilograms."
        block = {"characters": list(aligned), "character_start_times_seconds": [i * 0.1 for i in range(len(aligned))],
                 "character_end_times_seconds": [(i + 1) * 0.1 for i in range(len(aligned))]}
        spans = ac.sentence_spans(sent, ["Hello there.", "It weighs 5 kg."], {"normalized_alignment": block})
        self.assertAlmostEqual(spans[0][1], 1.2)
        self.assertAlmostEqual(spans[1][0], 1.3)
        self.assertAlmostEqual(spans[1][1], len(aligned) * 0.1)

    def test_sentence_spans_rejects_missing_sentence(self):
        block = {"characters": list("abc"), "character_start_times_seconds": [0, 1, 2], "character_end_times_seconds": [1, 2, 3]}
        with self.assertRaises(ac.StudioError):
            ac.sentence_spans("abc", ["xyz"], {"alignment": block})


class ElevenLabsClientTests(unittest.TestCase):
    def client(self, http, sleeps=None):
        return api.ElevenLabsClient(voices_cfg()["api"], TEST_KEY, urlopen=http,
                                    sleep=(sleeps.append if sleeps is not None else (lambda s: None)))

    def test_missing_key_is_fatal_and_repr_hides_key(self):
        with self.assertRaises(api.ElevenLabsError) as ctx:
            api.ElevenLabsClient(voices_cfg()["api"], "")
        self.assertTrue(ctx.exception.fatal)
        self.assertNotIn(TEST_KEY, repr(self.client(FakeHTTP([]))))

    def test_tts_success_reads_headers_and_sends_key_header(self):
        bodies: list = []
        http = FakeHTTP([tts_responder(b"ID3fake", bodies)])
        result = self.client(http).tts_with_timestamps("v/1", {"text": "Hi there."}, "mp3_44100_128")
        req = http.requests[0]
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Xi-api-key"), TEST_KEY)
        self.assertEqual(req.full_url, "https://api.example.test/v1/text-to-speech/v%2F1/with-timestamps?output_format=mp3_44100_128")
        self.assertEqual(result.audio, b"ID3fake")
        self.assertEqual(result.request_id, "req-1")
        self.assertEqual(result.character_cost, 9)
        self.assertEqual(result.alignment["alignment"]["characters"][0], "H")
        self.assertNotIn("audio_base64", result.alignment)

    def test_429_retries_and_honours_retry_after(self):
        sleeps: list = []
        http = FakeHTTP([http_error(429, {"detail": {"status": "too_many_concurrent_requests", "message": "slow down"}},
                                    {"Retry-After": "7"}),
                         (200, b'{"ok": true}', {})])
        resp = self.client(http, sleeps).request("GET", "/v1/models")
        self.assertEqual(resp.attempts, 2)
        self.assertEqual(sleeps, [7.0])

    def test_5xx_exhausts_backoff_then_raises_non_fatal(self):
        sleeps: list = []
        http = FakeHTTP([http_error(503, b"busy")] * 3)
        with self.assertRaises(api.ElevenLabsError) as ctx:
            self.client(http, sleeps).request("GET", "/v1/models")
        self.assertEqual(sleeps, [1, 3])
        self.assertEqual(ctx.exception.attempts, 3)
        self.assertFalse(ctx.exception.fatal)

    def test_network_errors_retry(self):
        http = FakeHTTP([urllib.error.URLError("down"), (200, b"[]", {})])
        self.assertEqual(self.client(http).models(), [])

    def test_422_is_not_retried(self):
        http = FakeHTTP([http_error(422, {"detail": [{"loc": ["body", "text"], "msg": "field required"}]})])
        with self.assertRaises(api.ElevenLabsError) as ctx:
            self.client(http).request("POST", "/v1/text-to-speech/x/with-timestamps", body={})
        self.assertEqual(ctx.exception.status, 422)
        self.assertFalse(ctx.exception.fatal)
        self.assertIn("body.text: field required", str(ctx.exception))
        self.assertEqual(len(http.requests), 1)

    def test_401_and_quota_are_fatal(self):
        http = FakeHTTP([http_error(401, {"detail": {"status": "missing_permissions", "message": "missing user_read"}})])
        with self.assertRaises(api.ElevenLabsError) as ctx:
            self.client(http).subscription()
        self.assertTrue(ctx.exception.fatal)
        self.assertIn("missing_permissions", str(ctx.exception))
        http = FakeHTTP([http_error(400, {"detail": {"status": "quota_exceeded", "message": "This request exceeds your quota"}})])
        with self.assertRaises(api.ElevenLabsError) as ctx:
            self.client(http).request("POST", "/v1/text-to-speech/x/with-timestamps", body={})
        self.assertTrue(ctx.exception.fatal)
        self.assertIn("quota", str(ctx.exception))

    def test_key_echoed_in_an_error_is_redacted(self):
        key = "sk_" + "a1" * 24
        http = FakeHTTP([http_error(400, {"detail": {"status": "bad", "message": f"xi-api-key: {key} rejected"}})])
        c = api.ElevenLabsClient(voices_cfg()["api"], key, urlopen=http, sleep=lambda s: None)
        with self.assertRaises(api.ElevenLabsError) as ctx:
            c.request("GET", "/v1/models")
        self.assertNotIn(key, str(ctx.exception))

    def test_voices_pagination(self):
        http = FakeHTTP([(200, json.dumps({"voices": [{"voice_id": "a"}], "has_more": True, "next_page_token": "t2"}).encode(), {}),
                         (200, json.dumps({"voices": [{"voice_id": "b"}], "has_more": False}).encode(), {})])
        voices = self.client(http).voices(category="premade")
        self.assertEqual([v["voice_id"] for v in voices], ["a", "b"])
        self.assertIn("next_page_token=t2", http.requests[1].full_url)
        self.assertIn("category=premade", http.requests[0].full_url)

    def test_commercial_terms(self):
        self.assertEqual(api.commercial_terms(None, "2026-12-12")["commercial_use"], "unknown")
        free = api.commercial_terms({"tier": "free", "status": "free"}, "2026-12-12")
        self.assertEqual((free["commercial_use"], free["attribution_required"]), ("not_allowed", True))
        paid = api.commercial_terms({"tier": "creator", "status": "active"}, "2026-12-12")
        self.assertEqual((paid["commercial_use"], paid["attribution_required"]), ("allowed", False))
        self.assertEqual(api.commercial_terms({"tier": "creator", "status": "past_due"}, "2026-12-12")["commercial_use"], "unknown")
        grant = api.commercial_terms({"tier": "grant", "status": "active"}, "2026-12-12")
        self.assertEqual((grant["commercial_use"], grant["plan"]), ("unknown", "grant"))
        self.assertIn("not one of the published plans", grant["notes"])

    def test_credits_per_char(self):
        self.assertEqual(api.credits_per_char("eleven_multilingual_v2"), 1.0)
        self.assertEqual(api.credits_per_char("eleven_flash_v2_5"), 0.5)
        models = [{"model_id": "eleven_multilingual_v2", "model_rates": {"character_cost_multiplier": 0.75}}]
        self.assertEqual(api.credits_per_char("eleven_multilingual_v2", models), 0.75)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe not available")
class ElevenLabsTTSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        mp3 = Path(cls._tmp.name) / "tone.mp3"
        make_audio(mp3, 1.0, speechy=False, codec="libmp3lame")
        cls.MP3 = mp3.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.proj = make_project(Path(tmp.name))
        self.cfg = voices_cfg()
        patcher = mock.patch.object(ac, "voices_config", side_effect=lambda: self.cfg)
        patcher.start()
        self.addCleanup(patcher.stop)

    def client(self, http):
        return api.ElevenLabsClient(self.cfg["api"], TEST_KEY, urlopen=http, sleep=lambda s: None)

    def generate(self, p, responses):
        http = FakeHTTP(responses)
        lic = api.commercial_terms({"tier": "creator", "status": "active"}, "2026-12-12")
        return tts.generate(self.proj, p, self.client(http), lic, 1.0, None, QUIET), http

    def test_generate_writes_valid_narration_costs_and_stitches(self):
        p = tts.plan(self.proj, "narrator_default")
        self.assertEqual([r["action"] for r in p["rows"]], ["generate"] * 3)
        est = tts.estimate(p)
        self.assertEqual(est["characters"], sum(r["chars"] for r in p["rows"]))
        bodies: list = []
        summary, http = self.generate(p, [tts_responder(self.MP3, bodies)] * 3)
        self.assertEqual(summary["generated"], ["s01", "s02", "s03"])
        self.assertEqual(summary["failed"], [])
        self.assertEqual(summary["credits"], est["characters"])  # from the character-cost header
        self.assertEqual(bodies[1]["text"], "On the Moon, Nassa says both.")
        self.assertNotIn("previous_text", bodies[0])
        self.assertEqual(bodies[0]["next_text"], p["rows"][1]["text_sent"])
        self.assertEqual(bodies[1]["previous_request_ids"], ["req-1"])
        self.assertEqual(bodies[2]["previous_request_ids"], ["req-1", "req-2"])
        self.assertNotIn("next_text", bodies[2])
        doc = ac.load_json(self.proj / "narration" / "narration.json")
        self.assertEqual(schemas.validate(doc, "narration"), [])
        self.assertEqual((doc["provider"], doc["draft"]), ("elevenlabs", False))
        self.assertEqual(doc["license_check"]["commercial_use"], "allowed")
        seg = doc["segments"][0]
        self.assertEqual((seg["status"], seg["alignment_basis"], seg["request_id"]), ("ok", "measured", "req-1"))
        self.assertAlmostEqual(seg["duration_s"], 1.0, delta=0.08)
        self.assertEqual(ac.sha256_file(self.proj / seg["file"]), seg["sha256"])
        align = ac.load_json(self.proj / seg["alignment_file"])
        self.assertEqual("".join(align["alignment"]["characters"]), seg["text_sent"])
        costs = [json.loads(line) for line in (self.proj / "logs" / "costs.jsonl").read_text().splitlines()]
        self.assertEqual(len(costs), 3)
        self.assertEqual(set(costs[0]), {"ts", "service", "operation", "scene", "units", "unit", "estimated_credits", "status", "request_id"})
        self.assertEqual((costs[0]["service"], costs[0]["unit"], costs[0]["request_id"]), ("elevenlabs", "characters", "req-1"))
        self.assertNotIn(TEST_KEY, (self.proj / "logs" / "costs.jsonl").read_text())

        # timeline from the measured narration
        tl, warnings = timeline.build(self.proj, 0.25, 0.35, 30)
        self.assertEqual(schemas.validate(tl, "timeline"), [])
        self.assertEqual(warnings, [])
        s1, s2 = tl["scenes"][0], tl["scenes"][1]
        frames = math.ceil((0.25 + seg["duration_s"] + 0.35) * 30 - 1e-9)
        self.assertEqual((s1["frame_start"], s1["frame_end"]), (1, frames))
        self.assertEqual(s2["frame_start"], s1["frame_end"] + 1)
        self.assertEqual(tl["total_frames"], tl["scenes"][-1]["frame_end"])
        self.assertGreaterEqual(s1["post_roll_s"], 0.35 - 1e-6)
        self.assertEqual([s["id"] for s in s1["sentences"]], ["s01.1", "s01.2"])
        self.assertAlmostEqual(s1["sentences"][0]["start_s"], 0.25, places=3)

        # unchanged → reuse; nothing to pay for
        p2 = tts.plan(self.proj, "narrator_default")
        self.assertEqual([r["action"] for r in p2["rows"]], ["reuse"] * 3)
        self.assertEqual(tts.estimate(p2)["characters"], 0)

    def test_only_changed_segments_regenerate(self):
        p = tts.plan(self.proj, "narrator_default")
        self.generate(p, [tts_responder(self.MP3, [])] * 3)
        before = ac.load_json(self.proj / "narration" / "narration.json")
        script = ac.load_json(self.proj / "script" / "script.json")
        script["segments"][1]["sentences"][0]["text"] = "On the Moon, both land together."
        ac.write_json_atomic(self.proj / "script" / "script.json", script)
        p2 = tts.plan(self.proj, "narrator_default")
        self.assertEqual([r["action"] for r in p2["rows"]], ["reuse", "generate", "reuse"])
        self.assertIn("changed", p2["rows"][1]["reason"])

        now = datetime.now(timezone.utc)
        state = {r["id"]: tts.segment_entry(r, r["old"]) for r in p2["rows"]}
        fields = tts.stitching(p2["rows"], state, 1, "eleven_multilingual_v2", True, now)
        self.assertEqual(fields, {"previous_request_ids": ["req-1"], "next_request_ids": ["req-3"]})
        self.assertEqual(tts.stitching(p2["rows"], state, 1, "eleven_v3", True, now), {})
        stale = tts.stitching(p2["rows"], state, 1, "eleven_multilingual_v2", True, now + timedelta(hours=3))
        self.assertEqual(set(stale), {"previous_text", "next_text"})

        bodies: list = []
        summary, http = self.generate(p2, [tts_responder(self.MP3, bodies)])
        self.assertEqual(summary["generated"], ["s02"])
        self.assertEqual(len(http.requests), 1)
        after = ac.load_json(self.proj / "narration" / "narration.json")
        self.assertEqual(after["meta"]["revision"], before["meta"]["revision"] + 1)
        self.assertEqual(after["segments"][0], before["segments"][0])
        self.assertEqual(after["segments"][2], before["segments"][2])
        self.assertEqual(after["script_hash"], ac.sha256_file(self.proj / "script" / "script.json"))
        self.assertEqual(len((self.proj / "logs" / "costs.jsonl").read_text().splitlines()), 4)

        (self.proj / "narration" / "audio" / "s01.mp3").unlink()
        self.assertEqual(tts.plan(self.proj, "narrator_default")["rows"][0]["reason"], "audio file missing")
        self.cfg = voices_cfg(settings={"stability": 0.3, "similarity_boost": 0.8, "speed": 1.0})
        self.assertEqual([r["action"] for r in tts.plan(self.proj, "narrator_default")["rows"]], ["generate"] * 3)
        self.assertEqual([r["action"] for r in tts.plan(self.proj, "narrator_default", {"s03"})["rows"]], ["skip", "skip", "generate"])

    def test_failed_segment_is_recorded_and_retried_alone(self):
        p = tts.plan(self.proj, "narrator_default")
        bad = http_error(422, {"detail": [{"loc": ["body", "voice_settings"], "msg": "invalid"}]})
        summary, _ = self.generate(p, [tts_responder(self.MP3, []), bad, tts_responder(self.MP3, [])])
        self.assertEqual((summary["generated"], summary["failed"]), (["s01", "s03"], ["s02"]))
        doc = ac.load_json(self.proj / "narration" / "narration.json")
        self.assertEqual(schemas.validate(doc, "narration"), [])
        self.assertEqual(doc["segments"][1]["status"], "failed")
        p2 = tts.plan(self.proj, "narrator_default")
        self.assertEqual([r["action"] for r in p2["rows"]], ["reuse", "generate", "reuse"])
        self.assertEqual(p2["rows"][1]["reason"], "previous take failed")
        with self.assertRaises(ac.StudioError):
            timeline.build(self.proj, 0.25, 0.35, 30)

    def test_fatal_error_stops_the_run(self):
        p = tts.plan(self.proj, "narrator_default")
        summary, http = self.generate(p, [http_error(401, {"detail": {"status": "invalid_api_key", "message": "bad key"}})])
        self.assertEqual(summary["failed"], ["s01"])
        self.assertEqual(len(http.requests), 1)
        doc = ac.load_json(self.proj / "narration" / "narration.json")
        self.assertEqual([s["status"] for s in doc["segments"]], ["failed", "pending", "pending"])
        self.assertFalse((self.proj / "logs" / "costs.jsonl").exists())

    def test_check_billable_refusals(self):
        p = tts.plan(self.proj, "narrator_default")
        with self.assertRaisesRegex(ac.StudioError, "storyboard gate"):
            tts.check_billable(self.proj, p, None, False)
        tts.check_billable(self.proj, p, "tooling test", False)
        self.cfg = voices_cfg(voice_id=tts.PLACEHOLDER_VOICE)
        with self.assertRaisesRegex(ac.StudioError, "no voice_id"):
            tts.check_billable(self.proj, tts.plan(self.proj, "narrator_default"), "tooling test", False)
        self.cfg = voices_cfg(voice_choice={"status": "proposed"})
        with self.assertRaisesRegex(ac.StudioError, "not confirmed"):
            tts.check_billable(self.proj, tts.plan(self.proj, "narrator_default"), "tooling test", False)

    def test_dry_run_makes_no_client_and_no_files(self):
        out = io.StringIO()
        with mock.patch.object(tts, "ElevenLabsClient", side_effect=AssertionError("no client in a plain dry run")), \
                contextlib.redirect_stdout(out):
            code = tts.main(["--project", str(self.proj)])
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out.getvalue())
        self.assertIn("credits", out.getvalue())
        self.assertFalse((self.proj / "narration").exists())

    def test_scoped_key_and_monetized_project_block_billed_run(self):
        pj = ac.load_json(self.proj / "project.json")
        pj["brief"]["monetized"] = True
        ac.write_json_atomic(self.proj / "project.json", pj)
        denied = {"detail": {"status": "missing_permissions", "message": "The API key is missing the permission user_read"}}
        denied_models = {"detail": {"status": "missing_permissions", "message": "The API key is missing the permission models_read"}}
        http = FakeHTTP([http_error(401, denied), http_error(401, denied_models)])
        real = api.ElevenLabsClient
        out = io.StringIO()
        with mock.patch.object(tts, "get_secret", return_value=TEST_KEY), \
                mock.patch.object(tts, "ElevenLabsClient", side_effect=lambda cfg, key: real(cfg, key, urlopen=http, sleep=lambda s: None)), \
                contextlib.redirect_stdout(out):
            code = tts.main(["--project", str(self.proj), "--confirm-cost", "--allow-without-gate", "unit test"])
        self.assertEqual(code, 1)
        self.assertIn("plan not readable", out.getvalue())
        self.assertIn("BLOCKED", out.getvalue())
        self.assertEqual(len(http.requests), 2)  # only the two free reads; no text-to-speech call
        self.assertTrue(all(r.get_method() == "GET" for r in http.requests))
        self.assertNotIn(TEST_KEY, out.getvalue())

    def test_draft_tts_refuses_to_replace_paid_audio(self):
        p = tts.plan(self.proj, "narrator_default")
        self.generate(p, [tts_responder(self.MP3, [])] * 3)
        with self.assertRaisesRegex(ac.StudioError, "paid audio"):
            local_tts.build(self.proj, "Samantha", None, None, False, QUIET)


class ListVoicesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg_dir = Path(tmp.name)
        shutil.copy(ROOT / "config" / "voices.json", self.cfg_dir / "voices.json")
        patcher = mock.patch.object(ac, "CONFIG_DIR", self.cfg_dir)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_score_prefers_house_persona(self):
        warm = {"name": "A", "category": "premade", "labels": {"description": "warm", "use_case": "narrative_story"}}
        loud = {"name": "B", "category": "professional", "labels": {"description": "intense", "use_case": "announcer"}}
        self.assertGreater(list_voices.score(warm), list_voices.score(loud))
        self.assertIn("default voice", list_voices.usage_note(warm))
        self.assertIn("Voice Library", list_voices.usage_note({"category": "professional", "sharing": {"notice_period": 30}}))

    def test_set_profile_records_proposal_then_confirmation(self):
        list_voices.set_profile("narrator_default", "abc", False, None, {"name": "Nova", "category": "premade"})
        prof = ac.load_json(self.cfg_dir / "voices.json")["profiles"]["narrator_default"]
        self.assertEqual((prof["voice_id"], prof["voice_name"], prof["voice_choice"]["status"]), ("abc", "Nova", "proposed"))
        with self.assertRaisesRegex(ac.StudioError, "--note"):
            list_voices.set_profile("narrator_default", "abc", True, None, {"name": "Nova"})
        list_voices.set_profile("narrator_default", "abc", True, "yes, use Nova", {"name": "Nova", "category": "premade"})
        prof = ac.load_json(self.cfg_dir / "voices.json")["profiles"]["narrator_default"]
        self.assertEqual(prof["voice_choice"]["status"], "confirmed")
        self.assertEqual(prof["voice_choice"]["note"], "yes, use Nova")
        with self.assertRaises(ac.StudioError):
            list_voices.set_profile("nope", "abc", False, None, {})

    def test_no_verify_records_without_any_request(self):
        out = io.StringIO()
        with mock.patch.object(list_voices, "client", side_effect=AssertionError("no request expected")), contextlib.redirect_stdout(out):
            code = list_voices.main(["--set-profile", "narrator_default", "--voice-id", "xyz", "--no-verify", "--voice-name", "Iris"])
        self.assertEqual(code, 0)
        prof = ac.load_json(self.cfg_dir / "voices.json")["profiles"]["narrator_default"]
        self.assertEqual((prof["voice_id"], prof["voice_choice"]["status"]), ("xyz", "proposed"))
        self.assertIn("not verified", out.getvalue())

    def test_scoped_key_gets_a_hint(self):
        class Denied:
            def voices(self, **kw):
                raise api.ElevenLabsError("HTTP 401 on GET /v2/voices: missing_permissions: missing the permission voices_read",
                                          401, fatal=True)
        err = io.StringIO()
        with mock.patch.object(list_voices, "client", return_value=Denied()), contextlib.redirect_stderr(err):
            self.assertEqual(list_voices.main(["--propose"]), 1)
        self.assertIn("--no-verify", err.getvalue())


@unittest.skipUnless(HAVE_FFMPEG and HAVE_SAY, "needs macOS say and ffmpeg")
class LocalTTSTests(unittest.TestCase):
    def test_draft_narration_timeline_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = make_project(Path(tmp))
            try:
                doc = local_tts.build(proj, "Samantha", 165, None, False, QUIET)
            except ac.StudioError as exc:
                if "not installed" in str(exc):
                    self.skipTest(str(exc))
                raise
            self.assertEqual(schemas.validate(doc, "narration"), [])
            self.assertEqual((doc["provider"], doc["draft"]), ("macos_say", True))
            self.assertEqual(doc["license_check"]["commercial_use"], "not_allowed")
            self.assertTrue(all(s["alignment_basis"] == "estimated" for s in doc["segments"]))
            info = ac.probe_audio(proj / doc["segments"][0]["file"])
            self.assertEqual((info["sample_rate"], info["channels"]), (48000, 1))
            align = ac.load_json(proj / doc["segments"][0]["alignment_file"])
            self.assertEqual("".join(align["alignment"]["characters"]), doc["segments"][0]["text_sent"])
            (a0, b0), (a1, b1) = align["sentence_spans_s"]
            self.assertAlmostEqual(a1 - b0, 0.2, delta=0.002)  # the script's pause_after_s
            self.assertAlmostEqual(b1, doc["segments"][0]["duration_s"], delta=0.01)

            tl, warnings = timeline.build(proj, 0.25, 0.35, 30)
            self.assertTrue(any("draft" in w for w in warnings))
            self.assertAlmostEqual(tl["scenes"][0]["sentences"][1]["start_s"], 0.25 + a1, places=2)

            again = local_tts.build(proj, "Samantha", 165, None, False, QUIET)
            self.assertEqual([s["generated_at"] for s in again["segments"]], [s["generated_at"] for s in doc["segments"]])
            only = local_tts.build(proj, "Samantha", 165, {"s02"}, False, QUIET)
            self.assertEqual(only["segments"][0]["generated_at"], doc["segments"][0]["generated_at"])
            self.assertNotEqual(only["segments"][1]["generated_at"], doc["segments"][1]["generated_at"])

    def test_unknown_voice_is_refused(self):
        with self.assertRaisesRegex(ac.StudioError, "not installed"):
            local_tts.resolve_voice("No Such Voice Zz")

    def test_cli_refuses_while_disabled_by_user_preference(self):
        self.assertFalse(ac.voices_config()["local_draft"]["enabled"], "the user asked for ElevenLabs on all narration")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(local_tts.main(["--project", "zz-no-such-project"]), 2)
        self.assertIn("disabled", err.getvalue())

    def test_estimated_alignment_shape(self):
        sents = [{"text": "Hi, you."}, {"text": "Go."}]
        al = local_tts.estimate_alignment(sents, [(0.0, 1.0), (1.3, 2.0)])
        self.assertEqual("".join(al["characters"]), "Hi, you. Go.")
        self.assertEqual(al["character_end_times_seconds"][7], 1.0)
        self.assertEqual((al["character_start_times_seconds"][8], al["character_end_times_seconds"][8]), (1.0, 1.3))
        self.assertEqual(al["character_end_times_seconds"][-1], 2.0)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not available")
class SynthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_sfx_is_deterministic_and_peak_normalised(self):
        a, b = self.dir / "a.wav", self.dir / "b.wav"
        m = synth.render("whoosh", a, 0.6, seed=4)
        synth.render("whoosh", b, 0.6, seed=4)
        self.assertEqual(ac.sha256_file(a), ac.sha256_file(b))
        self.assertAlmostEqual(m["peak_dbfs"], -1.0, delta=0.15)
        info = ac.probe_audio(a)
        self.assertEqual((info["codec"], info["sample_rate"], info["channels"]), ("pcm_s24le", 48000, 2))
        synth.render("whoosh", b, 0.6, seed=5)
        self.assertNotEqual(ac.sha256_file(a), ac.sha256_file(b))

    def test_beds_and_music_are_prepared_to_minus_23(self):
        for name, dur in (("drone", 4.0), ("pad", 6.0), ("outdoor_day", 4.0)):
            with self.subTest(recipe=name):
                m = synth.render(name, self.dir / f"{name}.wav", dur, seed=2)
                self.assertAlmostEqual(m["integrated_lufs"], -23.0, delta=0.5)
                self.assertLess(m["peak_dbfs"], -1.0)
                self.assertAlmostEqual(ac.decoded_duration(self.dir / f"{name}.wav"), dur, delta=0.002)

    def test_unknown_recipe_or_parameter_is_refused(self):
        with self.assertRaisesRegex(ac.StudioError, "unknown recipe"):
            synth.render("kazoo", self.dir / "x.wav", 1.0)
        with self.assertRaisesRegex(ac.StudioError, "no parameter"):
            synth.render("tick", self.dir / "x.wav", 0.1, params={"loudness": 3})

    def test_project_render_skips_unchanged_and_stays_inside_project(self):
        proj = self.dir / "zz-synth"
        cue = {"id": "c1", "scene_id": "s01", "at_s": 0, "kind": "sfx", "file": "sound/generated/tick-a.wav",
               "duration_s": 0.12, "generated": {"recipe": "tick", "seed": 1}}
        ac.write_json_atomic(proj / "sound" / "sound.json", {"cues": [cue]})
        self.assertEqual([r["status"] for r in synth.render_project(proj)], ["rendered"])
        self.assertEqual([r["status"] for r in synth.render_project(proj)], ["unchanged"])
        manifest = ac.load_json(proj / "sound" / "generated" / "manifest.json")
        self.assertIn("original work", manifest["files"]["sound/generated/tick-a.wav"]["origin"])
        cue["generated"]["seed"] = 2
        ac.write_json_atomic(proj / "sound" / "sound.json", {"cues": [cue]})
        self.assertEqual([r["status"] for r in synth.render_project(proj)], ["rendered"])
        cue["file"] = "../outside.wav"
        ac.write_json_atomic(proj / "sound" / "sound.json", {"cues": [cue]})
        with self.assertRaisesRegex(ac.StudioError, "inside the project"):
            synth.render_project(proj)


class MixUnitTests(unittest.TestCase):
    def test_silence_envelope(self):
        expr = mix.silence_envelope([(1.0, 2.0), (5.0, 5.5)])
        self.assertTrue(expr.startswith("volume=volume='") and expr.endswith("':eval=frame"))
        self.assertEqual(expr.count("if(lt(t,"), 8)
        self.assertIn("if(lt(t,0.85),1", expr)
        self.assertEqual(expr.count(")*if("), 1)

    def test_plan_refuses_music_silence_past_its_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "zz-mix"
            shutil.copytree(EXAMPLE_DIR, proj)
            music = ac.load_json(proj / "sound" / "music.json")
            self.assertTrue(music.get("silences"), "example music.json is expected to have a silence")
            music["silences"][0]["duration_s"] = 60
            ac.write_json_atomic(proj / "sound" / "music.json", music)
            with self.assertRaisesRegex(ac.StudioError, "runs past its scene"):
                mix.plan_mix(proj)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not available")
class MixIntegrationTests(unittest.TestCase):
    """The example's sound design over speech-like stand-in narration at the fixture's measured durations."""

    def test_example_mix_meets_targets_and_is_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "zz-mix"
            shutil.copytree(EXAMPLE_DIR, proj)
            narr = ac.load_json(proj / "narration" / "narration.json")
            for seg in narr["segments"]:
                make_audio(proj / seg["file"], float(seg["duration_s"]), speechy=True, codec="libmp3lame")
            result = mix.mix(proj, logger=QUIET, allow_procedural=True)
            r = result["report"]
            self.assertTrue(r["pass"], r["problems"])
            self.assertAlmostEqual(r["master"]["integrated_lufs"], -14.0, delta=1.0)
            self.assertLessEqual(r["master"]["true_peak_dbtp"], -1.0)
            self.assertGreaterEqual(r["narration_over_music_lu"], 15.0)
            for k in mix.STEMS:
                self.assertIsNotNone(r["stems"][k]["integrated_lufs"], k)
            tl = ac.load_json(proj / "plans" / "timeline.json")
            want = round(tl["total_duration_s"] * 48000)
            for k in (*mix.STEMS, "master"):
                path = proj / "sound" / "stems" / f"{k}.wav"
                info = ac.probe_audio(path)
                self.assertEqual((info["codec"], info["sample_rate"], info["channels"]), ("pcm_s24le", 48000, 2), k)
                self.assertEqual(round(ac.decoded_duration(path) * 48000), want, k)
            sound = ac.load_json(proj / "sound" / "sound.json")
            self.assertEqual(schemas.validate(sound, "sound"), [])
            self.assertEqual(sound["mix_report"]["inputs_hash"], r["inputs_hash"])
            before = ac.sha256_file(proj / "sound" / "sound.json")
            again = mix.mix(proj, logger=QUIET, allow_procedural=True)["report"]
            self.assertEqual(again["master"], r["master"])
            self.assertEqual(again["stems"], r["stems"])
            self.assertEqual(ac.sha256_file(proj / "sound" / "sound.json"), before)  # unchanged measurements → no rewrite
            preview = mix.mix(proj, preview=True, logger=QUIET, allow_procedural=True)["report"]
            self.assertTrue(preview["master"]["file"].startswith("sound/stems/preview/"))
            self.assertEqual(ac.sha256_file(proj / "sound" / "sound.json"), before)


if __name__ == "__main__":
    unittest.main()
