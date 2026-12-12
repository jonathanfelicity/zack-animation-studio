# QC Checklist

Every check QC runs, with its id (used verbatim in `checks[].id`), category (schema enum), severity, whether it is automated, the method and the pass criterion. Commands for automated checks are in `automated-checks.md` (section in brackets). §P applies to `qc/preview_review.json` (`kind: "preview_review"`); §1–10 apply to `qc/qc_report.json` (`kind: "final"`).

Categories added in v2: **framing** (composition, safe zones, subject size), **lighting** (readability, key/fill intent, continuity), **pacing** (hook, beat rhythm, dead air, payoff), **storyboard_match** (beats happen as boarded), **originality** (nothing imitates another channel), **factual** (what is shown and said matches the claim ledger).

Severity meanings: **blocker**, the video is not complete; **major**, must be fixed or explicitly waived by the user before delivery; **minor**, fix if cheap, otherwise note it; **info**, recorded only.

## P. Preview review (stage `preview_review`)

The subject is `render/preview/<slug>_preview.mp4` (50 % resolution, narration laid on). Evidence goes to `qc/evidence/preview/`. Frame-level checks are filled by the visual-qc-reviewer agent and Claude together.

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `preview_complete` | render | **blocker** | yes | `render/preview.json` + A2 on the preview video | Every scene `done`; preview frame count = `timeline.total_frames` |
| `preview_aspect` | aspect | major | yes | ffprobe [A1] | Preview has the delivery aspect ratio (any resolution) |
| `storyboard_match` | storyboard_match | major | no | beat grabs vs `storyboard.json` beats (action, objects, camera, signature device) | Every beat's action, subject and device appear, in order, inside its sentence window |
| `framing_subject` | framing | major | no | beat grabs vs `plans/shots.json` | Subject reads in < 1 s; size and angle as the shot plan says; one idea per frame |
| `framing_safe_zones` | framing | major | no | grabs with the 9:16 guide (top 10 %, right 12 %, bottom 20 %, caption band 62–70 %) | No key action, face, label or effect in a UI zone or under the caption band |
| `lighting_readability` | lighting | major | no | grabs per scene | Subject separated from background; no crushed or clipped key areas; warm key / cool fill per `design/style.json` |
| `lighting_continuity` | lighting | minor | no | grabs per environment | Light direction and colour consistent within an environment |
| `pacing_beats` | pacing | major | yes / no | freezedetect [A4] + watch with narration | Something moves in every beat; no beat ends before its sentence; motion lands on its word |
| `pacing_hook` | pacing | major | no | first 2 s of s01 | Subject and motion in frame 1; the hook image is readable without sound |
| `animation_motion` | visual | major | no | scrub at 50 % speed | Motion plausible (falls accelerate, light objects drift), no popping or sliding |
| `continuity_preview` | continuity | major | no | last frame of N vs first of N+1 | Props, positions and states carry across cuts |
| `vfx_present` | visual | minor | no | grabs vs `plans/vfx.json` windows | Each planned effect visible in its window, readable, not covering the subject |
| `originality_preview` | originality | major | no | watch | No imitation of another channel's characters, branding, title cards or signature devices; no real logos |
| `factual_onscreen` | factual | major | no | on-screen numbers, labels, ladders, tickers vs `research/claims.json` | Every number or label shown matches a sourced ledger claim; imagined parts look and are labelled as imagined |

`studio.py qc <slug> --preview` also runs the automated media checks (aspect, black, freeze, silence, loudness, sync), the data/approval checks and the preview frame scan; the manual rows above are merged in afterwards. Verdict rules are the same as for final QC. A `fail` sends fixes to the owning skills and the affected scenes are re-previewed before the final render.

## 1. Data and process

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `data_valid` | data | blocker | yes | `studio.py validate <slug>` [A12] | 0 errors across all stage documents |
| `data_fresh` | data | major | yes | `studio.py status <slug>` [A12] | No stage stale against its inputs (hash chain); narration/timeline hashes match |
| `approvals_valid` | data | blocker | yes | `project.json → approvals` | Story and storyboard `approved` and not void (artifact hash unchanged) |
| `facts_sourced` | factual | **blocker** | yes | `script.json → claims` + `research/claims.json` [A12] | Every claim links to a ledger entry that is sourced and verified (`needs_verification: false`), and hedged where low-confidence or speculative. An unverified claim, or a disputed one used without hedging, fails |
| `facts_disputed_hedged` | factual | minor | yes | same | Recorded as `warn` when a disputed claim is used with hedging: allowed, check the wording |
| `manual_review_pending` | data | major | yes | manual checks present in the report | Every manual check of §2–10 (or §P) is filled for this deliverable hash; otherwise `warn` listing the missing ids |
| `human_review` | data | info | yes | `project.json → approvals.final` | `pass` once the user approved the final gate; `warn` until then. Delivery refuses without it |
| `script_qc_passed` | data | major | yes | `script/quality_report.json`, `script/first_listen.json` verdicts | Both `pass` or `pass_with_warnings`, and the approved script is the one they reviewed (no `data_fresh` issue) |
| `preview_review_passed` | render | major | yes | `qc/preview_review.json` | Exists, verdict passing, and its fixes were applied before the final render |

## 2. Render

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `render_complete` | render | **blocker** | yes | `render/render.json` + frame scan [A11] | Every required scene `done`, `frames_rendered == frames_expected`, no missing or invalid frames |
| `render_frames_valid` | render | blocker | yes | zero-byte / undecodable scan [A11] | No zero-byte placeholders, no truncated PNGs |
| `render_black_frames` | render | major | yes | blackdetect d=0.1 [A3] | No black interval outside planned dips or darkness |
| `render_frozen` | render | major | yes | freezedetect d=1 [A4] | No freeze ≥ 1 s outside planned holds |
| `render_artifacts` | visual | major | no | contact sheet + scrub at 50 % speed [A9] | No magenta (missing texture), fireflies, flicker between frames, z-fighting, shadow acne, light leaks, clipping through geometry |

## 3. Aspect and delivery

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `aspect_resolution` | aspect | **blocker** | yes | ffprobe [A1] | Exactly the delivery resolution (1080×1920 vertical, 1920×1080 horizontal, 4K variants), SAR 1:1 |
| `delivery_fps` | delivery | blocker | yes | ffprobe [A1] | `r_frame_rate` and `avg_frame_rate` = timeline fps (30/1) |
| `delivery_frame_count` | delivery | blocker | yes | decoded count [A2] | = `timeline.total_frames` exactly |
| `delivery_duration` | delivery | major | yes | `format.duration` [A2] | Within ±1 frame of total_frames / fps |
| `delivery_codec` | delivery | major | yes | ffprobe [A1] | H.264 (HEVC allowed for 4K), yuv420p, AAC 48 kHz stereo, MP4 with faststart |
| `delivery_color_tags` | delivery | minor | yes | ffprobe [A1] | bt709 primaries/transfer/matrix, tv range |
| `visual_safe_zones` | framing | major | no | contact sheet with the 9:16 UI overlay guide | Key action, faces and captions outside the platform UI zones (top 10 %, right 12 %, bottom 20 %) on vertical deliveries |

## 4. Audio and narration

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `audio_present` | audio | **blocker** | yes | ffprobe [A1] | An audio stream exists with real content (mean volume > −45 dB) |
| `narration_provider` | narration | **blocker** | yes | `narration.json → provider` | `elevenlabs`. Local draft narration (`macos_say`) is for previews and tests only |
| `narration_complete` | narration | **blocker** | yes | `narration.json` statuses + onset scan [A5] | Every scene's narration exists and is audible in its timeline window |
| `audio_loudness` | audio | major | yes | ebur128 / loudnorm JSON [A6] | −14 ± 1 LUFS integrated; true peak ≤ −1.0 dBTP (> 0 dBTP → blocker) |
| `audio_clipping` | audio | major | yes | volumedetect [A7] | `max_volume` ≤ −1.0 dB |
| `audio_unexpected_silence` | audio | major | yes | silencedetect d=1 [A5] | No silence ≥ 1 s except planned drops |
| `narration_clarity` | narration | major | no | listen on headphones and laptop speakers | Every word intelligible, no mispronunciation, music and SFX never mask speech, consistent voice across scenes |
| `audio_music_silences` | audio | minor | no | listen at each `music.json → silences[]` time | Music is silent where planned; it ducks under every sentence elsewhere |

## 5. Sync

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `sync_av_length` | sync | major | yes | ffprobe durations [A8] | |video − audio| ≤ 1 frame; both start at 0 |
| `sync_narration_onset` | sync | major (blocker if > 0.2 s) | yes | narration stem onsets vs timeline [A5] | Each scene's narration starts within ±1 frame of `frame_start + pre_roll` |
| `sync_sfx_hits` | sync | major | no | step through 3+ hard-sync cues frame by frame | Transient lands within ±1 frame of the visual contact |
| `sync_action_on_words` | sync | minor | no | watch with the script | Beats peak on or just after their sentence (storyboard intent) |

## 6. Captions

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `captions_present` | captions | major (blocker for short-form platforms when `settings.captions`) | yes | `edit.json → captions`, SRT exists, overlay composited | Captions burned in (short-form) and SRT present; ≥ 95 % of narration time covered |
| `captions_srt_valid` | captions | major | yes | parse the SRT | Parses; cues ordered, non-overlapping, inside the video |
| `captions_duration` | captions | major | yes | SRT cue lengths | Every cue ≥ 0.5 s (`warn` below; `fail` under 0.3 s) |
| `captions_track` | captions | info | yes | ffprobe subtitle streams | A `mov_text` track is muxed |
| `captions_text` | captions | major | yes | SRT words vs `script.json` words (normalised case and punctuation) | Identical word sequence (pronunciation spellings must not leak into captions) |
| `captions_timing` | captions | major | yes / no | SRT cue times vs alignment word times; visual spot-check | `captions.json → source` is `elevenlabs_alignment` (an estimate is a fail on a delivery); cue start within 0.1 s of its first word; never ahead of speech by > 0.15 s |
| `captions_style` | captions | minor | no | frame grabs | House style: font, Bone on 70 % Graphite, Ember Orange active word, 62–70 % band, never over the beat focus |

## 7. Character, objects, animation

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `character_consistency` | character | major | no | per-scene grabs vs `assets/characters/<id>/character.json` + `cast.json` | Same face, hair, proportions and wardrobe colours across scenes; per-scene state as in `cast.json → per_scene_state` |
| `character_rig_issues` | character | major | no | scrub character shots | No mesh tearing, candy-wrapper joints, hands through body, foot sliding or popping |
| `objects_present` | visual | major | yes / no | `scenes/build_report.json → missing[]` empty + grabs vs storyboard `objects` | Every storyboard object visible in its scene |
| `animation_correct` | visual | major | no | watch every beat against the storyboard | Every beat's action happens, in order, readable; physics plausible (falls accelerate; light objects drift) |
| `animation_static_scene` | visual | major | yes / no | freezedetect [A4] + watch | No scene or beat where nothing moves during narration |
| `storyboard_match` | storyboard_match | major | no | watch every beat against `storyboard.json` | Every beat as boarded and approved; any change since the storyboard gate was re-approved |

## 8. Continuity and transitions

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `continuity_props` | continuity | major | no | last frame of scene N vs first of N+1 [A9] | Props, hand used, positions and states carry across cuts unless the story changes them |
| `continuity_lighting` | continuity | minor | no | grabs per environment | Light direction, time of day and colour consistent within an environment |
| `transitions_match` | transitions | major | no | watch each cut | Each cut uses the storyboard `transition_out`; no jump in motion or camera at a hard cut unless intended |
| `transitions_flash_frames` | transitions | major | yes | blackdetect d=0 [A3] at scene boundaries ± 2 frames | No single black or wrong frames at cuts |

## 9. Visual quality

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `visual_quality` | visual | minor | no | full watch at 100 % on a phone-sized window | Exposure readable, subject in focus, no banding on gradients |
| `framing_subject` | framing | minor | no | grabs vs `plans/shots.json` | Composition per house style (one idea per frame, subject reads in < 1 s) |
| `lighting_readability` | lighting | major | no | grabs per scene | Subject separated from background; key areas neither crushed nor clipped |
| `pacing_hook` | pacing | major | no | first 2 s | Subject and motion in frame 1; the hook is readable muted |
| `pacing_dead_air` | pacing | major | no | full watch | No stretch > 1.5 s without new information in picture or sound; the payoff lands before the end card |
| `visual_originality` | originality | major | no | watch | Nothing imitates another channel's characters, branding, title cards or signature devices; no real brands or logos; no likeness of real people |
| `factual_onscreen` | factual | major | no | on-screen numbers and labels vs `research/claims.json` | Every number, label, ladder rung and ticker value matches a sourced claim |
| `factual_speculation_labelled` | factual | major | no | watch the imagined parts against ledger `kind: speculation` | Imagined or dramatised parts are signalled in narration and picture, never shown as established fact |

## 10. Licensing

| id | category | severity | auto | Method | Pass criterion |
|---|---|---|---|---|---|
| `licensing_assets` | licensing | **blocker** if monetized, else major | yes | registry audit [A12] | Every used asset (incl. `music.json` tracks and the caption font) registered with a licence; monetized → all `commercial_use: "allowed"` |
| `licensing_voice` | licensing | **blocker** if monetized, else minor | yes | `narration.json → license_check` [A12] | Plan grants commercial use, checked on a recorded date |
| `licensing_attribution` | licensing | major | yes | registry [A12] | Every `attribution_required` asset has `attribution_text` for `CREDITS.md` |

## Blocker rules (non-negotiable)

The verdict is **fail** if any of these fails, cannot be run, or is skipped:

1. Any required scene unrendered, failed or partial (`render_complete`, `render_frames_valid`)
2. Wrong resolution, aspect, fps or frame count (`aspect_resolution`, `delivery_fps`, `delivery_frame_count`)
3. Missing or misplaced narration (`audio_present`, `narration_complete`, `sync_narration_onset` > 0.2 s)
4. Unlicensed or non-commercial asset or voice in a monetized project (`licensing_assets`, `licensing_voice`)
5. Invalid production data or void approvals (`data_valid`, `approvals_valid`)
6. Captions missing on a short-form delivery that requires them (`captions_present`)

The QC schema rejects a `pass` or `pass_with_warnings` verdict while any blocker is `fail` or `skipped`, and `studio.py validate` rejects a passing verdict while any render scene is not `done`.

## Verdict rules

| Situation | Verdict |
|---|---|
| Any blocker fail or skipped | `fail` |
| Any major `fail` not waived by the user | `fail` |
| No blocker or major fail; some major/minor `warn`, or minor `fail` | `pass_with_warnings` |
| Every blocker and major `pass`; minors pass or warn | `pass` (the schema forbids `pass` with any major warn or fail) |

A user waiver of a major issue is recorded in that check's `detail` ("waived by user on 2026-…: reason"), with status `warn`.
