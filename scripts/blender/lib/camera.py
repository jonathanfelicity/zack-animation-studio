"""camera pass: one baked camera per shot in plans/shots.json, markers bound for the cuts."""
from __future__ import annotations

from ..cameras import build_shot, shots_of
from .common import BuildError
from .context import BuildContext, PassResult


def run(ctx: BuildContext, res: PassResult) -> None:
    shots = sorted(shots_of(ctx), key=lambda s: s["start_s"])
    if not shots:
        raise BuildError(f"plans/shots.json has no shots for {ctx.scene_id}")
    sensor = float(ctx.docs["shots"].get("sensor_width_mm", 36))
    ctx.scene.timeline_markers.clear()
    if abs(shots[0]["start_s"]) > 1e-6:
        raise BuildError(f"first shot {shots[0]['id']} starts at {shots[0]['start_s']} s, not 0")
    for a, b in zip(shots, shots[1:]):
        if abs(a["end_s"] - b["start_s"]) > 1e-6:
            raise BuildError(f"shots {a['id']} and {b['id']} leave a gap or overlap ({a['end_s']} vs {b['start_s']})")
    if abs(shots[-1]["end_s"] - ctx.duration_s) > 1.0 / ctx.fps:
        res.warn(f"last shot ends at {shots[-1]['end_s']} s, timeline scene is {ctx.duration_s} s", ctx)
    cams = [build_shot(ctx, shot, sensor, res, i == len(shots) - 1) for i, shot in enumerate(shots)]
    ctx.scene.camera = cams[0]
    ctx.cameras = cams
    ctx.scene.frame_set(1)
