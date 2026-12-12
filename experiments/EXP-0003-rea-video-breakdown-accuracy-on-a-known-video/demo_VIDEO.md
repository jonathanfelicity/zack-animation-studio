---
videomd: 1
name: demo-hammer-feather-vertical-1080
description: 'Opens on a simple question the viewer can answer in their head; Shows the experiment happening instead of describing it; Explains the cause with a visible force cue Made with (inferred): 3D render 100%'
source:
  file: demo-hammer-feather_vertical_1080.mp4
  sha256: baa01e052325c7b0a19ab413bbcd0dc66748b00a79b4d8c570ed3c9c8e6c6445
  duration: 26.833
  size: 1080x1920
  fps: 30.0
  aspect: '9:16'
shots: 6
lang: en
made_mix:
  cg_3d: 1.0
confidence: 0.806
readers:
- tools
- agent
open_questions: 2
generator:
  name: rea-video
  version: 0.1.0
---

# demo-hammer-feather_vertical_1080.mp4

**Verdict** (inferred): Mixed production: 3D render 100%; overlays: text labels, subtitles (composited in code / an editor); audio: voice + music 139.7BPM (to confirm, leaning stock library music) + 8 possible sound effects (unconfirmed signal candidates); packaging: 24 subtitle lines, text labels ×2, 7 possible sound effects at text / sticker pops (unconfirmed)
**Narrative**: #01 grab attention → #02 show evidence → #03 add information → #04 turn → #05 add information → #06 deliver the conclusion
**Made with** (inferred, by duration): 3D render 100%
**Remake**: 6 3D render shots → 4 generation units, 4 MiniMax H3 / H3 Max calls

## Next steps

- Remake: Capsule Cinema does the generation, assembly and checks. `rea-video remake <this dir>` hands over to it, does what can be done automatically and keeps the original elsewhere; `remake/status.md` says per shot what is left. Add incoming clips to `remake/mine.json` and run it again
- AI shots: prompts are in the generation units of `video/remake.md`; for automatic generation use Capsule Cinema: `scripts/remake_reference.py prepare <this dir>`, then `run <jobs.json> --dry-run` (paid: ask the user first)

## Open questions

- No AI listened to the soundtrack (the review covered the picture only): real voice versus TTS is inferred from the waveform; the effects were picked off the mix…
- music source to confirm: most likely stock library music (60%); how to check is under “Sound”

## Map

Read this page first; for detail, open only the file you need. Each line is `path | ~tokens | what is in it · when to read it`; paths are relative to this directory.

```videomd-map
video/timeline.md | 679 | Timeline: one line per shot · what a stretch says, which shots need review, how a shot was made
video/content.md | 252 | Content and structure · what it says, the narrative line, structure, the script
video/cast.md | 50 | Cast, scenes and props · reference images for characters, first-frame prompts
video/sound.md | 795 | Sound · voice, music, sound effects, beats and sources
video/rhythm.md | 411 | Rhythm and key frames · when cuts and transitions happen, shot lengths, the change curve, key frames of each shot
video/packaging.md | 1149 | Packaging · subtitles, styled text, stickers, picture-in-picture: timing and style
video/remake.md | 2742 | Remake plan · generation units, shoots, code builds, real material to collect, acting and emotion
video/shots/*.md | 610 | Per-shot detail, tokens per file on average · checking one shot: what is seen, the inference and its basis, prompts, frames
breakdown.json | 35316 | Full raw data · for programs; a model rarely needs it
shots/ | - | contact sheet, first and last frame of each shot · checking by eye
storyboard.jpg | - | storyboard of the whole video · the whole video at a glance
sfx/ | - | a clip of each sound effect · finding matching effects
packaging/ | - | subtitle files, packaging timeline, sticker frames · remaking subtitles and packaging
frames/ | - | picture scenes: full-size frames, the drawn layer cut out and sampled, measurements · remaking rendered pictures
audio.png | - | waveform and beat chart · seeing the rhythm
```

## How to read

- One shot per line: `#<n> start-end (s) | key value | …`. A key ending in `~` is the tools' inference; keys without it are visible on screen or measured directly.
- `story` job in the story and the point · `seen` what is on screen · `act` acting (emotion, strength, face) · `camera` camera move · `overlay` overlays · `made~` how it was made (inferred) · `material~` where the material came from (inferred) · `remake` remake route · `flag` needs a second look
- Full detail for a shot is in `video/shots/<n>.md` (e.g. `video/shots/07.md`).
- What is “seen” can be checked against the frames; what is “inferred” is the tools' and image readers' judgement, with the basis in each shot file. When they disagree, trust the frames.
