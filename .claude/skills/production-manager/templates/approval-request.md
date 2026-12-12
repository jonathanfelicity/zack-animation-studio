# Approval request templates

Use the block for the gate. Fill every `<…>`, delete rows that do not apply, and keep the message readable in two minutes. End with the question and stop.

---

## Topic gate

**Topic shortlist: <N> ideas** (target <duration> s, <aspect>)

| # | Working title | Premise | Hook | Payoff | Score |
|---|---|---|---|---|---|
| t0001 | <title> | <one sentence> | "<hook>" | <payoff> | <total>/50 |
| … | | | | | |

**Recommended: <id> <title>.** <why, in one or two lines>
- Visual concept: <the single 3D world and camera journey>
- Similar videos: <titles/channels> → ours differs by <angle>
- Fact-check needs: <claims to verify>; difficulty <low/medium/high>

Scores rank these ideas against each other. They do not predict views.

Approve <id>, pick another, or tell me what to change?

---

## Script gate

**Final script: <Title>** (<words> words ≈ <seconds> s, target <target> s)

> s01.1 <sentence>
> s01.2 <sentence>
> …

- **Hook:** "<selected hook>" (<category>), chosen over: "<alt 1>", "<alt 2>" because <reason>
- **Variants:** <id A> <total>/40 vs <id B> <total>/40 → selected <id> because <reason>
- **Script QC:** <verdict>. <each flag: fixed / kept because …>
- **First listen:** <verdict>. The listener understood it as: "<their one-sentence summary>". <confusions, or "no sentence caused confusion">
- **Claims:** <lcNN claim (confidence)>; … <anything hedged, simplified or speculative, said plainly>

Approve this script, or tell me what to change?

---

## Storyboard gate

**Storyboard ready: <Title>** with <N> scenes, ≈<seconds> s (target <target> s)

| # | Narration | What we see | Camera | Assets | Out |
|---|---|---|---|---|---|
| s01 | "<text>" | <beats, short> | <shot size, move> | <required assets> | <transition> |
| … | | | | | |

Contact sheets: <paths, or "not available yet (Phase 4 tool)">
**New assets needed:** <characters/environments/sounds and their licence status>
**Next if approved:** style check, then narration via ElevenLabs (~<chars> characters on voice "<profile>"), design, build, preview render.

Approve this storyboard, or tell me what to change?

---

## Style gate (only when design/style.json requires it)

**Visual style for <Title>:** <deviation: major / new style>

- Change from the house style: <what and why>
- Palette: <swatches>; lighting mood: <mood>; intensity arc: <s01 n → s02 n → …>
- Signature devices: <list>; captions: <font, position, highlight>
- Look-dev: <still paths, or "written description only, stills come in Phase 5">
- Originality: <why this is the studio's own look>

Approve this style, or tell me what to change?

---

## Final gate

**Final video ready: <Title>**

- File: `projects/<slug>/edit/<file>.mp4` (<w>×<h>, <fps> fps, <duration> s)
- Loudness: <LUFS> LUFS integrated, <dBTP> dBTP true peak
- QC: **<verdict>**. <one line per warning, plain words>. Preview review: <verdict>
- Licences: <all cleared for commercial use | non-commercial only | items to replace>
- Attribution to paste in the description: <lines or "none required">

If you approve, I'll package it into `output/final/<slug>/` with captions, credits, production data and the time and cost report. Uploading stays with you.

Approve the final video, or tell me what to change?
