# 0007 — Captions without libass

**Status:** accepted (2026-12-12)

**Context.** The installed FFmpeg 9.1 has no libass and no libfreetype, so the `subtitles` and `drawtext` filters are unavailable.

**Decision.** Captions are designed by the caption-designer as timed chunks from ElevenLabs alignment (`edit/captions.json`), rendered as a transparent overlay (house typography, open-licence font) and composited with FFmpeg's `overlay` filter. An `.srt` sidecar and a `mov_text` soft track are produced as well. Installing an FFmpeg build with libass is an option only with user approval.

**Consequences.** Caption typography is fully controlled and identical across videos. Rendering the overlay is an extra (cheap) render step.
