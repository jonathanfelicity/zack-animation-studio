"""Automated media checks on a video file (A1–A8 of the QC checklist).

Input: a video path and a DeliverySpec built from the project (timeline, storyboard, music, audio config).
Output: qc check dicts in the qc.schema.json shape. Check ids, severities and thresholds follow
.claude/skills/quality-control-director/references/qc-checklist.md and automated-checks.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

import media_probe

Window = tuple[float, float]


def mk(cid: str, category: str, severity: str, status: str, detail: str, measured: Any = None,
       scene_id: str | None = None, evidence: list[str] | None = None, fix: str | None = None, automated: bool = True) -> dict[str, Any]:
    check: dict[str, Any] = {"id": cid, "category": category, "severity": severity, "status": status, "automated": automated, "detail": detail}
    if scene_id:
        check["scene_id"] = scene_id
    if measured is not None:
        check["measured"] = measured
    if evidence:
        check["evidence"] = evidence
    if fix and status in ("fail", "warn", "skipped"):
        check["fix"] = fix
    return check


@dataclass
class SceneWindow:
    id: str
    start_s: float  # global, inclusive
    end_s: float  # global, exclusive
    narration_onset_s: float | None = None  # global expected onset of narration
    narration: list[Window] = field(default_factory=list)  # global sentence windows


@dataclass
class DeliverySpec:
    width: int | None
    height: int | None
    fps: int
    total_frames: int
    scenes: list[SceneWindow]
    holds: list[Window] = field(default_factory=list)  # planned still picture (post-roll etc.)
    planned_dark: list[Window] = field(default_factory=list)  # dip-to-black transitions
    planned_silence: list[Window] = field(default_factory=list)  # music drops / vacuum beats
    loudness: dict[str, float] = field(default_factory=lambda: {"target_lufs": -14.0, "true_peak_dbtp": -1.0, "lra": 11.0})
    aspect_only: bool = False  # preview: check the aspect ratio, not the exact size
    audio_rate: int = 48000
    audio_channels: int = 2

    @property
    def duration_s(self) -> float:
        return self.total_frames / self.fps

    def scene_at(self, t: float) -> str | None:
        for sc in self.scenes:
            if sc.start_s <= t < sc.end_s:
                return sc.id
        return self.scenes[-1].id if self.scenes and t >= self.scenes[-1].start_s else None


def _covered(interval: tuple[float, float], windows: list[Window], tol: float) -> bool:
    start, end = interval
    return any(w0 - tol <= start and end <= w1 + tol for w0, w1 in windows)


def _overlaps(interval: tuple[float, float], windows: list[Window]) -> bool:
    start, end = interval
    return any(start < w1 and end > w0 for w0, w1 in windows)


def _ratio(text: str | None) -> Fraction | None:
    try:
        return Fraction(text) if text and text != "0/0" else None
    except (ValueError, ZeroDivisionError):
        return None


def missing_deliverable_checks(path: str, kind: str = "final") -> list[dict[str, Any]]:
    """A blocker that cannot run is a fail; non-blockers are skipped with the reason."""
    why = f"Deliverable {path} does not exist, so it cannot be measured."
    fix = "video-editor: export the delivery, then re-run QC."
    if kind == "preview_review":
        return [mk("preview_complete", "render", "blocker", "fail", why, fix="lighting-rendering: render and join the preview, then re-run.")]
    return [
        mk("aspect_resolution", "aspect", "blocker", "fail", why + " (a blocker that cannot run is a fail)", fix=fix),
        mk("delivery_fps", "delivery", "blocker", "fail", why, fix=fix),
        mk("delivery_frame_count", "delivery", "blocker", "fail", why, fix=fix),
        mk("audio_present", "audio", "blocker", "fail", why, fix=fix),
        mk("audio_loudness", "audio", "major", "skipped", "Skipped: " + why),
        mk("render_black_frames", "render", "major", "skipped", "Skipped: " + why),
        mk("render_frozen", "render", "major", "skipped", "Skipped: " + why),
    ]


def run_media_checks(video: Path, spec: DeliverySpec, kind: str = "final", narration_stem: Path | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run every automated media check. Returns (checks, raw measurements for evidence/logs)."""
    checks: list[dict[str, Any]] = []
    info = media_probe.probe(video)
    vids, auds, subs = media_probe.streams(info, "video"), media_probe.streams(info, "audio"), media_probe.streams(info, "subtitle")
    v = vids[0] if vids else {}
    a = auds[0] if auds else None
    duration = float(info.get("format", {}).get("duration") or 0.0)
    frame = 1.0 / spec.fps
    raw: dict[str, Any] = {"probe": info}

    # ---- A1: resolution / aspect --------------------------------------------------------------
    w, h, sar = v.get("width"), v.get("height"), v.get("sample_aspect_ratio", "1:1")
    sar_ok = sar in (None, "1:1", "0:1", "N/A")
    if spec.aspect_only:
        want = Fraction(spec.width, spec.height) if spec.width and spec.height else None
        ok = bool(w and h and want and abs(Fraction(w, h) - want) < Fraction(1, 200)) and sar_ok
        checks.append(mk("preview_aspect", "aspect", "major", "pass" if ok else "fail",
                         f"Preview is {w}×{h} (SAR {sar}); delivery aspect is {spec.width}:{spec.height}.",
                         {"width": w, "height": h, "sar": sar}, fix="lighting-rendering: render the preview at the delivery aspect."))
    else:
        ok = w == spec.width and h == spec.height and sar_ok
        checks.append(mk("aspect_resolution", "aspect", "blocker", "pass" if ok else "fail",
                         f"Video is {w}×{h}, SAR {sar}; delivery needs {spec.width}×{spec.height}, SAR 1:1.",
                         {"width": w, "height": h, "sar": sar, "expected": [spec.width, spec.height]},
                         fix="video-editor: re-export at the delivery resolution."))

    # ---- A1: fps (CFR) ------------------------------------------------------------------------
    r, avg = _ratio(v.get("r_frame_rate")), _ratio(v.get("avg_frame_rate"))
    fps_ok = r == spec.fps and avg == spec.fps
    checks.append(mk("delivery_fps", "delivery", "blocker" if kind == "final" else "major", "pass" if fps_ok else "fail",
                     f"r_frame_rate {v.get('r_frame_rate')}, avg_frame_rate {v.get('avg_frame_rate')}; expected {spec.fps}/1 constant.",
                     {"r_frame_rate": v.get("r_frame_rate"), "avg_frame_rate": v.get("avg_frame_rate"), "expected": spec.fps},
                     fix="video-editor: export at the timeline fps with a constant frame rate (-r, -fps_mode cfr)."))

    # ---- A2: frame count and duration ---------------------------------------------------------
    frames = media_probe.count_frames(video)
    raw["decoded_frames"] = frames
    fc_ok = frames == spec.total_frames
    if kind == "final":
        checks.append(mk("delivery_frame_count", "delivery", "blocker", "pass" if fc_ok else "fail",
                         f"Decoded {frames} frames; timeline has {spec.total_frames}.",
                         {"decoded_frames": frames, "expected_frames": spec.total_frames},
                         fix="video-editor: assemble exactly the timeline frames (no padding or dropped frames)."))
        dur_ok = abs(duration - spec.duration_s) <= frame + 1e-6
        checks.append(mk("delivery_duration", "delivery", "major", "pass" if dur_ok else "fail",
                         f"Container duration {duration:.3f}s; expected {spec.duration_s:.3f}s ±1 frame.",
                         {"duration_s": duration, "expected_s": round(spec.duration_s, 4)},
                         fix="video-editor: trim/pad the audio so the container ends on the last video frame."))

    if kind == "final":
        # ---- A1: codec / container / colour --------------------------------------------------
        problems = []
        if v.get("codec_name") != "h264":
            problems.append(f"video codec {v.get('codec_name')} (want h264)")
        if v.get("pix_fmt") != "yuv420p":
            problems.append(f"pix_fmt {v.get('pix_fmt')} (want yuv420p)")
        if "mp4" not in info.get("format", {}).get("format_name", ""):
            problems.append(f"container {info.get('format', {}).get('format_name')} (want mp4)")
        if a is not None:
            if a.get("codec_name") != "aac":
                problems.append(f"audio codec {a.get('codec_name')} (want aac)")
            if str(a.get("sample_rate")) != str(spec.audio_rate):
                problems.append(f"audio rate {a.get('sample_rate')} (want {spec.audio_rate})")
            if a.get("channels") != spec.audio_channels:
                problems.append(f"{a.get('channels')} audio channels (want {spec.audio_channels})")
        faststart = media_probe.moov_before_mdat(video)
        if faststart is False:
            problems.append("moov atom after mdat (no +faststart)")
        checks.append(mk("delivery_codec", "delivery", "major", "fail" if problems else "pass",
                         "; ".join(problems) if problems else "H.264 yuv420p in MP4 with faststart; AAC 48 kHz stereo.",
                         {"video_codec": v.get("codec_name"), "profile": v.get("profile"), "pix_fmt": v.get("pix_fmt"),
                          "audio_codec": a.get("codec_name") if a else None, "sample_rate": a.get("sample_rate") if a else None,
                          "channels": a.get("channels") if a else None, "faststart": faststart},
                         fix="video-editor: -c:v libx264 -pix_fmt yuv420p -c:a aac -ar 48000 -ac 2 -movflags +faststart."))
        tags = {k: v.get(k) for k in ("color_primaries", "color_transfer", "color_space", "color_range")}
        tags_ok = tags["color_primaries"] == "bt709" and tags["color_transfer"] == "bt709" and tags["color_space"] == "bt709" and tags["color_range"] == "tv"
        checks.append(mk("delivery_color_tags", "delivery", "minor", "pass" if tags_ok else "warn",
                         f"Colour tags {tags}; expected bt709 ×3, range tv.", tags,
                         fix="video-editor: add -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv."))
        checks.append(mk("captions_track", "captions", "info", "pass" if subs else "warn",
                         f"{len(subs)} subtitle track(s) in the container ({', '.join(s.get('codec_name', '?') for s in subs) or 'none'}).",
                         {"subtitle_streams": [s.get("codec_name") for s in subs]},
                         fix="video-editor: mux the SRT as a mov_text track."))

    # ---- A3 / A4: black and frozen picture ----------------------------------------------------
    det = media_probe.video_detectors(video, duration)
    raw["video_detectors"] = {"black": det["black"], "freezes": det["freezes"]}
    raw["video_log"] = det["log"]
    tol = 2 * frame
    segments = [b for b in det["black"] if b[2] >= 0.1 - 1e-6]
    unplanned_black = [b for b in segments if not _covered((b[0], b[1]), spec.planned_dark, tol)]
    checks.append(mk("render_black_frames", "render", "major", "fail" if unplanned_black else "pass",
                     (f"{len(unplanned_black)} unplanned black interval(s): " + ", ".join(f"{s:.2f}–{e:.2f}s ({spec.scene_at(s)})" for s, e, _ in unplanned_black))
                     if unplanned_black else f"No unplanned black interval ≥ 0.1 s ({len(segments)} found, all planned).",
                     {"black_intervals": [list(b) for b in segments], "planned_dark": [list(p) for p in spec.planned_dark]},
                     scene_id=spec.scene_at(unplanned_black[0][0]) if unplanned_black else None,
                     fix="lighting-rendering / blender-technical-artist: re-render the black frames (missing camera, light or material)."))
    if kind == "final":
        boundaries = [sc.start_s for sc in spec.scenes[1:]]
        flashes = [b for b in det["black"] if b[2] < 0.1 - 1e-6 and any(abs(b[0] - t) <= tol or abs(b[1] - t) <= tol for t in boundaries)
                   and not _covered((b[0], b[1]), spec.planned_dark, tol)]
        checks.append(mk("transitions_flash_frames", "transitions", "major", "fail" if flashes else "pass",
                         (f"{len(flashes)} black flash frame(s) at cuts: " + ", ".join(f"{s:.3f}s" for s, _, _ in flashes)) if flashes else "No black flash frames at scene cuts.",
                         {"flashes": [list(b) for b in flashes], "cuts_s": boundaries},
                         fix="video-editor: check clip trims at the cut (off-by-one frame)."))
    holds = spec.holds
    unplanned_freeze = [f for f in det["freezes"] if not _covered((f[0], f[1]), holds, tol)
                        and not _covered((f[0], f[1]), [(b[0], b[1]) for b in segments], tol)]
    checks.append(mk("render_frozen", "render", "major", "fail" if unplanned_freeze else "pass",
                     (f"{len(unplanned_freeze)} unplanned freeze(s) ≥ 1 s: " + ", ".join(f"{s:.2f}–{e:.2f}s ({spec.scene_at(s)})" for s, e, _ in unplanned_freeze))
                     if unplanned_freeze else f"No unplanned freeze ≥ 1 s ({len(det['freezes'])} found, all planned holds or black).",
                     {"freezes": [list(f) for f in det["freezes"]], "planned_holds": [list(x) for x in holds]},
                     scene_id=spec.scene_at(unplanned_freeze[0][0]) if unplanned_freeze else None,
                     fix="animation-director: every beat must move something; check the scene's keyframes and render."))

    if kind != "final":
        return checks, raw

    # ---- audio: presence, silence, loudness, clipping, A/V length -----------------------------
    if a is None:
        checks.append(mk("audio_present", "audio", "blocker", "fail", "No audio stream in the file.", {"audio_streams": 0},
                         fix="video-editor: lay the programme mix (sound/stems/master.wav) and re-export."))
        checks.append(mk("audio_loudness", "audio", "major", "skipped", "Skipped: no audio stream to measure."))
        checks.append(mk("sync_av_length", "sync", "major", "skipped", "Skipped: no audio stream."))
        return checks, raw
    ad = media_probe.audio_detectors(video, duration, spec.loudness)
    raw["audio_detectors"] = {k: ad[k] for k in ("silences", "mean_volume_db", "max_volume_db", "integrated_lufs", "true_peak_dbtp", "lra")}
    raw["audio_log"] = ad["log"]
    mean = ad["mean_volume_db"]
    present = mean is not None and mean > -45.0
    checks.append(mk("audio_present", "audio", "blocker", "pass" if present else "fail",
                     f"Audio stream present; mean volume {mean} dB (needs > −45 dB).", {"mean_volume_db": mean},
                     fix="video-editor: the audio stream is empty or near-silent; re-lay the mix."))
    unplanned_sil = [s for s in ad["silences"] if not _overlaps((s[0], s[1]), spec.planned_silence)]
    checks.append(mk("audio_unexpected_silence", "audio", "major", "fail" if unplanned_sil else "pass",
                     (f"{len(unplanned_sil)} unplanned silence(s) ≥ 1 s: " + ", ".join(f"{s:.2f}–{e:.2f}s ({spec.scene_at(s)})" for s, e, _ in unplanned_sil))
                     if unplanned_sil else f"No unplanned silence ≥ 1 s ({len(ad['silences'])} found).",
                     {"silences": [list(s) for s in ad["silences"]], "planned": [list(p) for p in spec.planned_silence]},
                     scene_id=spec.scene_at(unplanned_sil[0][0]) if unplanned_sil else None,
                     fix="sound-designer / music-director: fill the gap with ambience or bed, or plan the drop in music.json silences."))
    target = spec.loudness
    i, tp, lra = ad["integrated_lufs"], ad["true_peak_dbtp"], ad["lra"]
    if i is None or tp is None:
        checks.append(mk("audio_loudness", "audio", "major", "fail", "loudnorm returned no measurement.", fix="video-editor: inspect the audio stream."))
    else:
        problems = []
        severity = "major"
        if abs(i - target["target_lufs"]) > 1.0:
            problems.append(f"integrated {i} LUFS (target {target['target_lufs']} ±1)")
        if tp > target["true_peak_dbtp"]:
            problems.append(f"true peak {tp} dBTP (max {target['true_peak_dbtp']})")
            if tp > 0:
                severity = "blocker"
        if lra is not None and lra > target["lra"]:
            problems.append(f"LRA {lra} LU (max {target['lra']})")
        lufs_tp_fail = any(not p.startswith("LRA") for p in problems)
        status = "fail" if lufs_tp_fail else ("warn" if problems else "pass")
        checks.append(mk("audio_loudness", "audio", severity, status,
                         ("; ".join(problems)) if problems else f"Integrated {i} LUFS, true peak {tp} dBTP, LRA {lra} LU: within spec.",
                         {"integrated_lufs": i, "true_peak_dbtp": tp, "lra": lra, "target": target},
                         fix="video-editor: two-pass loudnorm to the master spec (config/audio.json)."))
    mx = ad["max_volume_db"]
    clip_ok = mx is not None and mx <= -1.0
    checks.append(mk("audio_clipping", "audio", "major", "pass" if clip_ok else "fail",
                     f"max_volume {mx} dB (needs ≤ −1.0 dB); mean {mean} dB.", {"max_volume_db": mx, "mean_volume_db": mean},
                     fix="video-editor: lower the mix or limit before the final loudnorm."))
    vdur = float(v.get("duration") or duration)
    adur = float(a.get("duration") or duration)
    vstart, astart = float(v.get("start_time") or 0), float(a.get("start_time") or 0)
    av_ok = abs(vdur - adur) <= frame + 1e-6 and abs(vstart) < 1e-3 and abs(astart) < 1e-3
    checks.append(mk("sync_av_length", "sync", "major", "pass" if av_ok else "fail",
                     f"Video {vdur:.3f}s from {vstart}, audio {adur:.3f}s from {astart}; |Δ| must be ≤ 1 frame, both from 0.",
                     {"video_s": vdur, "audio_s": adur, "video_start": vstart, "audio_start": astart},
                     fix="video-editor: pad/trim the audio to the video length (apad + -shortest, or atrim)."))

    # ---- A5: narration onsets from the narration stem -----------------------------------------
    if narration_stem and narration_stem.is_file():
        onsets, _ = media_probe.silence_ends(narration_stem)
        results = []
        worst = 0.0
        for sc in spec.scenes:
            if sc.narration_onset_s is None:
                continue
            cands = [o for o in onsets if o >= sc.narration_onset_s - 0.1]
            if not cands:
                results.append({"scene_id": sc.id, "expected_s": sc.narration_onset_s, "found_s": None})
                worst = float("inf")
                continue
            found = min(cands, key=lambda o: abs(o - sc.narration_onset_s))
            delta = round(found - sc.narration_onset_s, 4)
            worst = max(worst, abs(delta))
            results.append({"scene_id": sc.id, "expected_s": round(sc.narration_onset_s, 4), "found_s": round(found, 4), "delta_s": delta})
        if worst <= frame + 1e-6:
            sev, status = "major", "pass"
        elif worst <= 0.2:
            sev, status = "major", "warn"
        else:
            sev, status = "blocker", "fail"
        bad = [r for r in results if r.get("found_s") is None or abs(r.get("delta_s", 9)) > frame + 1e-6]
        checks.append(mk("sync_narration_onset", "sync", sev, status,
                         f"Worst onset offset {worst if worst != float('inf') else 'n/a (not found)'} s over {len(results)} scene(s); ±1 frame passes, > 0.2 s is a blocker.",
                         results, scene_id=bad[0]["scene_id"] if bad else None,
                         fix="video-editor / elevenlabs-voice-director: place each narration file at frame_start + pre_roll."))
    else:
        checks.append(mk("sync_narration_onset", "sync", "major", "skipped",
                         "Skipped: sound/stems/narration.wav not found, so onsets cannot be measured separately from the mix."))
    return checks, raw
