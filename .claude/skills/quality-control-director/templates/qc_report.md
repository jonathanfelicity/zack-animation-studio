# QC Report: {{project_title}} (`{{slug}}`)

| | |
|---|---|
| **Verdict** | **{{VERDICT}}** (pass / pass with warnings / FAIL) |
| Deliverable | `{{deliverable}}` · sha256 `{{sha_short}}` |
| Checked | {{checked_at}} by quality-control-director |
| Spec | {{delivery_name}}: {{width}}×{{height}} @ {{fps}} fps · −14 LUFS / −1 dBTP |
| Blockers | {{n_blocker_fail}} failed · Majors {{n_major_fail}} failed / {{n_major_warn}} warned · Minors {{n_minor}} |

## Summary

{{2–4 sentences: is it complete, what is wrong, what happens next.}}

## Blockers ({{n_blocker_fail}})

| Check | Scene | Finding | Fix → owner |
|---|---|---|---|
| `{{id}}` | {{scene}} | {{detail}} | {{fix}} → {{skill}} |

_None_ if empty.

## Majors and minors

| Check | Severity | Status | Scene | Finding | Fix → owner |
|---|---|---|---|---|---|
| `{{id}}` | major | fail / warn | {{scene}} | {{detail}} | {{fix}} |

## Measurements

| Measure | Value | Target | Status |
|---|---|---|---|
| Resolution / SAR | {{w}}×{{h}} / {{sar}} | {{target}} / 1:1 | |
| FPS | {{fps}} | 30/1 | |
| Decoded frames | {{frames}} | {{total_frames}} | |
| Duration | {{dur}} s | {{expected_dur}} s ±1 frame | |
| Integrated loudness | {{lufs}} LUFS | −14 ± 1 | |
| True peak | {{tp}} dBTP | ≤ −1.0 | |
| A/V length difference | {{av_ms}} ms | ≤ 33 ms | |
| Black intervals (unplanned) | {{n_black}} | 0 | |
| Freezes ≥ 1 s (unplanned) | {{n_freeze}} | 0 | |
| Silences ≥ 1 s (unplanned) | {{n_silence}} | 0 | |
| Narration onsets within ±1 frame | {{n_onset_ok}}/{{n_scenes}} | all | |

## Render status

| Scene | Status | Frames | Missing / invalid |
|---|---|---|---|
| s01 | {{status}} | {{rendered}}/{{expected}} | {{missing}} |

## Visual and listening review

| Area | Result | Notes / evidence |
|---|---|---|
| Character consistency | ☐ pass ☐ warn ☐ fail | `qc/evidence/sNN_mid.png` |
| Objects present | | |
| Animation (every beat moves) | | |
| Transitions and flash frames | | |
| Continuity across cuts | | |
| Captions (text, timing, style, safe band) | | |
| Narration clarity | | |
| Safe zones (vertical UI) | | |
| Originality / no brands | | |
| Framing and lighting | | |
| Pacing (hook, dead air, payoff) | | |
| Storyboard match | | |
| On-screen facts vs claim ledger | | |
| visual-qc-reviewer findings merged | | `qc/evidence/` |

Evidence: contact sheet `qc/evidence/contact_sheet.png` · waveform `qc/evidence/waveform.png` · detector logs `qc/evidence/*.txt`

## Licensing

Monetized: **{{monetized}}** · Voice licence: {{voice_commercial}} ({{plan}}, checked {{checked}}) · Assets: {{n_assets}} registered, {{n_not_allowed}} not cleared for commercial use · Attribution lines: {{n_attr}}

## Recommendations / re-run order

1. {{step}} → {{skill}}
2. Re-export (video-editor) → re-run QC

## Human review (the user fills this in)

Watch the whole video once at phone size with sound, then once muted.

| Question | Answer |
|---|---|
| Watched in full (date, device) | |
| Anything confusing, wrong or off-tone? | |
| Captions readable and in sync? | |
| Approve for `output/final/<slug>/`? (yes / changes) | |

---
Final approval is the user's decision. A `FAIL` report can never be approved: fix the blockers and re-run QC.
