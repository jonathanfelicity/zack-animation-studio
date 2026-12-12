#!/usr/bin/env python3
"""Render storyboard/storyboard.json as the approval board storyboard/storyboard.md (storyboard-director).

    uv run scripts/storyboard/render_md.py --project <slug|path> [--out PATH | --stdout]

Follows .claude/skills/storyboard-director/templates/storyboard.md: header, places, characters
(✱ = not in assets/characters/), signature devices, build risk, assets to make or source, one card
per scene, numbered beats, and the decision prompt. Deterministic: the same JSON gives the same
Markdown (no timestamps). A blocking contact sheet is linked only when the image exists
(scripts/blender/blocking.py), so the board never describes a picture that was not rendered.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))

from studio_core.jsonio import load_json  # noqa: E402
from studio_core.paths import ASSETS_DIR, CONFIG_DIR, StudioError, resolve_project  # noqa: E402

DEVICES = {"cutaway_plane": "Cutaway Plane", "scale_ladder": "Scale Ladder", "ghost_trail": "Ghost Trail",
           "time_ticker": "Time Ticker", "measure_line": "Measure Line"}
TIER_SHORT = {"A_procedural": "A", "B_library_asset": "B", "C_custom_build": "C"}


def words(value: str) -> str:
    return value.replace("_", " ")


def cell(text: str) -> str:
    """Make text safe inside a Markdown table cell."""
    return " ".join(str(text).split()).replace("|", "\\|")


def clause(text: str) -> str:
    """A sentence used inside a list: no trailing full stop."""
    return text.strip().rstrip(".")


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if len(text) > 1 and text[1:2].islower() else text


def seconds(value: float) -> str:
    return f"{value:.1f}"


def scene_ranges(ids: list[str]) -> str:
    """s01, s02, s04 → 's01–s02, s04' (consecutive scene numbers collapse)."""
    nums = sorted(int(i[1:]) for i in ids)
    parts, start, prev = [], nums[0], nums[0]
    for n in nums[1:] + [None]:  # type: ignore[list-item]
        if n is not None and n == prev + 1:
            prev = n
            continue
        parts.append(f"s{start:02d}" if start == prev else f"s{start:02d}–s{prev:02d}")
        if n is not None:
            start = prev = n
    return ", ".join(parts)


def effect_text(fx: dict) -> str:
    label = DEVICES.get(fx["type"], words(fx["type"]))
    desc = clause(fx["description"])
    if desc.lower().startswith(label.lower()):  # "Ghost Trail: three fading…" already names itself
        desc = desc[len(label):].lstrip(" :,-—")
    return f"{label}: {desc}" if desc else label


def ordered_unique(items):
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def library_characters() -> set[str]:
    root = ASSETS_DIR / "characters"
    return {p.parent.name for p in root.glob("*/character.json")} if root.is_dir() else set()


def palette_text(scene: dict) -> str:
    items = scene.get("palette") or []
    return ", ".join(f"{p.get('name') or p['hex']} ({p['role']})" for p in items)


def render(sb: dict, resolution: dict, contact_dir: Path | None, library: set[str]) -> str:
    scenes = sb["scenes"]
    rev = int(sb["meta"].get("revision", 1))
    out: list[str] = []
    w, h = resolution["width"], resolution["height"]
    out.append(f"# Storyboard: {sb['title']}")
    out.append("")
    out.append(f"**For approval** · {sb['aspect']} {w}×{h} · {sb['fps']} fps · {len(scenes)} scenes · "
               f"est. {seconds(sb['estimated_duration_s'])} s · revision {rev}")
    out.append("")
    if sb["meta"].get("notes"):
        out += [f"*{sb['meta']['notes']}*", ""]
    if sb.get("style_notes"):
        out += [sb["style_notes"], ""]

    by_env: dict[str, list[str]] = {}
    for s in scenes:
        by_env.setdefault(s["environment"]["ref"], []).append(s["id"])
    out.append("**Places:** " + ", ".join(f"{ref} ({scene_ranges(ids)})" for ref, ids in by_env.items()))
    refs = ordered_unique(c["ref"] for s in scenes for c in s["characters"])
    chars = [r if r in library else f"{r} ✱ (new)" for r in refs]
    out.append("**Characters:** " + ("; ".join(chars) if chars else "none"))
    device_scenes: dict[str, list[str]] = {}
    for s in scenes:
        for fx in s["vfx"]:
            if fx["type"] in DEVICES:
                device_scenes.setdefault(fx["type"], [])
                if s["id"] not in device_scenes[fx["type"]]:
                    device_scenes[fx["type"]].append(s["id"])
    out.append("**Signature visuals:** " + (", ".join(f"{DEVICES[d]} ({', '.join(ids)})" for d, ids in device_scenes.items()) or "none"))
    tiers = {"A": 0, "B": 0, "C": 0}
    for s in scenes:
        tiers[TIER_SHORT[s["feasibility"]["tier"]]] += 1
    risk = f"**Build risk:** A {tiers['A']} · B {tiers['B']} · C {tiers['C']}."
    tier_c = [s for s in scenes if s["feasibility"]["tier"] == "C_custom_build"]
    if tier_c:
        risk += " Tier C: " + "; ".join(f"{s['id']}: {', '.join(s['feasibility'].get('risks', [])) or 'no risk listed'}" for s in tier_c)
    out.append(risk)
    assets = [a for s in scenes for a in s.get("required_assets", [])]
    to_build = ordered_unique(a["id"] for a in assets if a["status"] == "to_build")
    to_source = ordered_unique(a["id"] for a in assets if a["status"] == "to_source")
    if assets:
        line = "**Assets to make or source:** " + ("to build: " + ", ".join(to_build) if to_build else "nothing to build")
        line += " · " + ("to source: " + ", ".join(to_source) + " (each needs a verified licence)" if to_source else "nothing to source")
    else:
        line = "**Assets to make or source:** none listed (scenes have no required_assets yet)"
    out += [line, "", "---", ""]

    for s in scenes:
        out.append(f"## {s['id']} · {s['title']} · ~{seconds(s['estimated_duration_s'])} s")
        out.append("")
        out.append(f"> **Narration:** \"{s['narration']}\"")
        out.append("")
        if contact_dir is not None and (contact_dir / f"blocking_{s['id']}.png").exists():
            out += [f"![{s['id']} blocking stills](contact_sheets/blocking_{s['id']}.png)", ""]
        env = s["environment"]
        where = clause(env["description"]) + (f" ({env['time_of_day']})" if env.get("time_of_day") else "")
        who = " / ".join(
            f"{c['ref']}: {c['role']}" + (f", {c['wardrobe']}" if c.get("wardrobe") else "")
            + (f"; starts {c['start_state']}" if c.get("start_state") else "")
            for c in s["characters"]) or "nobody on screen"
        cam = s["camera"]
        camera = f"{words(cam['shot_size'])} · {words(cam['angle'])} · {words(cam['movement'])}"
        if cam.get("lens_mm_hint"):
            camera += f" · ~{cam['lens_mm_hint']:g} mm"
        camera += f", {lower_first(clause(cam['position']))}"
        light = s["lighting"]["mood"] + (f" ({s['lighting']['preset']})" if s["lighting"].get("preset") else "")
        if s.get("palette"):
            light += f"; palette: {palette_text(s)}"
        effects = "; ".join(effect_text(fx) for fx in s["vfx"]) or "none"
        sound = "; ".join(clause(x["description"]) for x in s["sfx"]) or "none"
        tr = s["transition_out"]
        out_t = words(tr["type"]) + (f" {tr['duration_s']:g} s" if tr.get("duration_s") else "")
        if tr.get("note"):
            out_t += f" ({clause(tr['note'])})"
        feas = s["feasibility"]
        build = f"Tier {TIER_SHORT[feas['tier']]}." + (" " + " ".join(feas.get("risks", [])) if feas.get("risks") else "")
        req = ", ".join(f"{a['id']} ({a['kind']}, {words(a['status'])})" for a in s.get("required_assets", [])) or "none listed"
        out += ["| | |", "|---|---|",
                f"| **Where** | {cell(where)} |",
                f"| **Who** | {cell(who)} |",
                f"| **Camera** | {cell(camera)} |",
                f"| **Light & colour** | {cell(light)} |",
                f"| **Effects** | {cell(effects)} |",
                f"| **Sound** | {cell(sound)} |",
                f"| **Out** | {cell(out_t)} |",
                f"| **Build** | {cell(build)} |",
                f"| **Assets** | {cell(req)} |",
                "", "**Beats**"]
        for i, b in enumerate(s["beats"], 1):
            t = ""
            if b.get("est_start_s") is not None and b.get("est_end_s") is not None:
                t = f", ~{seconds(b['est_start_s'])}–{seconds(b['est_end_s'])} s"
            line = f"{i}. **{b['id']}** ({', '.join(b['sentence_ids'])}{t}): {b['action'].rstrip()}"
            line += f" *Moves: {', '.join(words(m) for m in b['motion'])}.*"
            if b.get("visual_focus"):
                line += f" Focus: {b['visual_focus']}"
            out.append(line)
        out += ["", "---", ""]

    out += ["### Your decision", "", "Reply with one of:",
            "- **\"Approve the storyboard\"**: we fix the project's visual style (you'll see it only if it changes the house look), "
            "generate narration, and start building scenes.",
            f"- **\"Change sNN: …\"**: tell us what to change in a scene (camera, action, mood, effect). "
            f"We'll revise and show revision {rev + 1}.",
            "- **\"Simplify\"**: we reduce build risk (fewer places, fewer new assets).", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--project", required=True)
    target = p.add_mutually_exclusive_group()
    target.add_argument("--out", help="output path (default: storyboard/storyboard.md in the project)")
    target.add_argument("--stdout", action="store_true")
    args = p.parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
        sb = load_json(project_dir / "storyboard" / "storyboard.json")
        studio = load_json(CONFIG_DIR / "studio.json")
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    resolution = studio["defaults"]["resolution"].get(sb["aspect"]) or studio["defaults"]["resolution"]["vertical"]
    text = render(sb, resolution, project_dir / "storyboard" / "contact_sheets", library_characters())
    if args.stdout:
        sys.stdout.write(text)
        return 0
    out = Path(args.out) if args.out else project_dir / "storyboard" / "storyboard.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
