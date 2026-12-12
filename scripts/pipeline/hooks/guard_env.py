#!/usr/bin/env python3
"""Claude Code PreToolUse hook: refuse tool calls that would read or change secret .env files,
or print credential variables from the shell.

Covers Read/Edit/Write (file_path), Grep (path, glob) and Bash (command text). In Bash it also
refuses expanding a credential-named variable ($ELEVENLABS_API_KEY, ${X_TOKEN}, ...) and dumping
the environment (bare `env`, `printenv`, `export -p`, `set`), because either would put a key in the transcript.
.env.example is allowed: it holds variable names only. The studio reads the key in-process
through scripts/pipeline/studio_core/secrets.py, which this hook does not affect.
Standard library only, so it runs under any python3.
"""
from __future__ import annotations

import fnmatch
import json
import re
import sys
from pathlib import PurePath

ALLOWED = {".env.example"}
ENV_SAMPLE_NAMES = tuple(prefix + name for prefix in ("", "sub/") for name in (".env", ".env.local", ".env.production"))
ENV_NAME = re.compile(r"^\.env(\.[A-Za-z0-9_-]+)?$")
# '.env' or '.env.<suffix>' as a standalone word in a shell command (not process.env, .venv, .envrc)
ENV_IN_COMMAND = re.compile(r"(?:^|[\s/'\"=<>|;&(`])(\.env(?:\.[A-Za-z0-9_-]+)?)(?=$|[\s'\";|&)<>`])")
SECRET_VAR = r"[A-Za-z_][A-Za-z0-9_]*(?:_API_KEY|_SECRET|_TOKEN|_PASSWORD)|API_KEY"
SECRET_EXPANSION = re.compile(r"\$(?:\{\s*[#!]?(?:" + SECRET_VAR + r")\b|(?:" + SECRET_VAR + r")\b)")
SECRET_PRINTENV = re.compile(r"(?:^|[;&|(`]\s*)printenv(?:\s+(?:" + SECRET_VAR + r"))?\s*(?=$|[;&|)`])")
ENV_DUMP = re.compile(r"(?:^|[;&|(`]\s*)(?:env|export\s+-p|set)\s*(?=$|[;&|)`])")
REASON = ("Blocked by the studio secrets rule: API keys (.env files and credential variables) must never be read, "
          "printed or edited by Claude. Check presence with `studio.py doctor` (studio_core.secrets) or ask the user "
          "to edit .env themselves.")


def is_secret_name(name: str) -> bool:
    return bool(ENV_NAME.match(name)) and name not in ALLOWED


def offending(tool: str, tool_input: dict) -> str | None:
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        return path if is_secret_name(PurePath(path).name) else None
    if tool == "Grep":
        path = tool_input.get("path") or ""
        if path and is_secret_name(PurePath(path).name):
            return path
        glob = tool_input.get("glob") or ""
        # a glob that names env files (".env*", "*.env", "{.env,x}") would search them
        if "env" in glob and any(fnmatch.fnmatch(name, part) for part in re.split(r"[{},]", glob) if part
                                 for name in ENV_SAMPLE_NAMES):
            return glob
        return None
    if tool == "Bash":
        command = tool_input.get("command") or ""
        for match in ENV_IN_COMMAND.finditer(command):
            if match.group(1) not in ALLOWED:
                return match.group(1)
        for pattern in (SECRET_EXPANSION, SECRET_PRINTENV, ENV_DUMP):
            match = pattern.search(command)
            if match:
                return match.group(0).strip(" ;&|(`")
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    hit = offending(payload.get("tool_name", ""), payload.get("tool_input") or {})
    if hit:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": f"{REASON} (matched: {hit})",
            }
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
