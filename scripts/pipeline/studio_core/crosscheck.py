"""Cross-document consistency checks that a single JSON Schema cannot express.

Each check returns Issues tagged with the schema names (documents) involved, so a
stage can be blocked only by problems in its own documents.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .jsonio import sha256_file
from .paths import REGISTRY_PATH, ROOT

ERROR = "error"
WARNING = "warning"
PASSING = ("pass", "pass_with_warnings")
TIME_TOLERANCE_S = 0.05  # rounding slack for estimated (pre-narration) times
_ZERO_HASH = "0" * 64


@dataclass
class Issue:
    level: str
    code: str
    message: str
    docs: tuple[str, ...] = field(default_factory=tuple)

    def __str__(self) -> str:
        return f"[{self.level.upper()} {self.code}] ({', '.join(self.docs)}) {self.message}"


@dataclass
class Docs:
    """Loaded, schema-valid documents of one project keyed by document key (schema name unless config/pipeline.json sets 'key')."""

    project_dir: Path
    data: dict[str, Any]
    paths: dict[str, Path]

    def get(self, name: str) -> Any | None:
        return self.data.get(name)


def _word_count(text: str) -> int:
    return len(text.split())


def _scene_ids(script: dict) -> list[str]:
    return [seg["id"] for seg in script["segments"]]


def _frame_tol(fps: int) -> float:
    return 1.0 / fps + 1e-6


def check_script(d: Docs) -> list[Issue]:
    script = d.get("script")
    if not script:
        return []
    issues: list[Issue] = []
    ids = _scene_ids(script)
    expected = [f"s{i:02d}" for i in range(1, len(ids) + 1)]
    if ids != expected:
        issues.append(Issue(ERROR, "script_scene_ids", f"segment ids must be consecutive from s01: got {ids}", ("script",)))
    total_words = 0
    for seg in script["segments"]:
        sentence_ids = [s["id"] for s in seg["sentences"]]
        want = [f"{seg['id']}.{i}" for i in range(1, len(sentence_ids) + 1)]
        if sentence_ids != want:
            issues.append(Issue(ERROR, "script_sentence_ids", f"{seg['id']}: sentence ids must be {want}, got {sentence_ids}", ("script",)))
        words = sum(_word_count(s["text"]) for s in seg["sentences"])
        total_words += words
        if abs(words - seg["word_count"]) > 1:
            issues.append(Issue(WARNING, "script_segment_words", f"{seg['id']}: word_count {seg['word_count']} but sentences contain {words}", ("script",)))
    if abs(total_words - script["word_count"]) > max(2, int(0.02 * total_words)):
        issues.append(Issue(WARNING, "script_total_words", f"word_count {script['word_count']} but sentences contain {total_words}", ("script",)))
    target = script["target_duration_s"]
    est = script["estimated_duration_s"]
    if not (0.8 * target <= est <= 1.15 * target):
        issues.append(Issue(WARNING, "script_duration", f"estimated {est:.1f}s is outside 80–115% of the {target}s target", ("script",)))
    all_sentences = {s["id"] for seg in script["segments"] for s in seg["sentences"]}
    for claim in script.get("claims", []):
        unknown = sorted(set(claim["sentence_ids"]) - all_sentences)
        if unknown:
            issues.append(Issue(ERROR, "script_claim_refs", f"claim {claim['id']} references unknown sentences {unknown}", ("script",)))
        if claim["confidence"] == "low" and not claim.get("hedged"):
            issues.append(Issue(WARNING, "script_low_confidence", f"claim {claim['id']} is low confidence and not hedged", ("script",)))
    return issues


def check_storyboard(d: Docs) -> list[Issue]:
    script, board = d.get("script"), d.get("storyboard")
    if not board:
        return []
    issues: list[Issue] = []
    for scene in board["scenes"]:
        sid = scene["id"]
        for beat in scene["beats"]:
            if not beat["id"].startswith(sid + "."):
                issues.append(Issue(ERROR, "storyboard_beat_prefix", f"beat {beat['id']} is not prefixed with {sid}", ("storyboard",)))
            outside = [s for s in beat["sentence_ids"] if not s.startswith(sid + ".")]
            if outside:
                issues.append(Issue(ERROR, "storyboard_beat_sentences", f"beat {beat['id']} references sentences of another scene: {outside}", ("storyboard",)))
            start, end = beat.get("est_start_s"), beat.get("est_end_s")
            if (start is None) != (end is None):
                issues.append(Issue(WARNING, "storyboard_beat_time_partial", f"beat {beat['id']} has only one of est_start_s/est_end_s", ("storyboard",)))
            elif start is not None:
                if end <= start:
                    issues.append(Issue(ERROR, "storyboard_beat_time_order", f"beat {beat['id']}: est_end_s {end} must be after est_start_s {start}", ("storyboard",)))
                elif end > scene["estimated_duration_s"] + TIME_TOLERANCE_S:
                    issues.append(Issue(WARNING, "storyboard_beat_time_overrun", f"beat {beat['id']} ends at {end}s, after the scene's estimated {scene['estimated_duration_s']}s", ("storyboard",)))
    if not script:
        return issues
    script_ids = _scene_ids(script)
    board_ids = [s["id"] for s in board["scenes"]]
    if board_ids != script_ids:
        issues.append(Issue(ERROR, "storyboard_scene_ids", f"storyboard scenes {board_ids} must equal script segments {script_ids} (same order)", ("storyboard", "script")))
    segs = {seg["id"]: seg for seg in script["segments"]}
    for scene in board["scenes"]:
        seg = segs.get(scene["id"])
        if not seg:
            continue
        seg_sentences = [s["id"] for s in seg["sentences"]]
        if scene["sentence_ids"] != seg_sentences:
            issues.append(Issue(ERROR, "storyboard_sentence_ids", f"{scene['id']}: sentence_ids {scene['sentence_ids']} must equal script {seg_sentences}", ("storyboard", "script")))
        covered = {s for beat in scene["beats"] for s in beat["sentence_ids"]}
        missing = [s for s in seg_sentences if s not in covered]
        if missing:
            issues.append(Issue(ERROR, "storyboard_uncovered_sentence", f"{scene['id']}: sentences without a visual beat: {missing}", ("storyboard",)))
    return issues


def check_cast(d: Docs) -> list[Issue]:
    board, cast = d.get("storyboard"), d.get("cast")
    if not board or not cast:
        return []
    issues: list[Issue] = []
    known = {c["ref"] for c in cast["characters"]} | {r["ref"] for r in cast.get("requests", [])}
    for scene in board["scenes"]:
        for ch in scene["characters"]:
            if ch["ref"] not in known:
                issues.append(Issue(ERROR, "cast_missing_character", f"{scene['id']}: character '{ch['ref']}' is not in cast characters or requests", ("cast", "storyboard")))
    board_scenes = {s["id"] for s in board["scenes"]}
    for c in cast["characters"]:
        stray = sorted(set(c["scenes"]) - board_scenes)
        if stray:
            issues.append(Issue(WARNING, "cast_unknown_scene", f"cast '{c['ref']}' lists scenes not in the storyboard: {stray}", ("cast",)))
        lib = ROOT / "assets" / "characters" / c["library_id"] / "character.json"
        if not lib.is_file():
            issues.append(Issue(WARNING, "cast_library_missing", f"cast '{c['ref']}' library_id '{c['library_id']}' has no {lib.relative_to(ROOT)}", ("cast",)))
    return issues


def check_environments(d: Docs) -> list[Issue]:
    board, envs = d.get("storyboard"), d.get("environments")
    if not board or not envs:
        return []
    issues: list[Issue] = []
    refs = {e["ref"]: e for e in envs["environments"]}
    for scene in board["scenes"]:
        ref = scene["environment"]["ref"]
        if ref not in refs:
            issues.append(Issue(ERROR, "env_missing", f"{scene['id']}: environment '{ref}' is not defined in environments.json", ("environments", "storyboard")))
        elif scene["id"] not in refs[ref]["scenes"]:
            issues.append(Issue(WARNING, "env_scene_list", f"environment '{ref}' does not list scene {scene['id']}", ("environments",)))
    for env in envs["environments"]:
        if "library_id" in env:
            lib = ROOT / "assets" / "environments" / env["library_id"] / "environment.json"
            if not lib.is_file():
                issues.append(Issue(WARNING, "env_library_missing", f"environment '{env['ref']}' library_id has no {lib.relative_to(ROOT)}", ("environments",)))
    return issues


def _hash_matches(recorded: str, path: Path) -> bool | None:
    if recorded == _ZERO_HASH or not path.is_file():
        return None
    return recorded == sha256_file(path)


def check_narration(d: Docs) -> list[Issue]:
    script, narr = d.get("script"), d.get("narration")
    if not narr:
        return []
    issues: list[Issue] = []
    if script:
        ids = [s["id"] for s in narr["segments"]]
        if ids != _scene_ids(script):
            issues.append(Issue(ERROR, "narration_scene_ids", f"narration segments {ids} must equal script segments {_scene_ids(script)}", ("narration", "script")))
        match = _hash_matches(narr["script_hash"], d.paths["script"])
        if match is False:
            issues.append(Issue(WARNING, "narration_stale", "script.json changed after narration was generated (script_hash mismatch)", ("narration",)))
    failed = [s["id"] for s in narr["segments"] if s["status"] != "ok"]
    if failed:
        issues.append(Issue(ERROR, "narration_incomplete", f"segments not ok: {failed}", ("narration",)))
    total = sum(s.get("duration_s", 0) for s in narr["segments"])
    if abs(total - narr["total_duration_s"]) > 0.05:
        issues.append(Issue(WARNING, "narration_total", f"total_duration_s {narr['total_duration_s']} but segments sum to {total:.2f}", ("narration",)))
    for seg in narr["segments"]:
        audio = d.project_dir / seg["file"]
        if not audio.is_file():
            issues.append(Issue(WARNING, "narration_file_missing", f"{seg['id']}: audio file {seg['file']} not found", ("narration",)))
    return issues


def check_timeline(d: Docs) -> list[Issue]:
    tl = d.get("timeline")
    if not tl:
        return []
    issues: list[Issue] = []
    fps = tl["fps"]
    tol = _frame_tol(fps)
    expected_start = 1
    total_frames = 0
    for scene in tl["scenes"]:
        sid = scene["id"]
        if scene["frame_start"] != expected_start:
            issues.append(Issue(ERROR, "timeline_gap", f"{sid}: frame_start {scene['frame_start']} should be {expected_start} (scenes must be contiguous)", ("timeline",)))
        frames = scene["frame_end"] - scene["frame_start"] + 1
        if frames < 1:
            issues.append(Issue(ERROR, "timeline_range", f"{sid}: frame_end before frame_start", ("timeline",)))
        if abs(frames / fps - scene["duration_s"]) > tol:
            issues.append(Issue(ERROR, "timeline_duration", f"{sid}: {frames} frames = {frames / fps:.3f}s but duration_s is {scene['duration_s']}", ("timeline",)))
        if abs(scene["audio"]["offset_s"] - scene["pre_roll_s"]) > 1e-6:
            issues.append(Issue(ERROR, "timeline_offset", f"{sid}: audio.offset_s must equal pre_roll_s", ("timeline",)))
        parts = scene["pre_roll_s"] + scene["audio"]["duration_s"] + scene["post_roll_s"]
        if abs(parts - scene["duration_s"]) > tol:
            issues.append(Issue(ERROR, "timeline_sum", f"{sid}: pre {scene['pre_roll_s']} + audio {scene['audio']['duration_s']} + post {scene['post_roll_s']} = {parts:.3f} ≠ duration {scene['duration_s']}", ("timeline",)))
        for sent in scene.get("sentences", []):
            if not sent["id"].startswith(sid + "."):
                issues.append(Issue(ERROR, "timeline_sentence_prefix", f"{sid}: sentence {sent['id']} belongs to another scene", ("timeline",)))
            if not (0 <= sent["start_s"] < sent["end_s"] <= scene["duration_s"] + tol):
                issues.append(Issue(ERROR, "timeline_sentence_range", f"{sid}: sentence {sent['id']} timing {sent['start_s']}–{sent['end_s']} outside scene", ("timeline",)))
        expected_start = scene["frame_end"] + 1
        total_frames += max(frames, 0)
    if total_frames != tl["total_frames"]:
        issues.append(Issue(ERROR, "timeline_total_frames", f"total_frames {tl['total_frames']} but scenes add to {total_frames}", ("timeline",)))
    if abs(total_frames / fps - tl["total_duration_s"]) > tol:
        issues.append(Issue(ERROR, "timeline_total_duration", f"total_duration_s {tl['total_duration_s']} but frames give {total_frames / fps:.3f}s", ("timeline",)))
    script = d.get("script")
    if script and [s["id"] for s in tl["scenes"]] != _scene_ids(script):
        issues.append(Issue(ERROR, "timeline_scene_ids", "timeline scenes must equal script segments", ("timeline", "script")))
    narr = d.get("narration")
    if narr:
        durations = {s["id"]: s.get("duration_s") for s in narr["segments"]}
        for scene in tl["scenes"]:
            nd = durations.get(scene["id"])
            if nd is not None and abs(nd - scene["audio"]["duration_s"]) > 0.011:
                issues.append(Issue(ERROR, "timeline_audio_mismatch", f"{scene['id']}: timeline audio {scene['audio']['duration_s']}s ≠ narration {nd}s", ("timeline", "narration")))
        match = _hash_matches(tl["narration_hash"], d.paths["narration"])
        if match is False:
            issues.append(Issue(WARNING, "timeline_stale", "narration.json changed after the timeline was computed", ("timeline",)))
    return issues


def _scene_durations(d: Docs) -> dict[str, float]:
    tl = d.get("timeline")
    return {s["id"]: s["duration_s"] for s in tl["scenes"]} if tl else {}


def _fps(d: Docs) -> int:
    tl = d.get("timeline")
    return tl["fps"] if tl else 30


def check_shots(d: Docs) -> list[Issue]:
    shots = d.get("shots")
    if not shots:
        return []
    issues: list[Issue] = []
    durations = _scene_durations(d)
    tol = _frame_tol(_fps(d))
    for scene in shots["scenes"]:
        sid = scene["scene_id"]
        cursor = 0.0
        for shot in scene["shots"]:
            if not shot["id"].startswith(sid + "_"):
                issues.append(Issue(ERROR, "shots_prefix", f"shot {shot['id']} is not prefixed with {sid}", ("shots",)))
            if abs(shot["start_s"] - cursor) > tol:
                issues.append(Issue(ERROR, "shots_gap", f"{shot['id']}: starts at {shot['start_s']}s, expected {cursor:.3f}s (shots must be contiguous)", ("shots",)))
            if shot["end_s"] <= shot["start_s"]:
                issues.append(Issue(ERROR, "shots_range", f"{shot['id']}: end_s must be after start_s", ("shots",)))
            if shot["movement"]["type"] != "static" and "end" not in shot:
                issues.append(Issue(WARNING, "shots_no_end_key", f"{shot['id']}: moving shot without an end camera key", ("shots",)))
            cursor = shot["end_s"]
        if sid in durations and abs(cursor - durations[sid]) > tol:
            issues.append(Issue(ERROR, "shots_coverage", f"{sid}: shots end at {cursor}s but the scene lasts {durations[sid]}s", ("shots", "timeline")))
    if durations:
        planned = {s["scene_id"] for s in shots["scenes"]}
        missing = [sid for sid in durations if sid not in planned]
        if missing:
            issues.append(Issue(ERROR, "shots_missing_scene", f"no shots for scenes {missing}", ("shots",)))
    return issues


def check_animation(d: Docs) -> list[Issue]:
    anim = d.get("animation")
    if not anim:
        return []
    issues: list[Issue] = []
    durations = _scene_durations(d)
    tol = _frame_tol(_fps(d))
    for scene in anim["scenes"]:
        sid = scene["scene_id"]
        dur = durations.get(sid)
        for track in scene["tracks"]:
            if not track["id"].startswith(sid + "_"):
                issues.append(Issue(ERROR, "anim_prefix", f"track {track['id']} is not prefixed with {sid}", ("animation",)))
            if track.get("beat_id") and not track["beat_id"].startswith(sid + "."):
                issues.append(Issue(ERROR, "anim_beat_prefix", f"track {track['id']} beat {track['beat_id']} is from another scene", ("animation",)))
            if track["end_s"] <= track["start_s"]:
                issues.append(Issue(ERROR, "anim_range", f"track {track['id']}: end_s must be after start_s", ("animation",)))
            if dur is not None and track["end_s"] > dur + tol:
                issues.append(Issue(ERROR, "anim_overrun", f"track {track['id']} ends at {track['end_s']}s, scene {sid} lasts {dur}s", ("animation", "timeline")))
            for key in track.get("keyframes", []):
                if dur is not None and key["t"] > dur + tol:
                    issues.append(Issue(ERROR, "anim_key_overrun", f"track {track['id']} has a key at {key['t']}s beyond scene end {dur}s", ("animation",)))
    if durations:
        planned = {s["scene_id"] for s in anim["scenes"]}
        missing = [sid for sid in durations if sid not in planned]
        if missing:
            issues.append(Issue(ERROR, "anim_missing_scene", f"no animation for scenes {missing} (every scene must move)", ("animation",)))
    return issues


HANDS = ("hand_L", "hand_R")


def check_animation_refs(d: Docs) -> list[Issue]:
    """Placements and constraint tracks name things the build must find: check them against the storyboard."""
    anim, board = d.get("animation"), d.get("storyboard")
    if not anim or not board:
        return []
    issues: list[Issue] = []
    scenes = {s["id"]: s for s in board["scenes"]}
    for scene in anim["scenes"]:
        sid = scene["scene_id"]
        sb = scenes.get(sid)
        if sb is None:
            continue
        chars = {c["ref"] for c in sb.get("characters", [])}
        objects = {o["name"] for o in sb.get("objects", [])}
        copies = set()
        for pl in scene.get("placements", []):
            if "copy_of" in pl:
                if pl["copy_of"] not in objects:
                    issues.append(Issue(ERROR, "anim_copy_unknown", f"{sid}: placement '{pl['target']}' copies '{pl['copy_of']}', which is not a storyboard object of {sid}", ("animation", "storyboard")))
                copies.add(pl["target"])
        for track in scene["tracks"]:
            con = track.get("constraint")
            if track["type"] != "constraint" or not con:
                continue
            owner, _, hand = con["parent"].partition(".")
            if owner not in chars:
                issues.append(Issue(ERROR, "anim_constraint_parent", f"track {track['id']}: parent '{con['parent']}' is not a character of {sid} ({sorted(chars) or 'none'})", ("animation", "storyboard")))
            elif hand not in HANDS:
                issues.append(Issue(ERROR, "anim_constraint_parent", f"track {track['id']}: parent '{con['parent']}' must end in .hand_L or .hand_R", ("animation",)))
            if track["target"] not in objects | copies:
                issues.append(Issue(WARNING, "anim_constraint_target", f"track {track['id']}: held object '{track['target']}' is not a storyboard object or copy in {sid}", ("animation", "storyboard")))
    return issues


def check_lighting(d: Docs) -> list[Issue]:
    light, board = d.get("lighting"), d.get("storyboard")
    if not light or not board:
        return []
    planned = {s["scene_id"] for s in light["scenes"]}
    missing = [s["id"] for s in board["scenes"] if s["id"] not in planned]
    if missing:
        return [Issue(ERROR, "lighting_missing_scene", f"no lighting for scenes {missing}", ("lighting",))]
    return []


def _registry_ids() -> set[str] | None:
    if not REGISTRY_PATH.is_file():
        return None
    try:
        return {a["id"] for a in json.loads(REGISTRY_PATH.read_text(encoding="utf-8")).get("assets", [])}
    except (json.JSONDecodeError, KeyError, TypeError):
        return None


def check_sound(d: Docs) -> list[Issue]:
    sound = d.get("sound")
    if not sound:
        return []
    issues: list[Issue] = []
    durations = _scene_durations(d)
    registry = _registry_ids()
    for cue in sound["cues"]:
        dur = durations.get(cue["scene_id"])
        if durations and dur is None:
            issues.append(Issue(ERROR, "sound_unknown_scene", f"cue {cue['id']} references unknown scene {cue['scene_id']}", ("sound",)))
        elif dur is not None and cue["at_s"] >= dur:
            issues.append(Issue(ERROR, "sound_overrun", f"cue {cue['id']} starts at {cue['at_s']}s, scene {cue['scene_id']} lasts {dur}s", ("sound", "timeline")))
        # Studio-generated audio (a "generated" recipe block, scripts/audio/synth.py) has no third-party licence, and
        # ElevenLabs audio (an "elevenlabs" block) is covered by the plan in license_check (checked by QC).
        if registry is not None and not ({"generated", "elevenlabs"} & cue.keys()) and cue["asset_id"] not in registry:
            issues.append(Issue(WARNING, "sound_unregistered", f"cue {cue['id']} asset '{cue['asset_id']}' is not in assets/registry.json", ("sound",)))
        if not (ROOT / cue["file"]).is_file() and not (d.project_dir / cue["file"]).is_file():
            issues.append(Issue(WARNING, "sound_file_missing", f"cue {cue['id']} file {cue['file']} not found", ("sound",)))
    return issues


def check_render(d: Docs) -> list[Issue]:
    return _check_render_manifest(d, "render", "final") + _check_render_manifest(d, "preview", "preview")


def _check_render_manifest(d: Docs, key: str, kind: str) -> list[Issue]:
    render, tl = d.get(key), d.get("timeline")
    if not render:
        return []
    issues: list[Issue] = []
    if render.get("kind", kind) != kind:
        issues.append(Issue(ERROR, "render_kind", f"{key} manifest has kind '{render.get('kind')}', expected '{kind}'", (key,)))
    if not tl:
        return issues
    frames = {s["id"]: s["frame_end"] - s["frame_start"] + 1 for s in tl["scenes"]}
    for scene in render["scenes"]:
        want = frames.get(scene["scene_id"])
        if want is None:
            issues.append(Issue(ERROR, "render_unknown_scene", f"{key} scene {scene['scene_id']} not in timeline", (key,)))
        elif scene["frames_expected"] != want:
            issues.append(Issue(ERROR, "render_frame_count", f"{scene['scene_id']}: frames_expected {scene['frames_expected']} but timeline has {want}", (key, "timeline")))
        if scene["status"] == "done" and scene["frames_rendered"] != scene["frames_expected"]:
            issues.append(Issue(ERROR, "render_done_incomplete", f"{scene['scene_id']}: status done but {scene['frames_rendered']}/{scene['frames_expected']} frames", (key,)))
    missing = [sid for sid in frames if sid not in {s["scene_id"] for s in render["scenes"]}]
    if missing:
        issues.append(Issue(ERROR, "render_missing_scene", f"{key} manifest lacks scenes {missing}", (key,)))
    if render["fps"] != tl["fps"]:
        issues.append(Issue(ERROR, "render_fps", f"{key} fps {render['fps']} ≠ timeline fps {tl['fps']}", (key, "timeline")))
    return issues


def check_edit(d: Docs) -> list[Issue]:
    edit, tl = d.get("edit"), d.get("timeline")
    if not edit or not tl:
        return []
    clip_ids = [c["scene_id"] for c in edit["clips"]]
    scene_ids = [s["id"] for s in tl["scenes"]]
    if clip_ids != scene_ids:
        return [Issue(ERROR, "edit_clips", f"edit clips {clip_ids} must follow timeline scenes {scene_ids}", ("edit", "timeline"))]
    return []


def check_qc(d: Docs) -> list[Issue]:
    return _check_qc_report(d, "qc", "render", "final") + _check_qc_report(d, "preview_review", "preview", "preview_review")


def _check_qc_report(d: Docs, key: str, render_key: str, kind: str) -> list[Issue]:
    qc, render = d.get(key), d.get(render_key)
    if not qc:
        return []
    issues: list[Issue] = []
    if qc.get("kind", kind) != kind:
        issues.append(Issue(ERROR, "qc_kind", f"{key} has kind '{qc.get('kind')}', expected '{kind}'", (key,)))
    if qc["verdict"] in PASSING:
        if not render:
            issues.append(Issue(ERROR, "qc_no_render_manifest", f"{key} passed but there is no {render_key} manifest", (key,)))
        else:
            not_done = [s["scene_id"] for s in render["scenes"] if s["status"] != "done"]
            if not_done:
                issues.append(Issue(ERROR, "qc_pass_with_failed_scenes", f"{key} verdict '{qc['verdict']}' while scenes are not rendered: {not_done}", (key, render_key)))
        deliverable = d.project_dir / qc["deliverable"]
        if not deliverable.is_file():
            issues.append(Issue(ERROR, "qc_deliverable_missing", f"{key} passed but deliverable {qc['deliverable']} does not exist", (key,)))
    return issues


# ----- v2: research, hooks, script review, style, vfx, music, captions -------

def _script_sentences(script: dict) -> list[dict]:
    return [s for seg in script["segments"] for s in seg["sentences"]]


def check_topic(d: Docs) -> list[Issue]:
    topic = d.get("topic")
    if not topic:
        return []
    issues: list[Issue] = []
    ids = [c["id"] for c in topic["candidates"]]
    if len(ids) != len(set(ids)):
        issues.append(Issue(ERROR, "topic_duplicate_ids", f"candidate ids are not unique: {ids}", ("topic",)))
    if topic["selected_id"] not in ids:
        issues.append(Issue(ERROR, "topic_selected_unknown", f"selected_id {topic['selected_id']} is not a candidate", ("topic",)))
    for cand in topic["candidates"]:
        if "total" in cand and abs(cand["total"] - sum(cand["scores"].values())) > 0.01:
            issues.append(Issue(WARNING, "topic_total", f"{cand['id']}: total {cand['total']} ≠ sum of scores {sum(cand['scores'].values())}", ("topic",)))
    return issues


def check_claims(d: Docs) -> list[Issue]:
    """The script's claims must point at ledger entries that are fit to be said."""
    ledger, script = d.get("claims"), d.get("script")
    issues: list[Issue] = []
    if ledger:
        ids = [c["id"] for c in ledger["claims"]]
        if len(ids) != len(set(ids)):
            issues.append(Issue(ERROR, "claims_duplicate_ids", f"ledger ids are not unique: {ids}", ("claims",)))
    if not ledger or not script:
        return issues
    entries = {c["id"]: c for c in ledger["claims"]}
    for claim in script.get("claims", []):
        lid = claim.get("ledger_id")
        if not lid:
            issues.append(Issue(WARNING, "script_claim_unlinked", f"script claim {claim['id']} has no ledger_id", ("script", "claims")))
            continue
        entry = entries.get(lid)
        if not entry:
            issues.append(Issue(ERROR, "script_claim_unknown_ledger", f"script claim {claim['id']} points to missing ledger entry {lid}", ("script", "claims")))
            continue
        if entry["needs_verification"]:
            issues.append(Issue(ERROR, "script_claim_unverified", f"script claim {claim['id']} uses {lid}, which still needs verification", ("script", "claims")))
        if entry["confidence"] == "low" and not claim.get("hedged"):
            issues.append(Issue(ERROR, "script_claim_low_unhedged", f"script claim {claim['id']} uses low-confidence {lid} without hedging", ("script", "claims")))
        if entry["disputed"] and not claim.get("hedged"):
            issues.append(Issue(WARNING, "script_claim_disputed", f"script claim {claim['id']} uses disputed {lid} without hedging", ("script", "claims")))
        if entry["kind"] in ("speculation", "model_estimate") and not claim.get("hedged"):
            issues.append(Issue(ERROR, "script_claim_speculation", f"script claim {claim['id']} presents {entry['kind']} {lid} without hedging", ("script", "claims")))
    return issues


def check_hooks(d: Docs) -> list[Issue]:
    hooks, story = d.get("hooks"), d.get("story")
    if not hooks:
        return []
    issues: list[Issue] = []
    by_id = {c["id"]: c for c in hooks["candidates"]}
    if len(by_id) != len(hooks["candidates"]):
        issues.append(Issue(ERROR, "hooks_duplicate_ids", "hook candidate ids are not unique", ("hooks",)))
    selected = by_id.get(hooks["selected_id"])
    if not selected:
        issues.append(Issue(ERROR, "hooks_selected_unknown", f"selected_id {hooks['selected_id']} is not a candidate", ("hooks",)))
    elif story and story["hook"]["text"].strip() != selected["text"].strip():
        issues.append(Issue(WARNING, "hooks_story_mismatch", f"story.hook.text differs from selected hook {selected['id']}", ("hooks", "story")))
    if len({c["category"] for c in hooks["candidates"]}) < 2:
        issues.append(Issue(WARNING, "hooks_not_distinct", "all hook candidates share one category; offer genuinely different openings", ("hooks",)))
    return issues


def _check_script_review(d: Docs, key: str, hash_code: str) -> list[Issue]:
    review, script = d.get(key), d.get("script")
    if not review or not script:
        return []
    issues: list[Issue] = []
    match = _hash_matches(review["script_hash"], d.paths["script"])
    if match is False:
        issues.append(Issue(ERROR, hash_code, f"{key} was produced for a different version of script.json (script_hash mismatch); rerun it", (key, "script")))
    known = {s["id"] for s in _script_sentences(script)}
    refs = [f["sentence_id"] for f in review.get("flags", [])] if key == "script_quality" else [s["id"] for s in review["sentences"]]
    unknown = sorted(set(refs) - known)
    if unknown:
        issues.append(Issue(ERROR, f"{key}_unknown_sentence", f"{key} references sentences not in the script: {unknown}", (key, "script")))
    return issues


def check_script_quality(d: Docs) -> list[Issue]:
    return _check_script_review(d, "script_quality", "script_quality_stale")


def check_first_listen(d: Docs) -> list[Issue]:
    issues = _check_script_review(d, "first_listen", "first_listen_stale")
    review, script = d.get("first_listen"), d.get("script")
    if review and script:
        want = [s["id"] for s in _script_sentences(script)]
        got = [s["id"] for s in review["sentences"]]
        if got != want:
            issues.append(Issue(ERROR, "first_listen_coverage", f"first-listen must review every sentence once, in order: expected {want}, got {got}", ("first_listen", "script")))
    return issues


def check_style(d: Docs) -> list[Issue]:
    style = d.get("style")
    if not style:
        return []
    registry = _registry_ids()
    font = style["captions"]["font_asset_id"]
    if registry is not None and font not in registry:
        return [Issue(WARNING, "style_font_unregistered", f"caption font '{font}' is not in assets/registry.json", ("style",))]
    return []


def _check_scene_window(d: Docs, key: str, scene_id: str, item_id: str, start: float, end: float | None) -> list[Issue]:
    durations = _scene_durations(d)
    if not durations:
        return []
    dur = durations.get(scene_id)
    if dur is None:
        return [Issue(ERROR, f"{key}_unknown_scene", f"{item_id} references unknown scene {scene_id}", (key, "timeline"))]
    issues = []
    if start >= dur:
        issues.append(Issue(ERROR, f"{key}_overrun", f"{item_id} starts at {start}s, scene {scene_id} lasts {dur}s", (key, "timeline")))
    if end is not None and end > dur + _frame_tol(_fps(d)):
        issues.append(Issue(ERROR, f"{key}_overrun", f"{item_id} ends at {end}s, scene {scene_id} lasts {dur}s", (key, "timeline")))
    return issues


def check_vfx(d: Docs) -> list[Issue]:
    vfx = d.get("vfx")
    if not vfx:
        return []
    issues: list[Issue] = []
    for scene in vfx["scenes"]:
        sid = scene["scene_id"]
        for fx in scene["effects"]:
            if not fx["id"].startswith(sid + "_"):
                issues.append(Issue(ERROR, "vfx_id_prefix", f"effect {fx['id']} is not prefixed with {sid}_", ("vfx",)))
            if fx["end_s"] <= fx["start_s"]:
                issues.append(Issue(ERROR, "vfx_window", f"effect {fx['id']} ends before it starts", ("vfx",)))
            if fx.get("beat_id") and not fx["beat_id"].startswith(sid + "."):
                issues.append(Issue(ERROR, "vfx_beat_scene", f"effect {fx['id']} beat {fx['beat_id']} belongs to another scene", ("vfx",)))
            issues += _check_scene_window(d, "vfx", sid, fx["id"], fx["start_s"], fx["end_s"])
    return issues


def check_music(d: Docs) -> list[Issue]:
    music = d.get("music")
    if not music:
        return []
    issues: list[Issue] = []
    registry = _registry_ids()
    for track in music["tracks"]:
        issues += _check_scene_window(d, "music", track["start_scene"], track["id"], track["start_s"], None)
        if registry is not None and not ({"generated", "elevenlabs"} & track.keys()) and track["asset_id"] not in registry:
            issues.append(Issue(ERROR if (d.get("project") or {}).get("brief", {}).get("monetized") else WARNING, "music_unregistered", f"track {track['id']} asset '{track['asset_id']}' is not in assets/registry.json", ("music",)))
        if not (ROOT / track["file"]).is_file() and not (d.project_dir / track["file"]).is_file():
            issues.append(Issue(WARNING, "music_file_missing", f"track {track['id']} file {track['file']} not found", ("music",)))
    for gap in music.get("silences", []):
        issues += _check_scene_window(d, "music", gap["scene_id"], f"silence at {gap['scene_id']}+{gap['at_s']}s", gap["at_s"], gap["at_s"] + gap["duration_s"])
    return issues


def check_captions(d: Docs) -> list[Issue]:
    caps, tl = d.get("captions"), d.get("timeline")
    if not caps:
        return []
    issues: list[Issue] = []
    style = caps["style"]
    prev_end = 0.0
    prev_id = None
    for chunk in caps["chunks"]:
        cid = chunk["id"]
        if chunk["end_s"] <= chunk["start_s"]:
            issues.append(Issue(ERROR, "captions_window", f"{cid} ends before it starts", ("captions",)))
        if chunk["start_s"] < prev_end - 1e-6:
            issues.append(Issue(ERROR, "captions_overlap", f"{cid} starts at {chunk['start_s']}s before {prev_id} ends at {prev_end}s", ("captions",)))
        prev_end, prev_id = chunk["end_s"], cid
        if len(chunk["text"].split()) > style["max_words"]:
            issues.append(Issue(WARNING, "captions_too_many_words", f"{cid} has {len(chunk['text'].split())} words (max {style['max_words']})", ("captions",)))
        for w in chunk.get("words", []):
            if w["start_s"] < chunk["start_s"] - 1e-6 or w["end_s"] > chunk["end_s"] + 1e-6:
                issues.append(Issue(ERROR, "captions_word_outside", f"{cid}: word '{w['w']}' is timed outside its chunk", ("captions",)))
                break
    if tl:
        fps = tl["fps"]
        total = tl["total_frames"] / fps
        if caps["chunks"] and caps["chunks"][-1]["end_s"] > total + _frame_tol(fps):
            issues.append(Issue(ERROR, "captions_overrun", f"last caption ends at {caps['chunks'][-1]['end_s']}s, video lasts {total:.2f}s", ("captions", "timeline")))
        ranges = {s["id"]: ((s["frame_start"] - 1) / fps, s["frame_end"] / fps) for s in tl["scenes"]}
        for chunk in caps["chunks"]:
            rng = ranges.get(chunk["scene_id"])
            if rng is None:
                issues.append(Issue(ERROR, "captions_unknown_scene", f"{chunk['id']} references unknown scene {chunk['scene_id']}", ("captions", "timeline")))
            elif chunk["start_s"] < rng[0] - _frame_tol(fps) or chunk["start_s"] >= rng[1]:
                issues.append(Issue(WARNING, "captions_scene_mismatch", f"{chunk['id']} starts at {chunk['start_s']}s, outside scene {chunk['scene_id']} ({rng[0]:.2f}–{rng[1]:.2f}s)", ("captions", "timeline")))
        if caps.get("timeline_hash") and _hash_matches(caps["timeline_hash"], d.paths["timeline"]) is False:
            issues.append(Issue(WARNING, "captions_stale", "timeline.json changed after captions were timed (timeline_hash mismatch)", ("captions",)))
    return issues


CHECKS: list[Callable[[Docs], list[Issue]]] = [
    check_topic,
    check_claims,
    check_hooks,
    check_script,
    check_script_quality,
    check_first_listen,
    check_style,
    check_storyboard,
    check_cast,
    check_environments,
    check_narration,
    check_timeline,
    check_shots,
    check_animation,
    check_animation_refs,
    check_lighting,
    check_vfx,
    check_sound,
    check_music,
    check_captions,
    check_render,
    check_edit,
    check_qc,
]


def run_all(docs: Docs) -> list[Issue]:
    issues: list[Issue] = []
    for check in CHECKS:
        try:
            issues.extend(check(docs))
        except (KeyError, TypeError, ValueError) as exc:  # defensive: schema-valid docs should not reach here
            issues.append(Issue(ERROR, "crosscheck_crash", f"{check.__name__} failed: {exc!r}", ()))
    return issues
