"""Project-level QC checks: production data, approvals, facts, render frames, narration, captions,
licences and review state (A11, A12 and the captions/narration rules of the QC checklist).

Every function takes a QCContext and returns qc check dicts (qc.schema.json shape).
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

import media_probe  # noqa: E402
from studio_core import asset_usage  # noqa: E402
from studio_core.crosscheck import ERROR  # noqa: E402
from studio_core.jsonio import load_json  # noqa: E402
from studio_core.paths import ROOT, StudioError  # noqa: E402
from studio_core.project import Project, gate_names  # noqa: E402
from video_checks import DeliverySpec, SceneWindow, mk  # noqa: E402

PASSING = ("pass", "pass_with_warnings")
SHORT_FORM = {"youtube_shorts", "tiktok", "instagram_reels"}
MIN_CHUNK_S = 0.5  # caption-designer: shortest comfortable on-screen time (build_captions MIN_DUR_S)
FLASH_CHUNK_S = 0.3  # below this a caption flashes by unread
DARK_TRANSITIONS = {"dip_to_black", "fade_to_black", "fade_from_black"}

# Manual checks the final report must carry before it can pass without a warning (checklist §2–10, auto = no).
MANUAL_FINAL = [
    "render_artifacts", "visual_safe_zones", "narration_clarity", "audio_music_silences", "sync_sfx_hits",
    "sync_action_on_words", "captions_style", "character_consistency", "character_rig_issues", "animation_correct",
    "storyboard_match", "continuity_props", "continuity_lighting", "transitions_match", "visual_quality",
    "framing_subject", "lighting_readability", "pacing_hook", "pacing_dead_air", "visual_originality",
    "factual_onscreen", "factual_speculation_labelled",
]
MANUAL_PREVIEW = [
    "storyboard_match", "framing_subject", "framing_safe_zones", "lighting_readability", "lighting_continuity",
    "pacing_hook", "animation_motion", "continuity_preview", "vfx_present", "originality_preview", "factual_onscreen",
]


@dataclass
class QCContext:
    project: Project
    docs: dict[str, Any]  # schema-valid documents by key

    @property
    def dir(self) -> Path:
        return self.project.dir

    def doc(self, key: str) -> Any | None:
        return self.docs.get(key)

    def path(self, rel: str) -> Path:
        return self.project.dir / rel


def load_context(project: Project) -> QCContext:
    docs, _ = project.load_docs()
    return QCContext(project, docs.data)


# ----- delivery spec -------------------------------------------------------------------------

def build_spec(ctx: QCContext, aspect_only: bool = False) -> DeliverySpec:
    tl = ctx.doc("timeline")
    if not tl:
        raise StudioError("plans/timeline.json is missing or invalid: QC needs the timeline to know what to expect")
    brief = ctx.project.data["brief"]
    fps = tl["fps"]
    edit = ctx.doc("edit") or {}
    width, height = brief["resolution"]["width"], brief["resolution"]["height"]
    outputs = edit.get("outputs") or []
    if outputs:
        width, height = outputs[0]["resolution"]["width"], outputs[0]["resolution"]["height"]
    scenes, holds = [], []
    for sc in tl["scenes"]:
        start = (sc["frame_start"] - 1) / fps
        end = sc["frame_end"] / fps
        audio = sc.get("audio") or {}
        onset = start + audio["offset_s"] if "offset_s" in audio else None
        narration = [(start + s["start_s"], start + s["end_s"]) for s in sc.get("sentences", [])]
        scenes.append(SceneWindow(sc["id"], start, end, onset, narration))
        post = sc.get("post_roll_s", 0) or 0
        if post:
            holds.append((end - post, end))
    dark = []
    sb = ctx.doc("storyboard")
    if sb:
        cut_at = {s.id: s.end_s for s in scenes}
        for sc in sb.get("scenes", []):
            tr = sc.get("transition_out") or {}
            if tr.get("type") in DARK_TRANSITIONS and sc["id"] in cut_at:
                d = max(float(tr.get("duration_s") or 0), 1 / fps)
                dark.append((cut_at[sc["id"]] - d, cut_at[sc["id"]] + d))
    silences = []
    music = ctx.doc("music")
    starts = {s.id: s.start_s for s in scenes}
    if music:
        for gap in music.get("silences", []):
            if gap["scene_id"] in starts:
                t0 = starts[gap["scene_id"]] + gap["at_s"]
                silences.append((t0 - 0.25, t0 + gap["duration_s"] + 0.25))
    try:
        audio_cfg = load_json(ROOT / "config" / "audio.json")
        loud = {"target_lufs": float(audio_cfg["master"]["target_lufs"]), "true_peak_dbtp": float(audio_cfg["master"]["true_peak_dbtp"]), "lra": float(audio_cfg["master"]["lra"])}
        rate, chans = int(audio_cfg.get("sample_rate", 48000)), int(audio_cfg.get("channels", 2))
    except (StudioError, KeyError, ValueError):
        loud, rate, chans = {"target_lufs": -14.0, "true_peak_dbtp": -1.0, "lra": 11.0}, 48000, 2
    edit_loud = (edit.get("audio") or {}).get("loudnorm")
    if edit_loud:
        loud = {"target_lufs": float(edit_loud["target_lufs"]), "true_peak_dbtp": float(edit_loud["true_peak_dbtp"]), "lra": float(edit_loud.get("lra", loud["lra"]))}
    return DeliverySpec(width, height, fps, tl["total_frames"], scenes, holds, dark, silences, loud, aspect_only, rate, chans)


# ----- data and process ----------------------------------------------------------------------

def data_checks(ctx: QCContext, kind: str = "final") -> list[dict[str, Any]]:
    out = []
    schema_errors, issues = ctx.project.validate()
    own = {"qc", "preview_review"}
    errs = [f"{k}: {e}" for k, v in schema_errors.items() if k not in own for e in v]
    errs += [str(i) for i in issues if i.level == ERROR and not set(i.docs) <= own]
    warns = sum(1 for i in issues if i.level != ERROR)
    out.append(mk("data_valid", "data", "blocker", "fail" if errs else "pass",
                  (f"{len(errs)} error(s) in production data: " + "; ".join(errs[:5])) if errs else f"studio.py validate: 0 errors ({warns} warning(s)).",
                  {"errors": len(errs), "warnings": warns, "first_errors": errs[:10]},
                  fix="production-manager: run studio.py validate and fix each error in its owning stage."))
    if kind != "final":
        return out
    stale = {}
    for name in ctx.project.data["stages"]:
        if name in ("qc", "final"):
            continue
        flags = ctx.project.stage_flags(name)
        if flags:
            stale[name] = flags
    out.append(mk("data_fresh", "data", "major", "fail" if stale else "pass",
                  (f"{len(stale)} stage(s) stale or edited since done: " + ", ".join(stale)) if stale else "No stage is stale against its inputs.",
                  stale or None, fix="production-manager: re-run the stale stages in order (studio.py status / resume)."))
    statuses = {g: ctx.project.gate_status(g) for g in gate_names() if g != "final"}
    bad = {g: s for g, s in statuses.items() if s not in ("approved", "not_required")}
    out.append(mk("approvals_valid", "data", "blocker", "fail" if bad else "pass",
                  ("Gates not approved (or void): " + ", ".join(f"{g}={s}" for g, s in bad.items())) if bad else "Topic, script, storyboard and style gates approved or not required, none void.",
                  statuses, fix="production-manager: present each gated artifact to the user and record approvals with studio.py approve."))
    reports = {}
    for key in ("script_quality", "first_listen"):
        doc = ctx.doc(key)
        reports[key] = doc.get("verdict") if doc else None
    sq_ok = all(v in PASSING for v in reports.values())
    out.append(mk("script_qc_passed", "data", "major", "pass" if sq_ok else "fail",
                  f"Script quality verdict {reports['script_quality']}, first listen {reports['first_listen']}.", reports,
                  fix="script-quality-checker / first-listen-reviewer: re-run on the approved script."))
    pr = ctx.doc("preview_review")
    pr_ok = bool(pr and pr.get("verdict") in PASSING)
    out.append(mk("preview_review_passed", "render", "major", "pass" if pr_ok else "fail",
                  f"Preview review verdict: {pr.get('verdict') if pr else 'missing'}.", {"verdict": pr.get("verdict") if pr else None},
                  fix="quality-control-director: run the preview review before the final render."))
    return out


def facts_checks(ctx: QCContext) -> list[dict[str, Any]]:
    script, ledger = ctx.doc("script"), ctx.doc("claims")
    if not script:
        return [mk("facts_sourced", "factual", "blocker", "fail", "script/script.json missing or invalid: claims cannot be audited.",
                   fix="script-writer: restore a valid script.")]
    entries = {c["id"]: c for c in (ledger or {}).get("claims", [])}
    problems, hedged_disputed = [], []
    for claim in script.get("claims", []):
        lid = claim.get("ledger_id")
        entry = entries.get(lid) if lid else None
        if not lid:
            problems.append(f"{claim['id']}: no ledger_id")
        elif not entry:
            problems.append(f"{claim['id']}: ledger entry {lid} missing")
        else:
            if entry.get("needs_verification"):
                problems.append(f"{claim['id']}: {lid} still needs verification")
            if entry.get("disputed"):
                (hedged_disputed if claim.get("hedged") else problems).append(f"{claim['id']}: {lid} is disputed" + (" (hedged)" if claim.get("hedged") else " and not hedged"))
            if entry.get("confidence") == "low" and not claim.get("hedged"):
                problems.append(f"{claim['id']}: {lid} is low confidence and not hedged")
            if entry.get("kind") in ("speculation", "model_estimate") and not claim.get("hedged"):
                problems.append(f"{claim['id']}: {lid} is {entry['kind']} presented without hedging")
            if not entry.get("sources") and entry.get("kind") != "speculation":
                problems.append(f"{claim['id']}: {lid} has no source")
    n = len(script.get("claims", []))
    measured = {"claims": n, "problems": problems, "disputed_hedged": hedged_disputed}
    if problems:
        return [mk("facts_sourced", "factual", "blocker", "fail", f"{len(problems)} claim problem(s): " + "; ".join(problems[:6]), measured,
                   fix="fact-checking-researcher: verify or remove each claim; script-writer: hedge or cut it.")]
    out = [mk("facts_sourced", "factual", "blocker", "pass", f"All {n} script claims link to sourced, verified ledger entries.", measured)]
    if hedged_disputed:
        out.append(mk("facts_disputed_hedged", "factual", "minor", "warn",
                      "Disputed claims used with hedging (allowed, check the wording): " + "; ".join(hedged_disputed) + ".",
                      {"claims": hedged_disputed}, fix="fact-checking-researcher: confirm the hedge wording matches the dispute."))
    return out


# ----- render frames (A11) -------------------------------------------------------------------

def scan_frames(frames_dir: Path, expected: int) -> dict[str, Any]:
    files = {int(p.stem): p for p in frames_dir.glob("*.png") if p.stem.isdigit()} if frames_dir.is_dir() else {}
    missing = sorted(set(range(1, expected + 1)) - set(files))  # contract: scene-local 0001…N
    states = {n: media_probe.png_state(p) for n, p in files.items()}
    return {
        "found": len(files),
        "missing": missing,
        "zero_byte": sorted(n for n, s in states.items() if s == "zero_byte"),
        "invalid": sorted(n for n, s in states.items() if s in ("truncated", "bad_signature")),
    }


def compress(nums: list[int]) -> str:
    if not nums:
        return ""
    parts, start, prev = [], nums[0], nums[0]
    for n in nums[1:] + [None]:  # type: ignore[list-item]
        if n is not None and n == prev + 1:
            prev = n
            continue
        parts.append(f"{start}" if start == prev else f"{start}–{prev}")
        if n is not None:
            start = prev = n
    return ", ".join(parts)


def render_checks(ctx: QCContext, kind: str = "final", decoded_frames: int | None = None) -> list[dict[str, Any]]:
    key = "render" if kind == "final" else "preview"
    manifest = ctx.doc(key)
    cid = "render_complete" if kind == "final" else "preview_complete"
    owner = "lighting-rendering"
    if not manifest:
        return [mk(cid, "render", "blocker", "fail", f"render/{'render' if kind == 'final' else 'preview'}.json missing or invalid.",
                   fix=f"{owner}: run the {'render' if kind == 'final' else 'preview'} stage.")]
    per_scene, incomplete, zero, invalid = {}, [], [], []
    for sc in manifest["scenes"]:
        scan = scan_frames(ctx.path(sc["frames_dir"]), sc["frames_expected"])
        per_scene[sc["scene_id"]] = {"status": sc["status"], "manifest": [sc["frames_rendered"], sc["frames_expected"]], "on_disk": scan["found"],
                                     "missing": compress(scan["missing"]), "zero_byte": compress(scan["zero_byte"]), "invalid": compress(scan["invalid"])}
        if sc["status"] != "done" or sc["frames_rendered"] != sc["frames_expected"] or scan["missing"]:
            incomplete.append(sc["scene_id"])
        if scan["zero_byte"]:
            zero.append(f"{sc['scene_id']} frames {compress(scan['zero_byte'])}")
        if scan["invalid"]:
            invalid.append(f"{sc['scene_id']} frames {compress(scan['invalid'])}")
    out = []
    detail = ("Scenes not complete: " + ", ".join(f"{s} {per_scene[s]['status']} {per_scene[s]['on_disk']}/{per_scene[s]['manifest'][1]}" for s in incomplete)) if incomplete \
        else f"All {len(per_scene)} scenes done with every frame on disk."
    if kind != "final":
        tl = ctx.doc("timeline")
        if decoded_frames is not None and tl and decoded_frames != tl["total_frames"]:
            incomplete.append("preview_video")
            detail += f" Preview video decodes to {decoded_frames} frames; timeline has {tl['total_frames']}."
    out.append(mk(cid, "render", "blocker", "fail" if incomplete else "pass", detail, per_scene,
                  scene_id=incomplete[0] if incomplete and incomplete[0] != "preview_video" else None,
                  fix=f"{owner}: resume the render for the listed scenes (studio.py resume shows the commands)."))
    if kind == "final":
        bad = zero + invalid
        out.append(mk("render_frames_valid", "render", "blocker", "fail" if bad else "pass",
                      ("Invalid frames: " + "; ".join(bad)) if bad else "No zero-byte or truncated PNG frames.",
                      {"zero_byte": zero, "invalid": invalid}, fix=f"{owner}: delete the listed frames and resume the render."))
    return out


# ----- narration ------------------------------------------------------------------------------

def narration_checks(ctx: QCContext) -> list[dict[str, Any]]:
    nar = ctx.doc("narration")
    if not nar:
        return [mk("narration_complete", "narration", "blocker", "fail", "narration/narration.json missing or invalid.",
                   fix="elevenlabs-voice-director: generate narration."),
                mk("narration_provider", "narration", "blocker", "fail", "No narration document, so the provider is unknown.",
                   fix="elevenlabs-voice-director: generate the final narration with ElevenLabs.")]
    problems, measured = [], {}
    for seg in nar["segments"]:
        f = ctx.path(seg["file"])
        vol = media_probe.mean_volume(f) if f.is_file() else None
        measured[seg["id"]] = {"status": seg["status"], "file_exists": f.is_file(), "mean_volume_db": vol}
        if seg["status"] != "ok":
            problems.append(f"{seg['id']} status {seg['status']}")
        elif not f.is_file():
            problems.append(f"{seg['id']} file {seg['file']} missing")
        elif vol is None or vol <= -45.0:
            problems.append(f"{seg['id']} is near-silent ({vol} dB)")
    out = [mk("narration_complete", "narration", "blocker", "fail" if problems else "pass",
              ("Narration problems: " + "; ".join(problems)) if problems else f"All {len(nar['segments'])} narration segments exist and are audible.",
              measured, fix="elevenlabs-voice-director: regenerate the listed segments only.")]
    provider = nar.get("provider")
    ok = provider == "elevenlabs" and not nar.get("draft", False)
    out.append(mk("narration_provider", "narration", "blocker", "pass" if ok else "fail",
                  f"Narration provider is '{provider}'" + (" (marked draft)" if nar.get("draft") else "") + "." + ("" if ok else " Draft narration is for previews and tests only and is never deliverable."),
                  {"provider": provider}, fix="elevenlabs-voice-director: generate the final narration with ElevenLabs (after cost approval)."))
    out.append(audio_source_check(ctx))
    return out


def audio_source_check(ctx: QCContext) -> dict[str, Any]:
    """The user wants ElevenLabs for all audio (2026-12-12) while config/audio.json → procedural.enabled is false."""
    try:
        elevenlabs_only = not bool((load_json(ROOT / "config" / "audio.json").get("procedural") or {}).get("enabled", False))
    except StudioError:
        elevenlabs_only = True
    others = [c["id"] for c in (ctx.doc("sound") or {}).get("cues", []) if "elevenlabs" not in c]
    others += [t["id"] for t in (ctx.doc("music") or {}).get("tracks", []) if "elevenlabs" not in t]
    if not elevenlabs_only:
        return mk("audio_source", "audio", "minor", "pass", "Procedural or registered audio is allowed (config/audio.json).", {"non_elevenlabs": others})
    return mk("audio_source", "audio", "major", "fail" if others else "pass",
              (f"Not made with ElevenLabs: {', '.join(others[:10])}. The user asked for ElevenLabs on all audio." if others
               else "Every sound cue and music track was generated with ElevenLabs."),
              {"non_elevenlabs": others}, fix="sound-designer / music-director: re-plan these with an elevenlabs block and generate them (after cost approval).")


# ----- captions -------------------------------------------------------------------------------

_SRT_TIME = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")


def parse_srt(text: str) -> list[dict[str, Any]]:
    """Strict-enough SRT parser. Raises ValueError on a malformed block."""
    cues = []
    blocks = [b for b in re.split(r"\r?\n\s*\r?\n", text.strip()) if b.strip()]
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip() != ""]
        if len(lines) < 2:
            raise ValueError(f"block too short: {block[:40]!r}")
        idx = 1 if lines[0].strip().isdigit() else 0
        m = _SRT_TIME.search(lines[idx])
        if not m:
            raise ValueError(f"no timing line in block: {block[:40]!r}")
        g = list(map(int, m.groups()))
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text_lines = lines[idx + 1:]
        if not text_lines:
            raise ValueError(f"cue without text at {lines[idx]}")
        cues.append({"start_s": start, "end_s": end, "text": " ".join(t.strip() for t in text_lines)})
    return cues


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", text.lower().replace("’", "'"))


def _srt_path(ctx: QCContext) -> str | None:
    edit, caps = ctx.doc("edit") or {}, ctx.doc("captions") or {}
    return (edit.get("captions") or {}).get("srt_file") or caps.get("srt_file")


def captions_checks(ctx: QCContext, video_duration: float | None) -> list[dict[str, Any]]:
    brief, settings = ctx.project.data["brief"], ctx.project.data.get("settings", {})
    edit, caps = ctx.doc("edit") or {}, ctx.doc("captions")
    ecap = edit.get("captions") or {}
    required = bool(settings.get("captions", True)) and bool(SHORT_FORM.intersection(brief.get("platforms", [])))
    sev = "blocker" if required else "major"
    srt_rel = _srt_path(ctx)
    srt = ctx.path(srt_rel) if srt_rel else None
    out = []
    problems, measured = [], {"srt_file": srt_rel, "required": required}
    if not srt or not srt.is_file():
        problems.append(f"SRT {srt_rel or '(no path in edit.json or captions.json)'} missing")
    burn = ecap.get("burn_in", required)
    overlay_rel = (caps or {}).get("overlay")
    if burn:
        overlay = ctx.path(overlay_rel) if overlay_rel else ctx.path("edit/captions/overlay")
        has_overlay = overlay.is_file() or (overlay.is_dir() and any(overlay.iterdir()))
        measured["overlay"] = str(overlay.relative_to(ctx.dir)) if overlay.is_relative_to(ctx.dir) else str(overlay)
        measured["overlay_present"] = has_overlay
        if not has_overlay:
            problems.append("burn-in requested but no caption overlay was rendered")
    cues: list[dict[str, Any]] = []
    parse_error = None
    if srt and srt.is_file():
        try:
            cues = parse_srt(srt.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            parse_error = str(exc)
    tl = ctx.doc("timeline")
    if cues and tl:
        fps = tl["fps"]
        windows = []
        for sc in tl["scenes"]:
            base = (sc["frame_start"] - 1) / fps
            windows += [(base + s["start_s"], base + s["end_s"]) for s in sc.get("sentences", [])]
        total = sum(e - s for s, e in windows)
        covered = sum(max(0.0, min(e, c["end_s"]) - max(s, c["start_s"])) for s, e in windows for c in cues)
        ratio = covered / total if total else 1.0
        measured["narration_coverage"] = round(ratio, 3)
        if ratio < 0.95:
            problems.append(f"captions cover {ratio:.0%} of narration time (needs ≥ 95%)")
    out.append(mk("captions_present", "captions", sev, "fail" if problems else "pass",
                  ("; ".join(problems)) if problems else f"SRT with {len(cues)} cues" + (", overlay rendered" if burn else "") + ".",
                  measured, fix="caption-designer / video-editor: build captions, render the overlay and export the SRT."))
    if srt and srt.is_file():
        bad = []
        if parse_error:
            bad.append(f"does not parse: {parse_error}")
        prev = 0.0
        for n, c in enumerate(cues, 1):
            if c["end_s"] <= c["start_s"]:
                bad.append(f"cue {n} ends before it starts")
            if c["start_s"] < prev - 1e-3:
                bad.append(f"cue {n} overlaps the previous cue")
            prev = c["end_s"]
            if video_duration is not None and c["end_s"] > video_duration + (1 / 30) + 1e-6:
                bad.append(f"cue {n} ends at {c['end_s']:.3f}s after the video ({video_duration:.3f}s)")
        out.append(mk("captions_srt_valid", "captions", "major", "fail" if bad else "pass",
                      ("SRT problems: " + "; ".join(bad[:6])) if bad else f"SRT parses: {len(cues)} cues, ordered, inside the video.",
                      {"cues": len(cues), "problems": bad[:20]}, fix="caption-designer: rebuild the SRT from captions.json."))
        if cues:
            short = [(n, round(c["end_s"] - c["start_s"], 3)) for n, c in enumerate(cues, 1) if c["end_s"] - c["start_s"] < MIN_CHUNK_S - 1e-6]
            flash = [s for s in short if s[1] < FLASH_CHUNK_S]
            status = "fail" if flash else ("warn" if short else "pass")
            out.append(mk("captions_duration", "captions", "major", status,
                          (f"{len(short)} cue(s) shorter than {MIN_CHUNK_S}s" + (f", {len(flash)} under {FLASH_CHUNK_S}s (unreadable)" if flash else "") + ": "
                           + ", ".join(f"#{n} {d}s" for n, d in short[:8])) if short else f"Every cue is on screen ≥ {MIN_CHUNK_S}s.",
                          {"min_s": MIN_CHUNK_S, "short": short[:20]}, fix="caption-designer: merge or extend the short chunks."))
        script = ctx.doc("script")
        if script and cues:
            want = _words(" ".join(s["text"] for seg in script["segments"] for s in seg["sentences"]))
            got = _words(" ".join(c["text"] for c in cues))
            first_diff = next((i for i, (x, y) in enumerate(zip(want, got)) if x != y), None if len(want) == len(got) else min(len(want), len(got)))
            ok = first_diff is None
            out.append(mk("captions_text", "captions", "major", "pass" if ok else "fail",
                          "Caption words match the script word for word." if ok else
                          f"Caption words diverge from the script at word {first_diff}: script '{' '.join(want[first_diff:first_diff + 4])}' vs captions '{' '.join(got[first_diff:first_diff + 4])}'.",
                          {"script_words": len(want), "caption_words": len(got), "first_difference_at": first_diff},
                          fix="caption-designer: captions must use the script's spelling (not pronunciation spellings)."))
    source = (caps or {}).get("source") or ecap.get("source")
    ok = source == "elevenlabs_alignment"
    why = {"draft_alignment": " It comes from the draft voice; rebuild the captions once the ElevenLabs narration exists."}.get(
        source, " A script estimate is not acceptable on a delivery: time captions from the narration alignment.")
    out.append(mk("captions_timing", "captions", "major", "pass" if ok else "fail",
                  f"Caption timing source is '{source}'." + ("" if ok else why),
                  {"source": source}, fix="caption-designer: rebuild captions from narration/alignment/*.json."))
    return out


# ----- licensing ------------------------------------------------------------------------------

def licensing_checks(ctx: QCContext) -> list[dict[str, Any]]:
    monetized = bool(ctx.project.data["brief"].get("monetized"))
    reg = asset_usage.registry()
    rows, unregistered, not_cleared, no_attr = [], [], [], []
    for asset in asset_usage.used_assets(ctx.docs):
        origin, lic, _ = asset_usage.asset_licence(asset, reg)
        rows.append({"id": asset["id"], "kind": asset["kind"], "origin": origin, "commercial_use": lic.get("commercial_use") if lic else None})
        if lic is None:
            unregistered.append(asset["id"])
            continue
        if lic.get("commercial_use") != "allowed":
            not_cleared.append(f"{asset['id']} ({lic.get('commercial_use')})")
        if lic.get("attribution_required") and not lic.get("attribution_text"):
            no_attr.append(asset["id"])
    problems = []
    if unregistered:
        problems.append(f"{len(unregistered)} unregistered: {', '.join(unregistered[:8])}")
    if monetized and not_cleared:
        problems.append(f"not cleared for commercial use: {', '.join(not_cleared[:8])}")
    status = "fail" if (problems and monetized) else ("warn" if problems or not_cleared else "pass")
    detail = ("; ".join(problems) if problems else f"{len(rows)} used asset(s) registered or studio-generated.")
    if not monetized and not_cleared:
        detail += f" Not monetized, so these are not blocking: {', '.join(not_cleared[:8])}."
    out = [mk("licensing_assets", "licensing", "blocker" if monetized else "major", status, detail,
              {"monetized": monetized, "assets": rows}, fix="sound-designer / music-director / caption-designer: register every used asset with its verified licence.")]
    nar = ctx.doc("narration") or {}
    lc = nar.get("license_check") or {}
    voice_ok = lc.get("commercial_use") == "allowed" and bool(lc.get("checked_at"))
    out.append(mk("licensing_voice", "licensing", "blocker" if monetized else "minor",
                  "pass" if voice_ok else ("fail" if monetized else "warn"),
                  f"Voice licence: plan {lc.get('plan', 'unknown')}, commercial use {lc.get('commercial_use', 'unknown')}, checked {lc.get('checked_at', 'never')}.",
                  {"monetized": monetized, **{k: lc.get(k) for k in ("plan", "commercial_use", "checked_at")}},
                  fix="elevenlabs-voice-director: record the plan and its commercial-use terms in narration.json license_check."))
    out.append(mk("licensing_attribution", "licensing", "major", "fail" if no_attr else "pass",
                  ("Attribution required but no attribution_text: " + ", ".join(no_attr)) if no_attr else "Every asset that needs attribution has its attribution text.",
                  {"missing_attribution_text": no_attr}, fix="Register the attribution text in assets/registry.json for CREDITS.md."))
    return out


# ----- review state ---------------------------------------------------------------------------

def review_checks(ctx: QCContext, kept_manual: set[str], kind: str = "final") -> list[dict[str, Any]]:
    required = MANUAL_FINAL if kind == "final" else MANUAL_PREVIEW
    pending = [c for c in required if c not in kept_manual]
    out = [mk("manual_review_pending", "data", "major", "warn" if pending else "pass",
              (f"{len(pending)} manual check(s) not yet filled (visual-qc-reviewer + Claude + listening review): " + ", ".join(pending))
              if pending else "All manual review checks are filled for this deliverable.",
              {"pending": pending}, fix="quality-control-director: run the visual-qc-reviewer on qc/evidence and the listening review, then merge their checks.")]
    if kind == "final":
        status = ctx.project.gate_status("final")
        out.append(mk("human_review", "data", "info", "pass" if status == "approved" else "warn",
                      "The user approved the final gate after watching the video." if status == "approved"
                      else f"Human review pending (final gate: {status}). Delivery stays blocked until the user watches the video and approves.",
                      {"final_gate": status}, fix="production-manager: show the user the video and qc_report.md and ask for the final approval."))
    return out
