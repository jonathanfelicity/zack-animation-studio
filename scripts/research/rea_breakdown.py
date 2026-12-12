#!/usr/bin/env python3
"""Shot-by-shot breakdown of a reference video with rea-video, offline by default.

    uv run scripts/research/rea_breakdown.py --ref ref0007 --video research/references/ref0007/video.mp4
    uv run scripts/research/rea_breakdown.py --video <file> --out <dir>          # any other video (tests, our own renders)

Runs `rea-video decompose` with vision model, audio stems, speech recognition and speaker separation off.
That mode needs no API key, costs nothing and downloads nothing. On macOS the run is sandboxed with network
access denied, so a first-use model download cannot happen silently: rea-video falls back (its face model) or
skips the step, and the run record says so. Then it prepares `rea-video review`, the visual review an agent
that can see images fills in before `rea-video apply-review`.

Writes research/references/<id>/rea/ (git-ignored): report.md + report.html, VIDEO.md, breakdown.json,
storyboard.jpg, shots/, review_tasks.json, review_answers.json and studio_run.json (flags, exit code, timing).

Opt-ins (each needs the user's yes first): --stems (downloads ~67 MB + ~149 MB models on first use and needs
--allow-network), --vlm (a paid or quota vision model configured in rea-video's own env file, never in this repo).
The remake part of rea-video's report (AI generation units, Capsule Cinema) is never run from here.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

from studio_core.jsonio import now_iso, write_json_atomic  # noqa: E402
from studio_core.paths import ROOT, StudioError, rel_to_root  # noqa: E402

REFERENCES_DIR = ROOT / "research" / "references"
SANDBOX = "/usr/bin/sandbox-exec"
NO_NETWORK = "(version 1)(allow default)(deny network*)"
TIMEOUT_S = 1800


def find_rea(explicit: str | None = None) -> str:
    for candidate in (explicit, shutil.which("rea-video"), str(Path.home() / ".local/bin/rea-video")):
        if candidate and Path(candidate).is_file():
            return candidate
    raise StudioError("rea-video not found on PATH. It is not installed automatically: ask the user first (docs/decisions/0010-rea-video.md).")


def rea_version(rea: str) -> str | None:
    """Package version, read with the tool's own interpreter (rea-video has no --version)."""
    try:
        shebang = Path(rea).resolve().read_text(encoding="utf-8", errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return None
    if not shebang.startswith("#!"):
        return None
    try:
        out = subprocess.run([shebang[2:].strip(), "-c", "import importlib.metadata as m; print(m.version('rea-video'))"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def build_command(rea: str, video: Path, out: Path, *, vlm: bool = False, stems: bool = False,
                  allow_network: bool = False, sandbox: str | None = SANDBOX) -> list[str]:
    cmd = [rea, "--lang", "en", "decompose", str(video), "-o", str(out), "--no-asr", "--no-speakers"]
    cmd += ["--vlm"] if vlm else ["--no-vlm"]
    if not stems:
        cmd.append("--no-stems")
    if not allow_network and sandbox and Path(sandbox).is_file():
        cmd = [sandbox, "-p", NO_NETWORK] + cmd
    return cmd


def last_json(text: str) -> dict[str, Any] | None:
    """rea-video prints its summary as the last JSON object on stdout."""
    start = text.rfind("\n{")
    start = 0 if start < 0 and text.lstrip().startswith("{") else start
    if start < 0:
        return None
    try:
        return json.loads(text[start:].strip())
    except json.JSONDecodeError:
        return None


def run(video: Path, out: Path, *, vlm: bool = False, stems: bool = False, allow_network: bool = False,
        rea: str | None = None, review: bool = True) -> dict[str, Any]:
    if not video.is_file():
        raise StudioError(f"video not found: {video}")
    if stems and not allow_network:
        models = Path.home() / ".cache/rea-video/models"
        if not any(models.glob("*.onnx")):
            raise StudioError("--stems needs its models (~67 MB + ~149 MB) downloaded once: ask the user, then add --allow-network")
    rea = find_rea(rea)
    out.mkdir(parents=True, exist_ok=True)
    cmd = build_command(rea, video, out, vlm=vlm, stems=stems, allow_network=allow_network)
    t0 = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S)
    wall = round(time.monotonic() - t0, 2)
    (out / "studio_rea.log").write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf-8")
    summary = last_json(proc.stdout)
    record: dict[str, Any] = {
        "tool": "rea-video", "version": rea_version(rea), "video": str(video), "out": str(out), "at": now_iso(),
        "command": cmd[3:] if cmd[0] == SANDBOX else cmd, "network": "allowed" if allow_network else "blocked (sandbox-exec)" if cmd[0] == SANDBOX else "not blocked (no sandbox-exec)",
        "exit_code": proc.returncode, "wall_s": wall, "summary": summary,
        "download_attempts_blocked": [ln.strip() for ln in (proc.stdout + proc.stderr).splitlines() if "download failed" in ln],
    }
    if proc.returncode == 0 and review:
        rv = subprocess.run([rea, "review", str(out)], capture_output=True, text=True, timeout=120)
        record["review"] = {"exit_code": rv.returncode, "tasks": "review_tasks.json", "answers": "review_answers.json",
                            "message": rv.stdout.strip().splitlines()[0] if rv.stdout.strip() else rv.stderr.strip()[:300]}
    write_json_atomic(out / "studio_run.json", record)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-5:]
        raise StudioError(f"rea-video exited {proc.returncode}: " + " | ".join(tail))
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rea_breakdown.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--video", required=True, help="video file to break down")
    parser.add_argument("--ref", help="reference id (refNNNN): output goes to research/references/<id>/rea/")
    parser.add_argument("--out", help="output folder (instead of --ref)")
    parser.add_argument("--vlm", action="store_true", help="use the vision model configured in rea-video (billed: ask first)")
    parser.add_argument("--stems", action="store_true", help="separate voice / music / effects (model download on first use: ask first)")
    parser.add_argument("--allow-network", action="store_true", help="do not block network access (needed for --vlm and first --stems)")
    parser.add_argument("--no-review", action="store_true", help="skip preparing the agent review")
    parser.add_argument("--rea", help="path to the rea-video executable")
    args = parser.parse_args(argv)
    if bool(args.ref) == bool(args.out):
        print("error: give exactly one of --ref or --out", file=sys.stderr)
        return 2
    if args.vlm and not args.allow_network:
        print("error: --vlm calls a remote model; add --allow-network (after the user approved the cost)", file=sys.stderr)
        return 2
    out = REFERENCES_DIR / args.ref / "rea" if args.ref else Path(args.out)
    try:
        rec = run(Path(args.video), out, vlm=args.vlm, stems=args.stems, allow_network=args.allow_network,
                  rea=args.rea, review=not args.no_review)
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    s = rec.get("summary") or {}
    where = rel_to_root(out) if out.resolve().is_relative_to(ROOT) else str(out)
    print(f"rea-video {rec['version'] or '?'}: {s.get('shots', '?')} shots in {rec['wall_s']} s, network {rec['network']}")
    print(f"verdict (unreviewed): {s.get('verdict', '?')}")
    for line in rec["download_attempts_blocked"]:
        print(f"blocked: {line}")
    if rec.get("review"):
        print(f"next: look at {where}/storyboard.jpg and shots/, fill {where}/review_answers.json, then "
              f"`rea-video apply-review {where} --by claude_code`")
    return 0


if __name__ == "__main__":
    sys.exit(main())
