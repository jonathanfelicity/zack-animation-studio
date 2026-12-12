from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = ROOT / "config"
SCHEMA_DIR = ROOT / "schemas"
PROJECTS_DIR = ROOT / "projects"
TEMPLATES_DIR = ROOT / "templates"
STAGE_TEMPLATES_DIR = TEMPLATES_DIR / "stages"
OUTPUT_DIR = ROOT / "output"
ASSETS_DIR = ROOT / "assets"
REGISTRY_PATH = ASSETS_DIR / "registry.json"

PROJECT_SUBDIRS = (
    "research/sources",
    "story",
    "script/variants",
    "storyboard/contact_sheets",
    "narration/audio",
    "narration/alignment",
    "design",
    "plans",
    "scenes/previews",
    "sound/stems",
    "render/frames",
    "render/clips",
    "edit/captions/overlay",
    "qc/evidence",
    "logs",
)


class StudioError(Exception):
    """A user-facing error: printed without a traceback, exit code 1."""


def resolve_project(arg: str) -> Path:
    """Accept a slug (projects/<slug>) or a path to a project-shaped folder."""
    candidate = Path(arg).expanduser()
    if candidate.is_dir() and (candidate / "project.json").exists():
        return candidate.resolve()
    by_slug = PROJECTS_DIR / arg
    if by_slug.is_dir():
        return by_slug
    if candidate.is_dir():
        return candidate.resolve()
    raise StudioError(f"No project '{arg}' (looked for {by_slug} and {candidate})")


def rel_to_root(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)
