# 0005 — 25 skills, 5 subagents

**Status:** accepted (2026-12-12)

**Decision.** The 24 suggested skills, plus **lighting-rendering**. Lighting design and reliable, resumable rendering on 24 GB of unified memory (EEVEE vs Cycles Metal, frame recovery, memory budgets) is a distinct specialty the build-focused blender-technical-artist should not also carry. Skills from the first build were renamed to the brief's names (`blender-technical-artist`, `cinematography-director`, `quality-control-director`). Music and captions were split out of sound design and editing into `music-director` and `caption-designer`.

Subagents (`.claude/agents/`) are used only where an isolated context changes the result: first-listen listener, fact-checker, script critic, reference analyst (parallel), visual QC reviewer.

**Consequences.** Each skill owns one stage document (single writer per file). Multi-skill stages are avoided; where two skills collaborate (story + hooks), the stage owner invokes the helper skill.
