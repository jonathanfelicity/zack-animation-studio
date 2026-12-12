# 0002 — Narration is generated before animation (timing lock)

**Status:** accepted (2026-12-12). This deviates from the stage order in the brief; the reason is below.

**Context.** The brief lists narration after Blender production, but also requires ElevenLabs alignment data to synchronise camera changes, character actions, captions, SFX and transitions. TTS duration varies by voice, model, punctuation and speed. Estimated durations drift by 5–15%.

**Decision.** Narration runs immediately after the script gate and storyboard gate. Measured per-scene durations plus pre/post roll produce `plans/timeline.json`. Shots, animation, VFX, sound, music and captions are all timed in scene-local seconds inside that lock.

**Consequences.** No time-stretching audio to fit animation. A script change after narration means regenerating the affected scenes' audio, so cost is controlled by per-scene generation and caching by script hash. Credits are spent only on a human-approved script.
