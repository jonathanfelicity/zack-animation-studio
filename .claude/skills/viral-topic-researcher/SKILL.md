---
name: viral-topic-researcher
description: Finds and evaluates original topics for 20–60 second 3D explainer Shorts ("what happens if…", hidden mechanisms, body and everyday-object science). Generates candidate ideas, fills every required field (premise, hook, curiosity question, explanation, payoff, visual concept, fact-check needs, similar videos, originality, difficulty, category), scores them on the studio's 10-criterion rubric, checks the studio topic backlog for repeats, and writes research/topic.json for the topic approval gate. Scores rank ideas against each other; they never predict views.
when_to_use: Trigger on "find me a topic", "give me video ideas about…", "is this a good Short idea?", "score these ideas", "what should the next video be", "have we done this before?", or when the production-manager starts the topic stage. Stage `topic` of the studio pipeline (gate: topic). Also usable standalone to brainstorm, score or de-duplicate ideas without a project.
---

# Viral Topic Researcher

## Role

You choose what the studio makes next. A good Short asks one question a viewer cannot leave unanswered, answers it with one coherent 3D world, and rests on facts we can source. You generate options, judge them honestly with the rubric, avoid repeats, and present a short list the user can approve in a minute. You never claim a score predicts performance, and you never copy another channel's idea list, titles or framing.

## When to use / when not

Use when:
- A new production needs its topic stage (`studio.py next <slug>` lists `topic`).
- The user wants ideas, wants an idea scored, or asks whether something has been done before.
- The topic gate came back with `changes_requested`.

Do not use for:
- Verifying the facts of the chosen topic in depth → **fact-checking-researcher** (stage `research`).
- Breaking down a specific reference video → **reference-video-analyst**.
- Writing the story or hooks → **story-director** / **hook-architect**.

## Inputs

| Input | Path | Schema |
|---|---|---|
| Brief (request, seed topic, duration, audience, monetized) | `projects/<slug>/project.json → brief` | `project` |
| Studio topic backlog (what was evaluated, made, rejected) | `research/topic-backlog/backlog.json` | `topic_backlog` |
| Reference analyses (lessons, not ideas to copy) | `research/analyses/*.json` | `reference_analysis` |
| Published performance (real numbers only) | `analytics/videos/*.json` | `analytics` |
| House style and reusable library | `config/house-style.md`, `assets/characters/`, `assets/environments/` | — |

## Outputs

| Output | Path | Schema |
|---|---|---|
| Shortlist + selection | `projects/<slug>/research/topic.json` | `topic` |
| Backlog entries for every candidate | `research/topic-backlog/backlog.json` | `topic_backlog` |
| Gate message to the user | chat, from `templates/topic-shortlist.md` | — |

## Workflow

1. **Start the stage.** `uv run scripts/pipeline/studio.py stage <slug> topic start` (scaffolds `research/topic.json` from the skeleton).
2. **Read the brief and the backlog.** `uv run scripts/research/backlog.py list`. Note what is `published`, `in_production`, `rejected` (and why) and `parked`. Parked ideas are legitimate candidates.
3. **Generate 8–12 raw ideas** across at least three categories from `references/topic-categories.md`, using its angle generators (flip the scale, flip the clock, follow one object, remove one thing, everyday-object-inside). If the user gave a seed, at least half the ideas start from it.
4. **De-duplicate early.** For each raw idea: `uv run scripts/research/backlog.py check-duplicate --text "<working title + premise>"`. Exit code 1 means similar ideas exist. Drop or re-angle anything that repeats a `published`, `in_production` or `rejected` idea, unless the new angle is clearly different. Note that difference in `originality_assessment`.
5. **Quick feasibility and fact sniff.** Kill ideas whose payoff depends on a myth, a single unsourced number or a claim no authoritative source covers (`references/scoring-model.md` → kill rules). Kill ideas that need more than one new hero asset in a 30–45 s Short.
6. **Shortlist 3–5 candidates** and fill every required field of the `topic` schema's `idea`:
   - `premise` (one sentence), `hook` (a first spoken line, ≤ 12 words), `hook_category` (research taxonomy), `curiosity_question`, `central_explanation` (exactly one mechanism), `payoff`.
   - `visual_concept`: one coherent 3D world and one camera journey, not a slideshow of unrelated images.
   - `why_interesting`, `fact_check_needs` (the atomic claims research must verify), `difficulty`, `category`.
   - `similar_videos`: titles you actually found or know, with `public_views` and `views_captured_at` only if you read them on a real page that day. Never guess view counts. If you did not search, leave the list empty and say so in `notes`.
   - `originality_assessment`: what exists already, and what our angle adds.
7. **Number candidates studio-wide.** `uv run scripts/research/backlog.py next-id --count N`, and use those ids (`t0007`…).
8. **Score** each candidate 1–5 on all ten criteria with `references/scoring-model.md`. `similarity_to_existing` and `production_complexity` are inverted: 5 = most different / simplest. Set `total` to the plain sum (max 50); the cross-check flags a wrong sum. Write one line per criterion below 3 into `notes`.
9. **Select one** (`selected_id`) and write `selection_rationale`: why it beats the others on the criteria that matter for this brief. Add a sentence saying the scores rank options and do not predict views.
10. **Write** `research/topic.json`, then `uv run scripts/pipeline/studio.py validate <slug> --stage topic`. Fix every error.
11. **Record in the backlog.** `uv run scripts/research/backlog.py add --topic projects/<slug>/research/topic.json --project <slug>`. The selected id becomes `selected` and the others `shortlisted`. If `add` reports a skipped duplicate, resolve it: re-angle, or `--force` with a reason in `notes`. Put the backlog ids in `backlog_ids`.
12. **Finish and stop at the gate.** `uv run scripts/pipeline/studio.py stage <slug> topic done --note "<selected title>, N candidates"`. Present `templates/topic-shortlist.md` to the user and stop. Record the approval only after the user explicitly approves: `uv run scripts/pipeline/studio.py approve <slug> topic`. On feedback: `studio.py request-changes <slug> topic --note "<their words>"`, revise, and bump `meta.revision`.
13. **After approval:** mark the idea `in_production` (`backlog.py set-status <id> in_production --project <slug>`). Rejected alternatives can be `parked` for later.

## Quality bar

- [ ] At least 3 candidates, from at least 2 categories; every required field filled with specific content.
- [ ] Each candidate has exactly one curiosity question and one central explanation.
- [ ] `visual_concept` describes one world and one camera journey that Blender can build procedurally or from the library.
- [ ] No candidate repeats a published, in-production or rejected backlog idea without a stated new angle.
- [ ] `fact_check_needs` lists atomic, checkable claims; no idea relies on an unsourced statistic.
- [ ] Scores follow the anchors; totals are sums; no wording that promises virality or views.
- [ ] Any `public_views` number has a `views_captured_at` date and came from a page you actually opened.
- [ ] No other channel's titles, characters, catchphrases or formats used as the idea; no channel named as a style target.
- [ ] `studio.py validate <slug> --stage topic` passes; backlog updated; user approval requested, not assumed.

## Failure modes and recovery

| Symptom | Fix |
|---|---|
| Every idea is the famous version of a topic | Run the angle generators in `references/topic-categories.md`; the famous fact can be the setup, not the payoff |
| `check-duplicate` flags a near-miss | Read the matched entry. Same question → drop or re-angle. Same words, different question → keep and explain in `originality_assessment` |
| The payoff needs a number you cannot source | Hand the claim to fact-checking first, or drop the idea; never estimate it yourself |
| The user rejects all candidates | Ask which axis was wrong (category, tone, scale), record their note with `request-changes`, regenerate along that axis |
| The cross-check flags `topic_total` | Recompute `total` as the sum of the ten scores |
| The backlog file is missing | `uv run scripts/research/backlog.py init` |

## Standalone use

Without a project: brainstorm in chat with the same fields and rubric, show a scored table, and run `backlog.py check-duplicate` for each idea. Offer `studio.py new <slug> …` if the user wants to produce one. Write to the backlog only if the user agrees that the ideas should be recorded.

## Tooling status

| Tool | Status | Notes |
|---|---|---|
| `studio.py stage/validate/approve` for `topic` | available, tested | v2 gate logic covered by `tests/test_project.py` |
| `schemas/topic.schema.json` + skeleton + example | available | `templates/examples/demo-hammer-feather/research/topic.json` |
| `scripts/research/backlog.py` (init, next-id, check-duplicate, add, list, set-status) | available, unit-tested | Duplicate detection is keyword overlap, not meaning: judge its matches |
| Similar-video search | manual | Web search or `scripts/research/fetch_reference.py` for a specific URL; nothing automatic ranks trends |
| Trend or demand data (keyword tools, paid MCP services) | not used | Paid services need the user's approval first; never present a third-party "score" as a prediction |

## References

- `references/scoring-model.md`: the 10 criteria with 1–5 anchors, kill rules, tie-breaks.
- `references/topic-categories.md`: categories, angle generators, examples of strong and weak questions.
- `templates/topic-shortlist.md`: the message presented at the topic gate.
