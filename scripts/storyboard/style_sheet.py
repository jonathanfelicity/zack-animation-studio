#!/usr/bin/env python3
"""Style sheet from design/style.json: a labelled swatch PNG rendered in Blender plus Markdown (visual-style-director).

    uv run scripts/storyboard/style_sheet.py --project <slug|path> [--out-dir design]

Outputs design/style_sheet.png and design/style_sheet.md:
  - palette swatches (primary, accent, danger) with house names, hex and role;
  - a caption sample (Bone words on a 70% Graphite box, the active word in the highlight colour)
    at the configured word count, with the font id and vertical position;
  - the per-scene intensity arc as bars; world concept, lighting mood, devices and render preset.
Colours are rendered with Workbench flat lighting and the Standard view transform, so swatch
pixels match the hex values (tests check this). The swatch sheet uses Blender's built-in font
for its labels; the caption font itself is whatever style.captions.font_asset_id registers.
The Markdown follows .claude/skills/visual-style-director/templates/style-sheet.md.
The same file runs inside Blender (it detects bpy) when launched by the driver with --job.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

try:
    import bpy  # type: ignore
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

ROOT = Path(__file__).resolve().parents[2]
SHEET_W, SHEET_H = 1200, 1600
BG = "#2B2F36"
DEVICE_NAMES = {"cutaway_plane": "Cutaway Plane", "scale_ladder": "Scale Ladder", "ghost_trail": "Ghost Trail",
                "time_ticker": "Time Ticker", "measure_line": "Measure Line"}
PALETTE_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*`(#[0-9A-Fa-f]{6})`\s*\|\s*([^|]+?)\s*\|\s*$")


def house_palette(path: Path) -> dict[str, dict]:
    """hex (upper) → {role, name, use} from the §2 palette table of config/house-style.md."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = PALETTE_ROW.match(line)
        if m:
            out[m.group(3).upper()] = {"role": m.group(1), "name": m.group(2), "use": m.group(4)}
    return out


def swatches(style: dict, house: dict) -> list[dict]:
    pal = style["palette"]
    items = [("primary", h) for h in pal.get("primary", [])] + [("accent", pal["accent"])]
    if pal.get("danger"):
        items.append(("danger", pal["danger"]))
    out = []
    for role, hex_color in items:
        info = house.get(hex_color.upper())
        out.append({"role": role, "hex": hex_color.upper(), "name": info["name"] if info else "custom",
                    "use": info["use"] if info else "project colour (not in the house palette)"})
    return out


# --------------------------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------------------------

def markdown(style: dict, sw: list[dict], title: str, png_rel: str | None) -> str:
    cap = style["captions"]
    lines = [f"# Style sheet: {title}", ""]
    dev = style["deviation"]
    lines.append(f"**Deviation from house style v{style['house_style_version']}:** {dev}"
                 + (" (style approval required)" if style["approval_required"] else " (no style approval needed)"))
    if style.get("rationale"):
        lines.append(f"**Why:** {style['rationale']}")
    lines += ["", "## The world", "", style["world_concept"], "", "## Colour", "",
              "| Role | Colour | Where you'll see it |", "|---|---|---|"]
    for s in sw:
        lines.append(f"| {s['role'].capitalize()} | {s['name']} `{s['hex']}` | {s['use']} |")
    if style["palette"].get("notes"):
        lines += ["", style["palette"]["notes"]]
    lines += ["", "## Light and intensity", "", style["lighting_mood"], ""]
    arc = style.get("intensity_arc", [])
    if arc:
        lines.append("| Scene | " + " | ".join(a["scene_id"] for a in arc) + " |")
        lines.append("|---|" + "---|" * len(arc))
        lines.append("| Intensity (0–10) | " + " | ".join(str(a["level"]) for a in arc) + " |")
        notes = [f"{a['scene_id']}: {a['note']}" for a in arc if a.get("note")]
        if notes:
            lines += ["", "Notes: " + "; ".join(notes) + "."]
    lines += ["", "## Camera and composition", ""]
    lines += [f"- {c}" for c in style.get("camera_language", [])]
    lines += [f"- {c}" for c in style.get("composition_rules", [])]
    hl = next((s["name"] for s in sw if s["hex"] == cap["highlight_color"].upper()), cap["highlight_color"])
    lines.append(f"- Captions: font `{cap['font_asset_id']}`, centred at {cap['position_y_pct']}% height, "
                 f"up to {cap['max_words']} words, active word in {hl} `{cap['highlight_color'].upper()}`.")
    lines += ["", "## Materials", ""] + [f"- {m}" for m in style.get("materials", [])]
    lines += ["", "## Devices", ""]
    devs = style.get("signature_devices", [])
    lines += [f"- {DEVICE_NAMES.get(d, d)}" for d in devs] or ["- none"]
    lines += ["", f"**Final render preset:** `{style['render_preset_final']}`", "",
              "## What changes compared with the house style", ""]
    if dev in ("none", "minor"):
        lines.append("No house rule changes (deviation: " + dev + ")." + (f" {style['rationale']}" if dev == "minor" and style.get("rationale") else ""))
    else:
        lines.append("See the rationale above; list each changed house rule with its reason before the style gate.")
    lines += ["", "## Originality", "", style["originality_check"], ""]
    if png_rel:
        lines.append(f"**Previews:** swatch sheet `{png_rel}` (palette, caption sample, intensity arc). "
                     "No lookdev stills yet: those come from the scene build.")
    else:
        lines.append("**Previews:** none rendered.")
    lines.append("")
    return "\n".join(lines)


def driver_main(argv: list[str] | None = None) -> int:
    import argparse
    import os
    import subprocess
    import tempfile

    sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))
    sys.path.insert(0, str(ROOT / "scripts" / "rendering"))
    from studio_core.jsonio import load_json  # noqa: E402
    from studio_core.paths import CONFIG_DIR, StudioError, resolve_project  # noqa: E402
    import frames as fr  # noqa: E402

    p = argparse.ArgumentParser(description="Render design/style.json as a swatch sheet PNG + Markdown")
    p.add_argument("--project", required=True)
    p.add_argument("--out-dir", help="folder for style_sheet.png/.md (default: the project's design/)")
    p.add_argument("--no-render", action="store_true", help="write the Markdown only")
    p.add_argument("--blender")
    args = p.parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
        style = load_json(project_dir / "design" / "style.json")
        studio = load_json(CONFIG_DIR / "studio.json")
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    house = house_palette(CONFIG_DIR / "house-style.md")
    sw = swatches(style, house)
    out_dir = Path(args.out_dir) if args.out_dir else project_dir / "design"
    out_dir.mkdir(parents=True, exist_ok=True)
    png = out_dir / "style_sheet.png"
    title = style["meta"]["project"]
    pj = project_dir / "project.json"
    if pj.exists():
        try:
            title = load_json(pj).get("title", title)
        except StudioError:
            pass
    if not args.no_render:
        job = {"style": style, "swatches": sw, "title": title, "out": str(png.resolve()),
               "house": {v["name"]: k for k, v in house.items()}}
        fd, job_path = tempfile.mkstemp(prefix="style_sheet_", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(job, fh)
        blender = args.blender or os.environ.get("STUDIO_BLENDER") or studio["tools"]["blender"]
        proc = subprocess.run([blender, "--background", "--factory-startup", "--python-exit-code", "1",
                               "--python", str(Path(__file__).resolve()), "--", "--job", job_path], capture_output=True, text=True)
        Path(job_path).unlink(missing_ok=True)
        info = fr.inspect_png(png)
        if proc.returncode != 0 or not info["ok"]:
            tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-12:])
            print(f"error: Blender failed (exit {proc.returncode}):\n{tail}", file=sys.stderr)
            return 1
    try:
        png_rel = str(png.relative_to(project_dir)) if png.exists() else None
    except ValueError:
        png_rel = str(png) if png.exists() else None
    md = out_dir / "style_sheet.md"
    md.write_text(markdown(style, sw, title, png_rel), encoding="utf-8")
    print(md)
    if png.exists():
        print(png)
    return 0


# --------------------------------------------------------------------------------------------
# Blender side: orthographic camera over a 12 x 16 unit canvas (1 unit = 100 px)
# --------------------------------------------------------------------------------------------

def _lin(hex_color: str):
    h = hex_color.lstrip("#")
    vals = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        vals.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(vals)


def _mix(hex_a: str, hex_b: str, a: float) -> str:
    """a * colour A over (1 - a) * colour B, in display (sRGB) space like a UI alpha blend."""
    ca = [int(hex_a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(hex_b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(a * x + (1 - a) * y):02X}" for x, y in zip(ca, cb))


def _pos(x_px: float, y_px: float, z: float = 0.0):
    return (x_px / 100 - SHEET_W / 200, SHEET_H / 200 - y_px / 100, z)


def _rect(name: str, x_px: float, y_px: float, w_px: float, h_px: float, hex_color: str, z: float = 0.0):
    x0, y0, _ = _pos(x_px, y_px)
    x1, y1, _ = _pos(x_px + w_px, y_px + h_px)
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x0, y1, z), (x1, y1, z), (x1, y0, z), (x0, y0, z)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.color = (*_lin(hex_color), 1.0)
    return ob


def _text(name: str, body: str, x_px: float, y_px: float, size_px: float, hex_color: str, align: str = "LEFT", z: float = 0.1):
    cu = bpy.data.curves.new(name, type="FONT")
    cu.body = body
    cu.size = size_px / 100
    cu.align_x = align
    cu.align_y = "TOP"
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = _pos(x_px, y_px, z)
    ob.color = (*_lin(hex_color), 1.0)
    return ob


def _wrap(text: str, width: int) -> str:
    out, cur = [], ""
    for w in text.split():
        if len(cur) + len(w) + 1 > width and cur:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        out.append(cur)
    return "\n".join(out)


def blender_main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:]
    job = json.loads(Path(argv[argv.index("--job") + 1]).read_text(encoding="utf-8"))
    style, sw = job["style"], job["swatches"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = SHEET_W, SHEET_H, 100
    sh = sc.display.shading
    sh.light = "FLAT"
    sh.color_type = "OBJECT"
    sh.show_shadows = False
    sh.show_cavity = False
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    world = bpy.data.worlds.new("sheet")
    world.color = _lin(BG)
    sc.world = world
    cam = bpy.data.objects.new("sheet_cam", bpy.data.cameras.new("sheet_cam"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(SHEET_W, SHEET_H) / 100
    cam.location = (0, 0, 10)
    sc.collection.objects.link(cam)
    sc.camera = cam

    bone, grey, graphite = "#F2EDE4", "#A9AEB4", "#1E2126"
    _rect("bg", 0, 0, SHEET_W, SHEET_H, BG, z=-0.1)
    _text("title", f"Style sheet · {job['title']}", 60, 50, 46, bone)
    sub = (f"house style v{style['house_style_version']} · deviation {style['deviation']} · "
           f"style approval {'required' if style['approval_required'] else 'not required'} · final preset {style['render_preset_final']}")
    _text("subtitle", sub, 60, 112, 20, grey)

    # palette swatches: up to 5 per row
    _text("h_palette", "PALETTE", 60, 170, 22, "#FFC83D")
    size, gap, x0, y0 = 184, 46, 60, 210
    for i, s in enumerate(sw):
        col, row = i % 5, i // 5
        x, y = x0 + col * (size + gap), y0 + row * (size + 140)
        _rect(f"sw_border_{i}", x - 3, y - 3, size + 6, size + 6, bone, z=0.0)
        _rect(f"sw_{i}", x, y, size, size, s["hex"], z=0.01)
        _text(f"sw_name_{i}", s["name"], x, y + size + 14, 24, bone)
        _text(f"sw_hex_{i}", s["hex"], x, y + size + 48, 20, grey)
        _text(f"sw_role_{i}", s["role"], x, y + size + 76, 18, grey)
    rows = (len(sw) + 4) // 5
    y = y0 + rows * (size + 140) + 10

    # caption sample
    cap = style["captions"]
    _text("h_captions", "CAPTIONS", 60, y, 22, "#FFC83D")
    sample = ["Both", "objects", "land", "together", "at", "once"][: max(2, min(int(cap["max_words"]), 6))]
    box_y = y + 50
    font_px = 54
    box = _rect("cap_box", 0, 0, 1, 1, _mix(graphite, BG, 0.7), z=0.02)  # resized after measuring the words
    words = []
    for i, w in enumerate(sample):
        words.append(_text(f"cap_w{i}", w, 0, box_y + 26, font_px, cap["highlight_color"] if i == 1 else bone, z=0.05))
    bpy.context.view_layer.update()
    space = font_px * 0.28
    widths = [ob.dimensions.x * 100 for ob in words]
    total = sum(widths) + space * (len(words) - 1)
    x = (SHEET_W - total) / 2
    for ob, wpx in zip(words, widths):
        ob.location = _pos(x, box_y + 26, 0.05)
        x += wpx + space
    pad_x, box_h = 36, font_px + 56
    bx0, by0, _ = _pos((SHEET_W - total) / 2 - pad_x, box_y)
    bx1, by1, _ = _pos((SHEET_W + total) / 2 + pad_x, box_y + box_h)
    box.data.vertices[0].co = (bx0, by1, 0.02)
    box.data.vertices[1].co = (bx1, by1, 0.02)
    box.data.vertices[2].co = (bx1, by0, 0.02)
    box.data.vertices[3].co = (bx0, by0, 0.02)
    hl_name = next((n for n, h in job["house"].items() if h == cap["highlight_color"].upper()), cap["highlight_color"])
    _text("cap_note", f"Bone on 70% Graphite · active word {hl_name} · up to {cap['max_words']} words · centred at "
          f"{cap['position_y_pct']}% height · font {cap['font_asset_id']} (labels here use Blender's built-in font)",
          60, box_y + box_h + 18, 17, grey)
    y = box_y + box_h + 80

    # intensity arc
    arc = style.get("intensity_arc", [])
    _text("h_arc", "INTENSITY ARC", 60, y, 22, "#FFC83D")
    base_y, bar_w = y + 50 + 200, 70
    peak = max((a["level"] for a in arc), default=0)
    for i, a in enumerate(arc):
        bx = 80 + i * (bar_w + 40)
        h = max(4, a["level"] * 20)
        _rect(f"arc_{i}", bx, base_y - h, bar_w, h, style["palette"]["accent"] if a["level"] == peak else "#0F6E78", z=0.01)
        _text(f"arc_lv_{i}", str(a["level"]), bx + bar_w / 2, base_y - h - 34, 22, bone, align="CENTER")
        _text(f"arc_id_{i}", a["scene_id"], bx + bar_w / 2, base_y + 10, 20, grey, align="CENTER")
    y = base_y + 70

    # words
    devices = ", ".join(DEVICE_NAMES.get(d, d) for d in style.get("signature_devices", [])) or "none"
    blocks = [("WORLD", style["world_concept"]), ("LIGHT", style["lighting_mood"]), ("DEVICES", devices)]
    for label, text in blocks:
        _text(f"h_{label}", label, 60, y, 20, "#FFC83D")
        body = _wrap(text, 92)
        _text(f"t_{label}", body, 200, y, 20, bone)
        y += 34 * (body.count("\n") + 1) + 16

    sc.render.filepath = job["out"]
    bpy.ops.render.render(write_still=True)
    print(f"STYLE_SHEET {job['out']}", flush=True)


if __name__ == "__main__":
    if IN_BLENDER:
        blender_main()
    else:
        sys.exit(driver_main())
