# scripts/plans: plan maintenance

| Script | Status | What it does |
|---|---|---|
| `retime.py` | exists, tested (`tests/test_retime.py`; run on the demo after its draft narration replaced the example timing) | Re-anchors the timed plans (`plans/shots.json`, `plans/animation.json`, `plans/vfx.json`, `sound/sound.json`, `sound/music.json`) after the narration timing changes. Scene-local times go through a piecewise-linear warp whose knots are each sentence's start and end, so beats stay on their sentence. One-shot SFX keep their length, and fades, blends and recipe periods are untouched. It refuses when the scenes or sentence ids differ, because then the script changed and the scene needs re-planning. |

```bash
uv run scripts/audio/timeline.py --project <slug>        # keeps the replaced timing in plans/timeline.previous.json
uv run scripts/plans/retime.py --project <slug> --dry-run
uv run scripts/plans/retime.py --project <slug>          # backs up the old plan files in plans/retime_backup/<time>/
uv run scripts/pipeline/studio.py validate <slug>
```

When to use: after the narration is regenerated (a draft voice replaced by ElevenLabs, a re-take, a changed reading speed) with the same sentences. Warping is a first pass. Then check the preview: the warp stretches or compresses motion uniformly between sentence boundaries, which can make a gesture faster or slower than intended. Physical motion computed by a recipe keeps its physics: a `ballistic_fall` track (fall time √(2h/g) ÷ time_scale) keeps its length and only its start moves. If that pushes it past the end of the shorter scene, retime prints a note. `flutter_fall` is warped normally because it lands and then rests until `end_s`.
