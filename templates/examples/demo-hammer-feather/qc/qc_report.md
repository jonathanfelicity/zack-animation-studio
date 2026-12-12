# QC Report: The Hammer and the Feather (`demo-hammer-feather`)

> Illustrative example fixture (Phase 1). No audio, .blend or render files exist. This report shows what a **failing** QC looks like.

| | |
|---|---|
| **Verdict** | **FAIL: NOT COMPLETE** |
| Deliverable | `edit/demo-hammer-feather_vertical_1080.mp4` (does not exist) |
| Checked | 2026-12-12 by quality-control-director |
| Spec | vertical_1080: 1080×1920 @ 30 fps · −14 LUFS / −1 dBTP |
| Blockers | 5 failed · Majors 0 failed / 1 warned / 1 skipped · Minors 1 warned |

## Summary

NOT COMPLETE. Nothing has been rendered, narrated or exported yet, and the story and storyboard approvals are pending, so five blocker checks fail. Production data is valid (0 schema or cross-check errors) and all four script claims are sourced.

## Blockers (5)

| Check | Scene | Finding | Fix → owner |
|---|---|---|---|
| `approvals_valid` | n/a | Story and storyboard approvals still `pending` | Present story.md and storyboard.md, record approvals → production-manager |
| `render_complete` | s01–s04 | 0/168, 0/186, 0/312, 0/198 frames rendered (all `pending`) | Build and render all scenes → blender-technical-artist, lighting-rendering |
| `aspect_resolution` | n/a | Deliverable missing, so it cannot be measured (counts as fail) | Export vertical_1080 → video-editor |
| `delivery_frame_count` | n/a | Nothing to decode; expected 864 frames | Export, re-run QC → video-editor |
| `narration_complete` | s01–s04 | 4 segments marked ok, 0 audio files present | Generate narration (needs `ELEVENLABS_API_KEY`) → elevenlabs-voice-director |

## Majors and minors

| Check | Severity | Status | Scene | Finding | Fix → owner |
|---|---|---|---|---|---|
| `licensing_assets` | major | warn | n/a | 11 sound assets (12 cues) not in `assets/registry.json`; 2 needs in `missing[]`; not monetized | Source/synthesise and register with licences → sound-designer |
| `audio_loudness` | major | skipped | n/a | No deliverable to measure | Runs after export |
| `licensing_voice` | minor | warn | n/a | Voice plan and licence unknown; fine for a non-monetized draft | Record the plan in `license_check` → elevenlabs-voice-director |

## Passed

| Check | Detail |
|---|---|
| `data_valid` | `studio.py validate`: 0 errors, 28 warnings (missing media and unregistered sounds, expected in a fixture) |
| `facts_sourced` | c01–c04 sourced, high confidence, each mapped to sentences |

## Render status

| Scene | Status | Frames | Missing / invalid |
|---|---|---|---|
| s01 | pending | 0/168 | all |
| s02 | pending | 0/186 | all |
| s03 | pending | 0/312 | all |
| s04 | pending | 0/198 | all |

## Recommendations / re-run order

1. Obtain story and storyboard approvals → production-manager
2. Generate narration and rebuild the timeline → elevenlabs-voice-director
3. Build and render s01–s04 → blender-technical-artist → lighting-rendering
4. Source and register the 11 sound assets → sound-designer
5. Assemble vertical_1080 → video-editor, then re-run QC

---
Final approval is the user's decision. A `FAIL` report can never be approved: fix the blockers and re-run QC.
