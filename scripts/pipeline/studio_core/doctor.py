"""Read-only environment inspection. Never installs anything and never prints secret values."""
from __future__ import annotations

import importlib.util
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from .project import studio_config
from .secrets import secret_source

OK, WARN, FAIL = "ok", "warn", "fail"


@dataclass
class Check:
    name: str
    status: str
    detail: str
    required_for: str


def _run(cmd: list[str], timeout: int = 60) -> tuple[int, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except FileNotFoundError:
        return 127, "not found"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


def _sysctl(key: str) -> str:
    code, out = _run(["sysctl", "-n", key], timeout=5)
    return out.strip() if code == 0 else "?"


def check_machine() -> list[Check]:
    checks = [Check("macOS", OK if platform.system() == "Darwin" else WARN, f"{platform.system()} {platform.mac_ver()[0]} {platform.machine()}", "all")]
    try:
        mem_gb = int(_sysctl("hw.memsize")) / 1024**3
        checks.append(Check("memory", OK if mem_gb >= 16 else WARN, f"{mem_gb:.0f} GB unified memory ({_sysctl('machdep.cpu.brand_string')})", "rendering"))
    except ValueError:
        checks.append(Check("memory", WARN, "could not read hw.memsize", "rendering"))
    usage = shutil.disk_usage(Path.home())
    free_gb = usage.free / 1024**3
    checks.append(Check("disk", OK if free_gb >= 50 else WARN, f"{free_gb:.0f} GB free (renders need ~1–5 GB per minute of PNG frames at 1080p)", "rendering"))
    return checks


def check_python() -> list[Check]:
    ver = sys.version_info
    checks = [Check("python", OK if ver >= (3, 13) else WARN, f"{sys.version.split()[0]} at {sys.executable}", "pipeline")]
    for mod in ("jsonschema", "referencing"):
        present = importlib.util.find_spec(mod) is not None
        checks.append(Check(f"python:{mod}", OK if present else FAIL, "installed" if present else "missing: run `uv sync`", "validation"))
    return checks


def check_blender(blender: str) -> list[Check]:
    if not Path(blender).exists():
        return [Check("blender", FAIL, f"not found at {blender}", "scene build, render")]
    code, out = _run([blender, "--version"], timeout=60)
    first = out.strip().splitlines()[0] if out.strip() else "unknown"
    checks = [Check("blender", OK if code == 0 else FAIL, first, "scene build, render")]
    ext_root = Path.home() / "Library/Application Support/Blender"
    found = sorted(ext_root.glob("*/extensions/*/mcp/blender_manifest.toml"))
    if found:
        manifest = found[-1].read_text(encoding="utf-8")
        version = re.search(r'^version\s*=\s*"([^"]+)"', manifest, re.M)
        checks.append(Check("blender:mcp-extension", OK, f"Blender Lab MCP {version.group(1) if version else '?'} ({found[-1].parent.parent.parent.parent.name}); Blender must be running for MCP tools", "interactive inspection"))
    else:
        checks.append(Check("blender:mcp-extension", WARN, "Blender MCP extension not found", "interactive inspection"))
    mpfb = sorted(ext_root.glob("*/extensions/*/mpfb*")) + sorted(ext_root.glob("*/scripts/addons/mpfb*"))
    checks.append(Check("blender:mpfb", OK if mpfb else WARN, "MPFB (MakeHuman for Blender) installed" if mpfb else "MPFB not installed (optional: MakeHuman characters; the house character Theo is procedural)", "characters"))
    return checks


def check_ffmpeg(ffmpeg: str, ffprobe: str) -> list[Check]:
    checks = []
    for name, path in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)):
        code, out = _run([path, "-hide_banner", "-version"], timeout=20)
        checks.append(Check(name, OK if code == 0 else FAIL, out.splitlines()[0] if code == 0 else f"not working: {path}", "assembly, QC"))
    code, conf = _run([ffmpeg, "-hide_banner", "-buildconf"], timeout=20)
    if code == 0:
        for lib, purpose in (("libx264", "H.264 export"), ("videotoolbox", "hardware encode"), ("libass", "burned-in captions via subtitles filter"), ("libfreetype", "drawtext titles")):
            present = f"--enable-{lib}" in conf
            status = OK if present else (WARN if lib in ("libass", "libfreetype") else FAIL)
            detail = "enabled" if present else "missing" + (": captions must be rendered in Blender or shipped as a soft track" if lib == "libass" else "")
            checks.append(Check(f"ffmpeg:{lib}", status, detail, purpose))
    code, filters = _run([ffmpeg, "-hide_banner", "-filters"], timeout=20)
    if code == 0:
        wanted = ["xfade", "acrossfade", "amix", "loudnorm", "sidechaincompress", "blackdetect", "freezedetect", "silencedetect", "ebur128", "overlay"]
        names = {line.split()[1] for line in filters.splitlines() if len(line.split()) > 2}
        missing = [w for w in wanted if w not in names]
        checks.append(Check("ffmpeg:filters", OK if not missing else FAIL, "all required filters present" if not missing else f"missing {missing}", "assembly, QC"))
    return checks


def check_optional_apps() -> list[Check]:
    checks = []
    apps = {"Kdenlive": "optional final editing", "Audacity": "optional audio cleanup", "DaVinci Resolve": "optional finishing (not required)"}
    for app, purpose in apps.items():
        found = any(Path(base, f"{app}.app").exists() or Path(base, app).exists() for base in ("/Applications", str(Path.home() / "Applications")))
        checks.append(Check(f"app:{app}", OK if found else WARN, "installed" if found else "not installed", purpose))
    ollama = shutil.which("ollama")
    checks.append(Check("ollama", OK if ollama else WARN, ollama or "not installed", "optional local LLM assistance"))
    return checks


def check_secrets() -> list[Check]:
    source = secret_source("ELEVENLABS_API_KEY")
    return [Check("ELEVENLABS_API_KEY", OK if source != "not set" else WARN, f"{source} (value not shown)", "narration (Phase 6)")]


def run_doctor() -> list[Check]:
    tools = studio_config()["tools"]
    checks: list[Check] = []
    checks += check_machine()
    checks += check_python()
    checks += check_blender(tools["blender"])
    checks += check_ffmpeg(tools["ffmpeg"], tools["ffprobe"])
    checks += check_secrets()
    checks += check_optional_apps()
    return checks


def as_dicts(checks: list[Check]) -> list[dict[str, str]]:
    return [asdict(c) for c in checks]
