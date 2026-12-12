"""Which assets a production uses, and the licence that covers each one.

Shared by video QC (licensing checks) and delivery (CREDITS.md). Sources of truth: assets/registry.json for
third-party and registered files, the library spec (assets/characters|environments/<id>/*.json → source.license)
for library characters and environments, and the media contract for studio-generated media
(docs/architecture/media-contracts.md: procedural SFX and music under sound/generated/ need no third-party licence).
"""
from __future__ import annotations

from typing import Any

from .jsonio import load_json
from .paths import ASSETS_DIR, REGISTRY_PATH, StudioError

GENERATED_LICENCE = {"name": "studio-generated (procedural)", "commercial_use": "allowed", "attribution_required": False}


def registry() -> dict[str, dict[str, Any]]:
    if not REGISTRY_PATH.is_file():
        return {}
    try:
        return {a["id"]: a for a in load_json(REGISTRY_PATH).get("assets", [])}
    except (StudioError, KeyError, TypeError):
        return {}


def studio_generated(asset_id: str, file_rel: str | None) -> bool:
    f = (file_rel or "").replace("\\", "/")
    return f.startswith("sound/generated/") or "/sound/generated/" in f or asset_id.startswith(("gen-", "gen_"))


def used_assets(docs: dict[str, Any]) -> list[dict[str, Any]]:
    """Every asset id the production references: [{id, kind, where[], file}]. `docs` = schema-valid docs by key."""
    used: dict[str, dict[str, Any]] = {}

    def add(aid: str | None, where: str, kind: str, file_rel: str | None = None) -> None:
        if aid:
            used.setdefault(aid, {"id": aid, "kind": kind, "where": [], "file": file_rel})["where"].append(where)

    for cue in (docs.get("sound") or {}).get("cues", []):
        add(cue.get("asset_id"), f"sound cue {cue['id']}", "sfx", cue.get("file"))
    for tr in (docs.get("music") or {}).get("tracks", []):
        add(tr.get("asset_id"), f"music track {tr['id']}", "music", tr.get("file"))
    caps, style, edit = docs.get("captions") or {}, docs.get("style") or {}, docs.get("edit") or {}
    font = (caps.get("style") or {}).get("font_asset_id") or (style.get("captions") or {}).get("font_asset_id")
    if (edit.get("captions") or {}).get("enabled", True) or caps:
        add(font, "caption font", "font")
    for sc in (docs.get("animation") or {}).get("scenes", []):
        for track in sc.get("tracks", []):
            add(track.get("clip"), f"animation clip in {sc.get('scene_id')}", "animation")
    for ch in (docs.get("cast") or {}).get("characters", []):
        add(ch.get("library_id"), f"cast {ch.get('ref')}", "character")
    for env in (docs.get("environments") or {}).get("environments", []):
        add(env.get("library_id"), f"environment {env.get('ref')}", "environment")
    return list(used.values())


def asset_licence(asset: dict[str, Any], reg: dict[str, dict[str, Any]]) -> tuple[str, dict[str, Any] | None, dict[str, Any] | None]:
    """(origin, licence, registry entry): origin is registry | generated | library | unregistered."""
    if asset["id"] in reg:
        return "registry", reg[asset["id"]]["license"], reg[asset["id"]]
    if asset["kind"] in ("sfx", "music") and studio_generated(asset["id"], asset.get("file")):
        return "generated", dict(GENERATED_LICENCE), None
    if asset["kind"] in ("character", "environment"):
        lib = ASSETS_DIR / ("characters" if asset["kind"] == "character" else "environments") / asset["id"] / f"{asset['kind']}.json"
        if lib.is_file():
            try:
                spec = load_json(lib)
            except StudioError:
                spec = {}
            lic = (spec.get("source") or {}).get("license")
            if lic:
                return "library", lic, {"id": asset["id"], "source": {"name": (spec.get("source") or {}).get("tool", "studio library")}, "license": lic}
    return "unregistered", None, None
