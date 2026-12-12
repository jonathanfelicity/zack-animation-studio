# Project Layout

Every production lives in `projects/<slug>/`. `uv run scripts/pipeline/studio.py new` creates the folders and `project.json`, and stages fill in the rest. Paths inside JSON documents are relative to the project folder, or to the studio root for library files under `assets/`. `[name]` is the schema in `schemas/<name>.schema.json`.

```
projects/<slug>/
├── project.json                 # state: brief, settings, stage status + hashes + timings, approvals  [project]
├── research/
│   ├── topic.json               # viral-topic-researcher: scored shortlist + selection       [topic]          ⛔ topic gate
│   ├── claims.json              # fact-checking-researcher: claim ledger                     [claims]
│   ├── report.md                # research summary for humans
│   └── sources/                 # saved excerpts/notes per source (no copyrighted full texts)
├── story/
│   ├── story.json               # story-director                                             [story]
│   ├── hooks.json               # hook-architect: ≥3 evaluated hooks + selection             [hooks]
│   └── story.md
├── script/
│   ├── script.json              # script-writer: selected script, claims linked by ledger_id [script]         ⛔ script gate
│   ├── variants/<id>.json       # alternative scripts (same schema, variant_of)              [script]
│   ├── quality_report.json      # script-quality-checker                                     [script_quality]
│   └── first_listen.json        # first-listen-reviewer                                      [first_listen]
├── storyboard/
│   ├── storyboard.json          # storyboard-director                                        [storyboard]     ⛔ storyboard gate
│   ├── storyboard.md
│   └── contact_sheets/          # one image per scene / for the whole board
├── design/
│   ├── style.json               # visual-style-director                                      [style]          ⛔ style gate (if required)
│   ├── cast.json                # character-designer                                         [cast]
│   └── environments.json        # environment-designer                                       [environments]
├── narration/
│   ├── narration.json           # elevenlabs-voice-director: files, measured durations       [narration]
│   ├── audio/sNN.mp3
│   └── alignment/sNN.json       # character timestamps (captions, beat sync)
├── plans/
│   ├── timeline.json            # timing lock from measured narration                        [timeline]
│   ├── shots.json               # cinematography-director                                    [shots]
│   ├── animation.json           # animation-director                                         [animation]
│   ├── vfx.json                 # visual-effects-artist                                      [vfx]
│   └── lighting.json            # lighting-rendering                                         [lighting]
├── scenes/
│   ├── sNN.blend                # build artefacts (regenerable)
│   ├── previews/sNN.png
│   └── build_report.json        # blender-technical-artist                                   [build_report]
├── sound/
│   ├── sound.json               # sound-designer: SFX + ambience cues                        [sound]
│   ├── music.json               # music-director                                             [music]
│   └── stems/
├── render/
│   ├── preview.json             # preview render manifest (kind preview)                     [render]
│   ├── preview/                 # preview frames + preview mp4
│   ├── render.json              # final render manifest (kind final)                         [render]
│   ├── frames/sNN/####.png
│   └── clips/sNN.mov
├── edit/
│   ├── captions.json            # caption-designer: timed chunks + style                     [captions]
│   ├── captions/captions.srt
│   ├── captions/overlay/        # Blender-rendered transparent caption overlay (no libass)
│   ├── edit.json                # video-editor                                               [edit]
│   └── <slug>_<delivery>.mp4
├── qc/
│   ├── preview_review.json      # preview vs storyboard (kind preview_review)                [qc]
│   ├── qc_report.json           # final QC (kind final)                                      [qc]             ⛔ final gate
│   ├── qc_report.md
│   └── evidence/
├── production_report.md         # time and cost report
└── logs/
    ├── production.log           # human-readable (secrets redacted)
    ├── events.jsonl             # machine-readable stage events
    └── costs.jsonl              # one line per billed API call (service, units, estimated cost)
```

Studio-level data outside projects: `research/{references,transcripts,analyses,topic-backlog,source-library}/`, `analytics/{videos,imports}/`, `assets/`, and `output/{previews,final,reports}/`.

## Naming conventions

| Thing | Pattern | Example |
|---|---|---|
| Project slug | kebab-case | `jupiter-fall-40s` |
| Topic idea | `tNNNN` | `t0007` |
| Ledger claim | `lcNN` | `lc03` |
| Hook candidate | `hN` | `h2` |
| Scene / segment | `sNN` | `s03` |
| Sentence | `sNN.N` | `s03.2` |
| Visual beat | `sNN.bN` | `s03.b1` |
| Camera shot | `sNN_shNN` | `s03_sh02` |
| Animation track | `sNN_tNN` | `s03_t04` |
| VFX effect | `sNN_fxNN` | `s03_fx01` |
| Sound / music cue | `sfxNN`, `ambNN`, `musNN` | `sfx07` |
| Caption chunk | `cNNN` | `c014` |
| Reference analysis | `refNNNN` | `ref0003` |
| Library asset id | kebab or snake, lowercase | `theo`, `moon-surface`, `walk_casual` |
| Blender object names | `<scene>__<role>__<name>` | `s03__char__theo` |
| Blender collections | `ENV`, `CHAR`, `PROP`, `FX`, `CAM`, `LIGHT` | |
