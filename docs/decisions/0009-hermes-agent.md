# 0009: Hermes Agent as the studio's learning and research agent

**Status:** declined (2026-12-12). The user decided to leave Hermes Agent out ("let's leave it out please"). Nothing was installed, and no account, bot or VPS was created. The research below is kept for reference. The studio-side pieces it would have used stay, because they work without it: the experiment registry (`studio.py experiment`) and the studio review (`studio.py review`).

## Context

The user asked for a self-improving production system with two agents:
- **Claude Code** as the production engineer: it builds and runs the studio.
- **Nous Research's Hermes Agent** as the studio's intelligence. It researches, runs experiments, learns across projects, keeps skills current, runs scheduled reviews and reports over Telegram.

The request also sets boundaries:
- least privilege;
- isolated workspaces;
- human approval for installs, toolchain changes, spending, deletions, publishing and credentials;
- Claude Code reviews every proposed code or skill change;
- backups and rollback.

## What Hermes Agent is (verified 2026-12-12)

The pages listed under Sources were read on 2026-12-12 by fetch agents. Only about 40,000 of the install script's 71,544 characters were read verbatim. The rest of the script is unverified.

| Question | Finding |
|---|---|
| Who and what | "The self-improving AI agent built by Nous Research". MIT licence, © 2025 Nous Research. Latest release v1.0.2 (release notes dated 10 Dec 2026). About 271k GitHub stars. |
| Official site | `hermesagent.com` is Nous Research's own site. The GitHub repo lists it as its website, and the README's docs host `hermes-agent.nousresearch.com/docs` redirects (301) there. The site also sells Nous Portal plans ($20, $100 or $200 a month); none is required. |
| Install | `curl -fsSL …/install.sh \| bash`. The script clones `github.com/NousResearch/hermes-agent` into `~/.hermes/hermes-agent`, puts its launcher in `~/.local/bin/hermes`, and keeps a pinned uv in `~/.hermes/tools`. By default it **also installs a Chromium browser and a computer-use driver** (`--skip-browser`, `--skip-computer-use` turn them off). It edits shell startup files to add PATH. An optional launchd service starts the gateway at login (`--install-gateway-service`; the unread tail may behave differently). A Docker setup is in the repo (`docker-compose.yml`). |
| Models | It needs an LLM. Options: Nous Portal (subscription, OAuth), OpenRouter, Anthropic or OpenAI API keys, about 30 other hosted providers, or a local OpenAI-compatible server (LM Studio, Ollama; neither is installed here). Background work such as skill reviews and context compression goes to the main model by default, so it costs tokens too. |
| Skills | `SKILL.md` folders compatible with the agentskills.io standard (the same shape as this studio's skills), stored in `~/.hermes/skills/`. The agent creates and patches skills itself. Writes are applied without asking unless `skills.write_approval: true`. **No version history or rollback of skill edits is documented.** |
| Memory | `~/.hermes/memories/MEMORY.md` (2,200 characters) and `USER.md` (1,375), plus full-text session search in `~/.hermes/state.db`. Writes are applied without asking unless `memory.write_approval: true`. |
| Scheduling | Built-in cron, run by the gateway process (60 s tick). Jobs are created with `hermes cron create …` and can deliver to Telegram. Dangerous commands are denied in cron by default, and scheduled runs cannot create new jobs by default. |
| Telegram | A BotFather bot token plus `TELEGRAM_ALLOWED_USERS` (numeric ids) in `~/.hermes/.env`. By default the gateway refuses anyone not on the allow-list or paired. Polling is the default, so no open port is needed. |
| MCP | MCP client (stdio and HTTP, per-server tool allow/deny lists). An MCP server mode exists as a plugin (summary only, not verified). |
| Execution and security | Terminal backends: local (the default, **"same filesystem access as your user account"**), docker, ssh, modal, daytona, vercel_sandbox. Command approval is `smart` by default; `manual` and `off` (`--yolo`) are the alternatives. A hardline blocklist always applies. Container backends skip the dangerous-command checks because the container is the boundary. SECURITY.md: "The only security boundary against an adversarial LLM is the operating system." |
| VPS | README: "Run it on a $5 VPS". No minimum specs are documented. It reaches other machines through its SSH backend. SECURITY.md: never expose the gateway or API to the internet without a VPN, Tailscale or a firewall. |

## What the studio already has (no duplicate roles)

| Duty in the request | Already in the studio | Hermes adds |
|---|---|---|
| Studying Shorts, topics, hooks, scripts, storyboards, characters, Blender, animation, camera, lighting, VFX, narration, sound, editing, QC, analytics | 25 skills in `.claude/skills/`, each with role, inputs, outputs, workflow, quality checklist, failure modes, tested example and an honest "Tooling status" | Runs them on a schedule, and proposes improvements with evidence |
| Experiments with written records | **New:** `experiments/<EXP-NNNN>-<slug>/experiment.json` (schema `experiment`) and `studio.py experiment new / list / check / approve / reject`. One variable at a time, measured vs subjective marked on every entry, `runs` counted. `check` warns when something is recommended after a single run or is awaiting approval | Opens and fills experiment records |
| Reviewing production outcomes, bottlenecks, costs | `studio.py report <slug>` per project. **New:** `studio.py review --period day/week/month [--json] [--write]` across all projects: failures, retakes, slowest renders, billed credits, gates waiting on the user, QC verdicts, open experiments | Reads it, judges it, reports over Telegram |
| YouTube performance | `analytics-improvement-director`, real YouTube Studio exports only | Nothing new: no channel credentials are handed to Hermes |
| Skill version history and rollback | The studio is a git repository (`origin` on GitHub) | Proposes changes on its own branch, never on `main` |
| Persistent learning | Claude Code memory, decision records in `docs/decisions/`, the experiment registry | Its own memory and session search |

The learning loop and the scheduled reviews are written as procedure in `.claude/skills/analytics-improvement-director/references/improvement-loop.md`. Hermes and Claude Code follow the same text.

## Decision (proposed)

Use Hermes as a research and learning agent that **proposes** changes. It never has direct write access to the production folder.

### Phase A: local trial in Docker (no infrastructure cost)

Docker Desktop 29.8 is already running on this Mac.

1. Run Hermes in a container, not through `curl | bash` on the host. Then its "local" terminal is the container, and the Mac's home folder, `~/.ssh`, the studio's `.env` and other projects are out of reach. Before choosing an image or the compose file, read the repo's `docker-compose.yml` and Dockerfile and report what they do.
2. Give the container access to only these:
   - Its own `~/.hermes` volume.
   - A separate git clone of the studio (for example `~/hermes-workspace/studio`), read-write, where it works on `hermes/<topic>` branches.
   - The production `projects/` and `output/reports/` folders, **read-only**, so `studio.py review` and project files can be read but not changed.
3. Lock down the settings that are open by default:
   - `skills.write_approval: true`
   - `memory.write_approval: true` at first
   - `approvals.mode: manual`
   - leave `cron_mode` and `allow_agent_scheduling` at their safe defaults
   - no MCP servers at first
   - Telegram restricted to the user's own numeric id

   Check each key against the installed version's `hermes config` before relying on it.
4. A proposal reaches production only like this: Hermes pushes a branch in its clone. Claude Code fetches it, reviews the diff, and runs `studio.py experiment check`, `validate-file` and the test suite. It merges into `main` only after the user's yes for anything significant. Git keeps every earlier version for rollback.
5. Scheduled jobs (Hermes cron, delivered to Telegram):
   - **daily:** `studio.py review --period day`
   - **weekly:** review, tool research and three proposals
   - **monthly:** pipeline and toolchain review

   They run only while the Mac is awake. That is acceptable for a trial.
6. Record the trial in the experiment registry (`studio.py experiment new --by hermes`). Measure token cost per week, the container's memory use beside Blender renders, how useful the proposals were (the user's judgement), and false or unsupported claims. The trial runs about two weeks, then the user decides.

### Phase B: VPS (only if Phase A earns it)

The VPS cannot see the Mac. It would need one of these:
- **(a)** A private git remote as the only channel. The Mac publishes review snapshots, and Hermes publishes branches.
- **(b)** Tailscale plus SSH to the Mac with a forced command that allows only `studio.py review --json` and `experiment list --json`.

Both need approvals: (a) the repo made private; (b) installing Tailscale and turning on Remote Login. Heavy rendering stays on the Mac.

**The GitHub repository is currently public.** Anything pushed there, including experiment records, is visible to anyone. Make it private before using it as Hermes's channel. That is the user's change to make in GitHub.

## Security boundaries (request §7) and how they are enforced

| Boundary | Enforcement |
|---|---|
| No unrestricted access | Container with explicit mounts only; production folders read-only; no `.env`, `~/.ssh` or keychain inside |
| Installs and system dependencies | Inside the container only; anything on the host is asked first |
| Toolchain changes, replacing working skills | Branch + Claude Code review + user yes; `experiment check` flags single-run "adopt" recommendations |
| Spending and billing | Hermes gets one model key. The user sets the spending limit in the provider's dashboard. ElevenLabs keys are never given to it |
| Deleting assets | Read-only mounts; deletions in its clone stay on its branch |
| Publishing | Not possible: no YouTube credentials, and studio delivery ends at `output/final/<slug>/` |
| Credentials | The user types keys into the container's own `.env`; Claude Code never reads or echoes them |
| Rollback | git history on `main`; Hermes's branches are disposable; the container volume can be deleted |

## Costs (estimates; nothing is billed yet)

| Item | Cost | Basis |
|---|---|---|
| Hermes software | free (MIT) | licence |
| Model tokens | unknown until a provider and model are chosen; daily and weekly cron plus background skill reviews all use tokens | provider pages; measured in EXP-0003 |
| Nous Portal (optional) | $20, $100 or $200 a month | hermesagent.com home page |
| Telegram bot | free | Telegram |
| VPS (Phase B only) | about $5 a month per the README; real size to be measured in Phase A | README; assumed |

## Not verified yet

- The install script after its first ~40k characters.
- The Docker image name and contents.
- Whether this studio's `SKILL.md` files load unchanged in Hermes. They have extra frontmatter (`when_to_use`).
- The MCP server plugin.
- The minimum context size (a summary said 64k tokens).
- Real token use.

## Sources (read 2026-12-12)

- https://github.com/NousResearch/hermes-agent (README, LICENSE, SECURITY.md, releases/latest)
- https://hermes-agent.nousresearch.com/install.sh and https://hermesagent.com/install.sh (partly verbatim)
- https://hermesagent.com/ and /docs: getting-started/installation, user-guide/features/skills, features/memory, features/cron, features/mcp, user-guide/messaging, messaging/telegram, user-guide/security, user-guide/configuration (first part), integrations/providers
