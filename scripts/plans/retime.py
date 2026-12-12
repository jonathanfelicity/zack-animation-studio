#!/usr/bin/env python3
"""Re-anchor the timed plans to a new narration timing.

    uv run scripts/plans/retime.py --project <slug> [--from plans/timeline.previous.json] [--dry-run]

Plans (shots, animation, vfx, sound cues, music) are written in scene-local seconds against
one version of plans/timeline.json. When the narration is regenerated (draft voice → ElevenLabs,
a re-take, an edited sentence), scene lengths and sentence times move. This tool maps every
plan time through a piecewise-linear warp per scene whose knots are the scene start, each
sentence's start and end, and the scene end, old → new. A beat placed "on" a sentence stays on it.

What moves and what keeps its length:
- shots, animation tracks, keyframe times, vfx effects, music tracks and silences: both ends warped;
- looped or ambience sound cues: both ends warped (they cover a span);
- one-shot SFX: start warped, length kept (a thud lasts as long as a thud), clipped to the scene;
- fades, blends, trims and procedural periods are durations and are left unchanged;
- physical motion computed by a recipe (falls at g) stays physical: only its start moves.

It refuses when the two timelines have different scenes or different sentence ids, because a
changed script needs re-planning, not warping. Old plan times are kept in a backup folder.
"""
from __future__ import annotations

import argparse
import bisect
import shutil
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core import schemas  # noqa: E402
from studio_core.jsonio import load_json, now_iso, write_json_atomic  # noqa: E402
from studio_core.paths import StudioError, resolve_project  # noqa: E402

PLAN_DOCS = {
    "plans/shots.json": "shots",
    "plans/animation.json": "animation",
    "plans/vfx.json": "vfx",
    "sound/sound.json": "sound",
    "sound/music.json": "music",
}


class Warp:
    """Piecewise-linear old→new time map for one scene (scene-local seconds)."""

    def __init__(self, old_knots: list[float], new_knots: list[float]):
        pairs = sorted(set(zip(old_knots, new_knots)))
        xs, ys = [pairs[0][0]], [pairs[0][1]]
        for x, y in pairs[1:]:
            if x > xs[-1] + 1e-9 and y >= ys[-1] - 1e-9:
                xs.append(x)
                ys.append(max(y, ys[-1]))
        self.xs, self.ys = xs, ys

    def __call__(self, t: float) -> float:
        xs, ys = self.xs, self.ys
        if t <= xs[0]:
            return ys[0] + (t - xs[0])
        if t >= xs[-1]:
            # past the old end: keep the overshoot unscaled; the clamp below decides what to do
            return ys[-1] + (t - xs[-1])
        i = bisect.bisect_right(xs, t) - 1
        span = xs[i + 1] - xs[i]
        return ys[i] + (t - xs[i]) / span * (ys[i + 1] - ys[i])


# Recipes whose length is set by physics, not by the edit: a fall at g takes sqrt(2h/g)/time_scale
# whatever the narration does. flutter_fall is not here: it lands, then rests until end_s.
FIXED_LENGTH_RECIPES = {"ballistic_fall"}


def scene_knots(scene: dict[str, Any]) -> list[float]:
    knots = [0.0]
    for s in scene.get("sentences", []):
        knots += [float(s["start_s"]), float(s["end_s"])]
    return knots + [float(scene["duration_s"])]


def build_warps(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Warp]:
    old_ids = [s["id"] for s in old["scenes"]]
    new_ids = [s["id"] for s in new["scenes"]]
    if old_ids != new_ids:
        raise StudioError(f"scenes differ ({old_ids} → {new_ids}); re-plan instead of re-timing")
    warps = {}
    for o, n in zip(old["scenes"], new["scenes"]):
        os_ids = [s["id"] for s in o.get("sentences", [])]
        ns_ids = [s["id"] for s in n.get("sentences", [])]
        if os_ids != ns_ids:
            raise StudioError(f"{o['id']}: sentence ids differ ({os_ids} → {ns_ids}); the script changed, so re-plan this scene")
        warps[o["id"]] = Warp(scene_knots(o), scene_knots(n))
    return warps


class Retimer:
    def __init__(self, old: dict[str, Any], new: dict[str, Any]):
        self.warps = build_warps(old, new)
        self.new_dur = {s["id"]: float(s["duration_s"]) for s in new["scenes"]}
        self.old_start = {}
        self.new_start = {}
        acc_o = acc_n = 0.0
        for o, n in zip(old["scenes"], new["scenes"]):
            self.old_start[o["id"]], self.new_start[n["id"]] = acc_o, acc_n
            acc_o += float(o["duration_s"])
            acc_n += float(n["duration_s"])
        self.order = [s["id"] for s in new["scenes"]]
        self.changes = 0
        self.notes: list[str] = []

    def local(self, scene: str, t: float, clamp: bool = True) -> float:
        v = self.warps[scene](float(t))
        if clamp:
            v = min(max(v, 0.0), self.new_dur[scene])
        return round(v, 3)

    def glob(self, scene: str, t: float) -> tuple[str, float]:
        """Warp a time that may run past its scene (beds spanning scenes): map in global time."""
        g = self.old_start[scene] + float(t)
        for sid in self.order:
            start, dur = self.old_start[sid], self.warps[sid].xs[-1]
            if g <= start + dur + 1e-9 or sid == self.order[-1]:
                local_new = self.local(sid, g - start)
                return sid, round(self.new_start[sid] + local_new - self.new_start[scene], 3)
        raise AssertionError("unreachable")

    def set(self, obj: dict[str, Any], key: str, value: float) -> None:
        if abs(float(obj[key]) - value) > 1e-6:
            obj[key] = value
            self.changes += 1

    # ----- per document -------------------------------------------------
    def shots(self, doc: dict[str, Any]) -> None:
        for sc in doc["scenes"]:
            for shot in sc["shots"]:
                self.span(sc["scene_id"], shot)

    def animation(self, doc: dict[str, Any]) -> None:
        for sc in doc["scenes"]:
            sid = sc["scene_id"]
            for track in sc.get("tracks", []):
                recipe = (track.get("procedural") or {}).get("recipe")
                if recipe in FIXED_LENGTH_RECIPES and "start_s" in track and "end_s" in track:
                    length = float(track["end_s"]) - float(track["start_s"])
                    start = self.local(sid, track["start_s"])
                    end = round(start + length, 3)
                    if end > self.new_dur[sid] + 1e-6:
                        self.notes.append(f"{track['id']}: {recipe} lasts {length:.2f}s and now ends "
                                          f"{end - self.new_dur[sid]:.2f}s past the end of {sid}")
                    self.set(track, "start_s", start)
                    self.set(track, "end_s", end)
                    continue
                self.span(sid, track)
                for key in track.get("keyframes", []):
                    if "t" in key:
                        self.set(key, "t", self.local(sid, key["t"]))

    def vfx(self, doc: dict[str, Any]) -> None:
        for sc in doc["scenes"]:
            for fx in sc.get("effects", []):
                self.span(sc["scene_id"], fx)

    def sound(self, doc: dict[str, Any]) -> None:
        for cue in doc["cues"]:
            sid = cue["scene_id"]
            spans = cue.get("loop") or cue.get("kind") == "ambience" or len(cue.get("spans_scenes", [])) > 1
            new_at = self.local(sid, cue["at_s"])
            if "duration_s" in cue and spans:
                _, end_rel = self.glob(sid, float(cue["at_s"]) + float(cue["duration_s"]))
                self.set(cue, "duration_s", round(max(end_rel - new_at, 0.04), 3))
            elif "duration_s" in cue:
                room = self.new_dur[sid] - new_at
                if cue["duration_s"] > room and not cue.get("spans_scenes"):
                    self.notes.append(f"{cue['id']}: one-shot now runs {cue['duration_s'] - room:.2f}s past the end of {sid}")
            self.set(cue, "at_s", new_at)

    def music(self, doc: dict[str, Any]) -> None:
        for tr in doc["tracks"]:
            self.set(tr, "start_s", self.local(tr["start_scene"], tr["start_s"]))
            if tr.get("end_scene") and tr.get("end_s") is not None:
                self.set(tr, "end_s", self.local(tr["end_scene"], tr["end_s"]))
        for gap in doc.get("silences", []):
            sid = gap["scene_id"]
            start = self.local(sid, gap["at_s"])
            end = self.local(sid, float(gap["at_s"]) + float(gap["duration_s"]))
            self.set(gap, "duration_s", round(max(end - start, 0.1), 3))
            self.set(gap, "at_s", start)

    def span(self, sid: str, obj: dict[str, Any]) -> None:
        if "start_s" in obj:
            self.set(obj, "start_s", self.local(sid, obj["start_s"]))
        if "end_s" in obj:
            self.set(obj, "end_s", self.local(sid, obj["end_s"]))


def retime_project(project_dir: Path, previous: Path, dry_run: bool = False) -> dict[str, Any]:
    old = load_json(previous)
    new = load_json(project_dir / "plans" / "timeline.json")
    rt = Retimer(old, new)
    handlers: dict[str, Callable[[dict[str, Any]], None]] = {
        "shots": rt.shots, "animation": rt.animation, "vfx": rt.vfx, "sound": rt.sound, "music": rt.music,
    }
    report: dict[str, Any] = {"from": str(previous), "documents": {}, "notes": rt.notes}
    backup = project_dir / "plans" / "retime_backup" / now_iso().replace(":", "")
    for rel, schema in PLAN_DOCS.items():
        path = project_dir / rel
        if not path.is_file():
            continue
        doc = load_json(path)
        before = rt.changes
        handlers[schema](doc)
        changed = rt.changes - before
        report["documents"][rel] = changed
        if changed and not dry_run:
            errors = schemas.validate(doc, schema)
            if errors:
                raise StudioError(f"{rel} would not validate after re-timing: {errors[:3]}")
            backup.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup / Path(rel).name)
            doc["meta"]["updated_at"] = now_iso()
            doc["meta"]["revision"] = int(doc["meta"].get("revision", 1)) + 1
            note = f"Re-timed to plans/timeline.json by scripts/plans/retime.py ({changed} values)."
            doc["meta"]["notes"] = " ".join(x for x in [doc["meta"].get("notes", ""), note] if x).strip()
            write_json_atomic(path, doc)
    if not dry_run and any(report["documents"].values()):
        report["backup"] = str(backup.relative_to(project_dir))
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--from", dest="previous", help="timeline the plans were written against (default plans/timeline.previous.json)")
    ap.add_argument("--dry-run", action="store_true", help="report what would change, write nothing")
    args = ap.parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
        previous = Path(args.previous) if args.previous else project_dir / "plans" / "timeline.previous.json"
        if not previous.is_absolute() and not previous.exists():
            previous = project_dir / previous
        if not previous.is_file():
            raise StudioError(f"no previous timeline at {previous}; timeline.py keeps one when the timing changes")
        report = retime_project(project_dir, previous, args.dry_run)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for rel, n in report["documents"].items():
        print(f"{rel}: {n} value(s) {'would change' if args.dry_run else 'changed'}")
    for note in report["notes"]:
        print(f"note: {note}")
    if report.get("backup"):
        print(f"previous plan files kept in {report['backup']}")
    print("Re-check with: uv run scripts/pipeline/studio.py validate <slug>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
