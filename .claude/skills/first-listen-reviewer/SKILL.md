---
name: first-listen-reviewer
description: Runs the mandatory First-Listen Test on a narration script before any storyboard or 3D work. It extracts only the narration sentences, gives them to an independent listener (the first-listen-listener subagent, which never sees the story, research, storyboard or claims), and records, sentence by sentence, whether a first-time viewer understands it, can picture it, knows the subject, follows the link from the previous sentence, and avoids needless complexity, plus the listener's one-sentence summary. Any misunderstood sentence means a rewrite. Writes script/first_listen.json, one of the two preconditions of the script gate.
when_to_use: Trigger on "first listen", "would a viewer get this on one hearing", "test the script on a fresh listener", "is this narration confusing", or when the production-manager runs the first_listen stage after the script stage. Also usable standalone on pasted narration (chat answer only).
---

# First-Listen Reviewer

## Purpose

Viewers hear each sentence once, at speed, while watching something else. Writers know too much to judge that. This test borrows a listener who knows nothing: if they stumble, a viewer will too. The brief is explicit. The test is mandatory, it runs before 3D assets are created, and a confusing script is rewritten before anything proceeds. Do not spend hours animating a weak script.

You are the test administrator, not the listener. You prepare the packet, run the listener, check its answers, decide whether the listener's summary matches the intended concept, and record the result. You never fix the script yourself; the script-writer does.

## Inputs

| Input | Path | Schema | Who sees it |
|---|---|---|---|
| Narration sentences | `projects/<slug>/script/script.json` | `script` | listener (packet only) + you |
| Intended concept | `projects/<slug>/story/story.json → central_concept` | `story` | **you only** |
| Protocol | `references/listening-protocol.md` | — | you |

The listener never receives `story.json`, `research/`, `storyboard/`, `claims`, `visual_hint`, `delivery`, `emphasis`, `pronunciations`, the title, or any of your notes. Leaking context makes the test worthless.

## Outputs

| Output | Path | Schema |
|---|---|---|
| Review | `projects/<slug>/script/first_listen.json` | `first_listen` |
| Report for the writer / user | chat, from `templates/first-listen-report.md` | — |

## Workflow

1. **Start.** `uv run scripts/pipeline/studio.py stage <slug> first_listen start`. This scaffolds a placeholder review if none exists.
2. **Make the packet.** Write it to its own file so the listener has exactly one thing to read:
   `uv run scripts/qc/first_listen_packet.py <slug> --out projects/<slug>/script/first_listen_packet.txt`
   Look at it: one `id<TAB>sentence` line per sentence, nothing else.
3. **Run the listener.** Spawn the `first-listen-listener` subagent (Agent tool, `subagent_type: first-listen-listener`). The prompt contains only:
   - one line saying it is a first-time listener for a short video, and
   - either the packet text pasted verbatim or the packet file path.
   Do not describe the topic, the intended meaning, the target audience's knowledge, or what you hope to hear. The listener returns JSON (format in `.claude/agents/first-listen-listener.md`).
4. **Check the answers.** Save the listener's JSON to `projects/<slug>/script/first_listen_listener.json`. Then check it: every sentence id once, in order; booleans present; `pictured` non-empty. If the listener skipped or reordered sentences, run it again; do not fill in answers yourself.
5. **Judge the summary.** Compare `understood_summary` with `story.central_concept`. They match when the listener would describe the same question and answer, even in plain words. They do not match if the listener got a different idea, only the premise, or a wrong cause.
6. **Record.**
   `uv run scripts/qc/first_listen_packet.py <slug> --record projects/<slug>/script/first_listen_listener.json --summary-matches yes|no`
   This writes `script/first_listen.json` with the current `script_hash` and applies the verdict rules (`references/listening-protocol.md` §3):
   - any sentence not understood → `rewrite_required: true`, verdict `fail`;
   - summary does not match the concept → `fail`;
   - pictures, subjects, links or complexity problems, or open questions → `pass_with_warnings`;
   - otherwise → `pass`.
   With a human listener instead, add `--listener human` (they read the packet once) or `--listener audio_playback_human` (they heard a TTS take).
7. **Validate:** `uv run scripts/pipeline/studio.py validate <slug> --stage first_listen`. `first_listen_coverage` or `first_listen_stale` errors mean the review doesn't match the current script: go back to step 2.
8. **Finish:** `uv run scripts/pipeline/studio.py stage <slug> first_listen done --note "verdict X, N/M understood"`.
9. **On fail or warnings:** send `templates/first-listen-report.md` to the script-writer, listing each problem sentence with the listener's confusion and suggested rewrite. After the script changes, script_qc and first_listen both run again (the hash changes, so both stages go stale automatically). **Use a fresh listener every time**: never reuse a listener that has heard an earlier version.

The script gate needs this stage and `script_qc` cleanly done with passing verdicts. `pass_with_warnings` passes the gate, but the warnings are shown to the user.

## Quality bar

- [ ] The listener got the packet and nothing else (check your spawn prompt before sending).
- [ ] Every sentence answered once, in order; the review `script_hash` equals the current script.
- [ ] No sentence with `understood: false` in a passing review (the schema enforces this).
- [ ] The summary-match decision is recorded honestly. When unsure, answer `no` and let the writer clarify.
- [ ] Problem sentences reach the script-writer with the listener's own words.
- [ ] Each rewrite is tested on a fresh listener.

## Failure modes and recovery

| Problem | Fix |
|---|---|
| Listener output is not valid JSON | Ask it once more for JSON only; if it fails again, start a fresh listener |
| `--record` refuses: ids out of order or missing | Run a fresh listener; never patch answers |
| Listener says everything is perfect on a dense script | Suspect leaked context or a lenient run: check the prompt and repeat with a fresh listener; a human listen is the tiebreaker |
| Listener misreads one word (a homograph, a name) | That is a real finding: the voice may misread it too. Rewrite, or add a pronunciation |
| `first_listen_stale` after the script changed | Re-run the whole test; a review of an old script does not count |
| User wants to skip the test | Explain that it is a mandatory gate in the studio brief. A quick human listen (`--listener human`) is allowed instead of the subagent; skipping is not |

## Standalone use

For pasted narration in chat: number the sentences, then answer the five questions per sentence as a fresh listener would. Say plainly that you, the same model that may have helped write it, are a weaker test than an independent listener. Offer to run the full protocol inside a project.

## Tooling status

| Tool | Status | Path |
|---|---|---|
| Packet extraction (narration only) | available, tested | `scripts/qc/first_listen_packet.py` |
| Template writer (`--write-template`) and answer recorder with verdict rules (`--record`) | available, tested | same script |
| Listener subagent | defined; a model reading text, not a human hearing audio | `.claude/agents/first-listen-listener.md` |
| `first_listen` schema + cross-checks (`first_listen_coverage`, `first_listen_stale`) | available, tested | `schemas/first_listen.schema.json` |
| Audio playback test with a real voice | not automated. Possible once narration exists (Phase 6); record it with `--listener audio_playback_human` | — |

## References

- `references/listening-protocol.md`: the questions, how they map to schema fields, the verdict rules, and how to brief a human listener.
- `templates/first-listen-report.md`: the report for the script-writer and the user.
