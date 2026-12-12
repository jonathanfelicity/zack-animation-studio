# Secrets, costs and installs

## Secrets
- API keys (`ELEVENLABS_API_KEY`, any future ones) come from the environment or the git-ignored `.env`, read through `scripts/pipeline/studio_core/secrets.py`.
- Never read, print, `cat`, grep, edit or echo `.env`. Never write a key into JSON, logs, docs, commit messages or command lines. A PreToolUse hook blocks `.env` access. Do not try to work around it.
- Check for a key's presence only (`studio.py doctor`). If a key is missing, ask the user to add it to `.env` themselves.
- Logs go through the redacting logger (`studio_core.log`). Don't add a logging path that bypasses it.

## Costs
- Identify an unavoidable API cost before incurring it: what service, how many units, the estimated cost or quota use. Get an explicit yes for anything billed.
- Never purchase or upgrade subscriptions. Never use paid AI video generation, including credit-metered MCP video, image, music or voice generators (for example vidIQ generation tools), unless the user explicitly asks for that specific use.
- ElevenLabs credits are spent only after the storyboard gate, and only for segments whose text changed. Check `narration.json → script_hash` before regenerating.
- Log every billed call to `projects/<slug>/logs/costs.jsonl` for the production report.

## Installs
- Inspect what is installed before proposing software (`studio.py doctor`). Prefer what is already on the machine.
- Ask before installing any system-level software, Blender add-on, model or Python package outside the project venv. Never install unreviewed GitHub repositories: read what they do first and report it.
- Document every proposed dependency (purpose, licence, size, alternatives) in `docs/decisions/`.

## Publishing
- Never upload, schedule or publish a video, post or comment anywhere. Delivery ends at `output/final/<slug>/`.
