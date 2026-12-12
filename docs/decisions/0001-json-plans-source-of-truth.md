# 0001 — JSON plans are the source of truth

**Status:** accepted (2026-12-12)

**Context.** A video passes through ~25 stages and several engines (Blender, ElevenLabs, FFmpeg). Binary artefacts (`.blend`, frames, audio) can't be diffed or reviewed, and a crash or a bad manual edit inside Blender would otherwise lose decisions.

**Decision.** Every stage writes a JSON document validated against `schemas/<name>.schema.json`. Blender scenes are rebuilt deterministically from the plans by headless scripts. Renders, mixes and videos are regenerable artefacts. Stage completion records sha256 hashes of outputs and consumed inputs, so staleness is computed, never stored.

**Consequences.** Every change is reviewable text. Recovery means re-running from the first untrusted plan. Interactive Blender fixes (via MCP) must be written back into plans or scripts or they are lost on the next rebuild. That is a deliberate constraint.
