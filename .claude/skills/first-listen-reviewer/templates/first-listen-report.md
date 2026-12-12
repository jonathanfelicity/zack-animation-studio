<!--
First-listen report. Fill from script/first_listen.json (and script.json for the sentence text).
Audience: the script-writer (to fix) and the user (at the script gate). Quote the listener; don't paraphrase.
-->

# First listen: {title} (script revision {revision})

**Verdict:** {pass | pass_with_warnings | fail} · **Rewrite required:** {yes/no}
**Listener:** {first-listen subagent | human | human, audio playback} · understood {n}/{m} sentences

**What the listener thought it was about:**
> "{understood_summary}"

Intended concept: "{story.central_concept}" → **{matches / does not match}**

## Sentence by sentence

| Id | Sentence | Got it | Pictured | Subject | Flows | Too complex | What they pictured |
|---|---|---|---|---|---|---|---|
| s01.1 | {text} | ✓ | ✓ | ✓ | ✓ | — | {pictured} |
| s02.2 | {text} | ✗ | ✓ | ✗ | ✓ | yes | {pictured} |

## Problems to fix

| Id | Listener's confusion | Their suggested rewrite | Writer's action |
|---|---|---|---|
| {s02.2} | "{confusion}" | "{suggested_rewrite}" | {rewrite / split / name the subject / storyboard must show X} |

**Open questions at the end:** {list, or "none"}

## Next step

- **fail** → script-writer revises the listed sentences; script_qc and first_listen run again on the new version with a fresh listener.
- **pass_with_warnings** → may go to the script gate; the warnings above are shown to the user.
- **pass** → ready for the script gate (with script QC).
