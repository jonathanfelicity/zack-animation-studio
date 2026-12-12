#!/usr/bin/env python3
"""Render the transparent caption overlay for a project (headless Blender).

    uv run scripts/captions/render_overlay.py --project <slug|path> [--delivery vertical_1080] [--force] [--dry-run]

Reads edit/captions.json, plans/timeline.json and the caption font registered in assets/registry.json.

How it stays fast and frame-accurate:
  1. Every frame of the programme is mapped to a caption *state*: which chunk is on screen, which word
     is active (highlighted), and the pop-in scale (96 % and 98 % on a chunk's first two frames when the
     style asks for `pop_in_subtle`). Frames without a caption map to one fully transparent image.
  2. One RGBA PNG is rendered per distinct state (Blender EEVEE, orthographic camera, emission
     materials, Standard view transform so colours come out exactly as the hex values), into
     edit/captions/overlay_states/<hash>.png. States already rendered with identical inputs are reused.
  3. edit/captions/overlay/NNNN.png (global frames 0001…total_frames, the media contract) is laid
     out as hardlinks to the state images (copies if the filesystem refuses links). ffmpeg reads it as an
     ordinary image sequence, so timing is exact to the frame.
  4. edit/captions/overlay_manifest.json records the captions, timeline and font hashes, the delivery
     and the resolution. The assembler refuses an overlay whose manifest does not match.

The same file runs inside Blender (`--blender-job <json>`) to do step 2.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Any

try:  # inside Blender
    import bpy  # type: ignore
except ImportError:  # normal Python (project venv)
    bpy = None

RENDERER_VERSION = 1          # bump when the layout or look changes: invalidates cached state images
CAP_RATIO = 0.72              # cap height / em of a grotesque sans (Inter: 1490/2048 = 0.727); font_size_px is the em size
LINE_ADVANCE_CAP = 1.65       # baseline-to-baseline distance in cap heights (~1.2 em)
PAD_X_CAP = 0.85              # box padding left/right, in cap heights
PAD_Y_CAP = 0.65              # box padding top/bottom, in cap heights (descenders sit in the bottom padding)
RADIUS_CAP = 0.45             # corner radius, in cap heights
EMBOLDEN_EM = 0.012           # outline offset per side (fraction of em): Inter Regular → about semibold weight
POP_SCALES = (0.96, 0.98)     # pop_in_subtle: scale on a caption's first two frames
HORIZONTAL_POSITION_Y = 84.0  # lower third for 16:9 deliveries of a vertical project
EPS = 1e-6
STATE_DIR_REL = "edit/captions/overlay_states"
MANIFEST_REL = "edit/captions/overlay_manifest.json"
DEFAULT_OVERLAY_REL = "edit/captions/overlay"


# ----- pure helpers (no Blender, no studio_core): unit-tested -------------------------------------

def chunk_frame_range(start_s: float, end_s: float, fps: int, total_frames: int) -> tuple[int, int]:
    """Frames g (1-based) with start_s <= (g-1)/fps < end_s. Returns (first, last); last < first if empty."""
    first = math.ceil((start_s - EPS) * fps) + 1
    last = math.ceil((end_s - EPS) * fps)
    return max(1, first), min(total_frames, last)


def token_map(text: str, words: list[dict]) -> list[int] | None:
    """Map each timed word to its token index in the caption text, or None when they cannot be matched."""
    tokens = text.split()
    if not words:
        return None
    if len(tokens) == len(words):
        return list(range(len(tokens)))

    def norm(s: str) -> str:
        return "".join(ch for ch in s.lower() if ch.isalnum())

    out, j = [], 0
    for w in words:
        target = norm(w["w"])
        while j < len(tokens) and norm(tokens[j]) != target:
            j += 1
        if j == len(tokens):
            return None
        out.append(j)
        j += 1
    return out


def active_word(words: list[dict], t_mid: float) -> int:
    """Index of the word being spoken at t_mid (kept through gaps), or -1 before the first / after the last."""
    if not words or t_mid < words[0]["start_s"] - EPS or t_mid >= words[-1]["end_s"] - EPS:
        return -1
    idx = -1
    for i, w in enumerate(words):
        if w["start_s"] <= t_mid + EPS:
            idx = i
        else:
            break
    return idx


def plan_frames(chunks: list[dict], fps: int, total_frames: int, pop_in: bool, highlight: bool) -> tuple[list[tuple[int, int, float] | None], list[str]]:
    """Per frame (index 0 = frame 1): None, or (chunk index, active token index or -1, scale)."""
    frames: list[tuple[int, int, float] | None] = [None] * total_frames
    warnings: list[str] = []
    for ci, chunk in enumerate(chunks):
        first, last = chunk_frame_range(chunk["start_s"], chunk["end_s"], fps, total_frames)
        if last < first:
            warnings.append(f"{chunk['id']} is shorter than one frame and is not shown")
            continue
        words = chunk.get("words") or []
        tmap = token_map(chunk["text"], words) if highlight else None
        if highlight and words and tmap is None:
            warnings.append(f"{chunk['id']}: timed words do not match the caption text, so no word highlight")
        for g in range(first, last + 1):
            if frames[g - 1] is not None:
                warnings.append(f"{chunk['id']} overlaps another caption at frame {g}; the later caption wins")
            k = g - first
            scale = POP_SCALES[k] if pop_in and k < len(POP_SCALES) else 1.0
            tok = -1
            if tmap is not None:
                wi = active_word(words, (g - 0.5) / fps)
                tok = tmap[wi] if wi >= 0 else -1
            frames[g - 1] = (ci, tok, scale)
    return frames, warnings


def wrap_tokens(tokens: list[str], max_chars: int, max_lines: int) -> tuple[list[list[int]], bool]:
    """Split token indices into lines (1 or 2). Returns (lines, overflow) where overflow means a line exceeds max_chars."""
    n = len(tokens)
    one = len(" ".join(tokens))
    if one <= max_chars or max_lines < 2 or n < 2:
        return [list(range(n))], one > max_chars
    best, best_len = None, None
    for k in range(1, n):
        a, b = len(" ".join(tokens[:k])), len(" ".join(tokens[k:]))
        worst = max(a, b)
        if best_len is None or worst < best_len or (worst == best_len and a >= b):
            best, best_len = k, worst
    assert best is not None and best_len is not None
    return [list(range(best)), list(range(best, n))], best_len > max_chars


def png_rgba_transparent(path: Path, width: int, height: int) -> None:
    """Write a fully transparent RGBA PNG with the stdlib (used for frames without a caption)."""
    raw = b"".join(b"\x00" + b"\x00" * (width * 4) for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def png_info(path: Path) -> tuple[int, int, int] | None:
    """(width, height, colour type) from a PNG header, or None if the file is not a complete PNG."""
    try:
        with path.open("rb") as fh:
            head = fh.read(33)
            if len(head) < 33 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
                return None
            fh.seek(-12, os.SEEK_END)
            if fh.read(12)[4:8] != b"IEND":
                return None
    except OSError:
        return None
    width, height = struct.unpack(">II", head[16:24])
    return width, height, head[25]


def state_hash(spec: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]


# ----- Blender side ---------------------------------------------------------------------------------

def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _hex_linear(hexc: str) -> tuple[float, float, float]:
    h = hexc.lstrip("#")
    return tuple(_srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))  # type: ignore[return-value]


def _emission_material(name: str, hexc: str, alpha: float = 1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*_hex_linear(hexc), 1.0)
    em.inputs["Strength"].default_value = 1.0
    if alpha < 1.0:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs["Fac"].default_value = alpha
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
        mat.surface_render_method = "BLENDED"
    else:
        nt.links.new(em.outputs[0], out.inputs[0])
    return mat


def _rounded_rect(mesh, w: float, h: float, r: float, segments: int = 10) -> None:
    import bmesh  # type: ignore
    r = max(0.0, min(r, w / 2 - 1e-4, h / 2 - 1e-4))
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0.0), (-w / 2 + r, h / 2 - r, 90.0), (-w / 2 + r, -h / 2 + r, 180.0), (w / 2 - r, -h / 2 + r, 270.0)):
        for s in range(segments + 1):
            a = math.radians(a0 + 90.0 * s / segments)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), 0.0))
    bm = bmesh.new()
    verts = [bm.verts.new(p) for p in pts]
    bm.faces.new(verts)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def blender_main(job_path: str) -> None:
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    width, height = job["resolution"]
    style = job["style"]
    unit = 100.0  # pixels per Blender unit
    scene = bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    cam_data = bpy.data.cameras.new("overlay_cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = max(width, height) / unit
    cam = bpy.data.objects.new("overlay_cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0.0, 0.0, 10.0)
    scene.camera = cam

    text_mat = _emission_material("caption_text", style["text_color"])
    hl_mat = _emission_material("caption_highlight", style.get("highlight_color") or style["text_color"])
    box_mat = _emission_material("caption_box", style["box_color"], float(style["box_opacity"]))

    font = bpy.data.fonts.load(job["font_path"])
    curve = bpy.data.curves.new("caption_text", type="FONT")
    curve.font = font
    curve.materials.append(text_mat)
    curve.materials.append(hl_mat)
    curve.align_x = "CENTER"
    curve.align_y = "TOP_BASELINE"
    text = bpy.data.objects.new("caption_text", curve)
    rig = bpy.data.objects.new("caption_rig", None)
    box_mesh = bpy.data.meshes.new("caption_box")
    box_mesh.materials.append(box_mat)
    box = bpy.data.objects.new("caption_box", box_mesh)
    for ob in (rig, box, text):
        scene.collection.objects.link(ob)
    box.parent = rig
    text.parent = rig

    # Calibrate: cap height of "H" at size 1 (layout metrics are measured without the embolden offset).
    curve.size = 1.0
    curve.offset = 0.0
    curve.body = "H"
    bpy.context.evaluated_depsgraph_get().update()
    cap_at_1 = text.dimensions.y
    cap_px = CAP_RATIO * float(style["font_size_px"])
    base_size = (cap_px / unit) / cap_at_1
    max_box_w = (job["box_max_x"] - job["box_min_x"]) * width

    results = []
    for chunk in job["chunks"]:
        lines: list[list[str]] = chunk["lines"]
        body = "\n".join(" ".join(line) for line in lines)
        # character ranges per (line, token)
        ranges: dict[tuple[int, int], tuple[int, int]] = {}
        pos = 0
        for li, line in enumerate(lines):
            for ti, tok in enumerate(line):
                ranges[(li, ti)] = (pos, pos + len(tok))
                pos += len(tok) + 1  # space or newline
        size = base_size
        curve.size = size
        curve.offset = 0.0
        curve.space_line = LINE_ADVANCE_CAP * cap_at_1  # line advance = size * space_line
        curve.body = body
        bpy.context.evaluated_depsgraph_get().update()
        text_w_px = text.dimensions.x * unit
        cap = cap_px
        shrink = 1.0
        if text_w_px + 2 * PAD_X_CAP * cap > max_box_w:
            shrink = max_box_w / (text_w_px + 2 * PAD_X_CAP * cap)
            size *= shrink
            cap *= shrink
            curve.size = size
            text_w_px *= shrink
        curve.offset = EMBOLDEN_EM * (cap / CAP_RATIO) / unit
        n = len(lines)
        block_h = cap + (n - 1) * LINE_ADVANCE_CAP * cap
        box_w = text_w_px + 2 * PAD_X_CAP * cap
        box_h = block_h + 2 * PAD_Y_CAP * cap
        _rounded_rect(box_mesh, box_w / unit, box_h / unit, RADIUS_CAP * cap / unit)
        cx_px = min(width * job["box_center_x"], width * job["box_max_x"] - box_w / 2)
        cx_px = max(cx_px, width * job["box_min_x"] + box_w / 2)
        cy_px = chunk["center_y_px"]
        rig.location = ((cx_px - width / 2) / unit, (height / 2 - cy_px) / unit, 0.0)
        box.location = (0.0, 0.0, 0.0)
        text.location = (0.0, (block_h / 2 - cap) / unit, 0.01)
        for state in chunk["states"]:
            active = state["active"]
            hl = ranges.get((active[0], active[1])) if active else None
            for i in range(len(curve.body_format)):
                curve.body_format[i].material_index = 1 if hl and hl[0] <= i < hl[1] else 0
            s = float(state["scale"])
            rig.scale = (s, s, 1.0)
            scene.render.filepath = state["file"]
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            results.append({"file": state["file"], "render_s": round(time.time() - t0, 3)})
        if shrink < 1.0:
            results.append({"warning": f"{chunk['id']}: text scaled to {shrink:.0%} to keep the box inside the safe width"})
    Path(job["result_path"]).write_text(json.dumps({"results": results, "cap_px": cap_px}, indent=1), encoding="utf-8")


# ----- studio side ------------------------------------------------------------------------------------

def _studio_imports():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
    from studio_core import schemas  # noqa: E402
    from studio_core.jsonio import load_json, now_iso, sha256_file, write_json_atomic  # noqa: E402
    from studio_core.paths import ROOT, StudioError, resolve_project  # noqa: E402
    return schemas, load_json, now_iso, sha256_file, write_json_atomic, ROOT, StudioError, resolve_project


def default_delivery(project: dict, edit_doc: dict | None) -> str:
    if edit_doc and edit_doc.get("outputs"):
        return edit_doc["outputs"][0]["name"]
    aspect = project.get("brief", {}).get("aspect", "vertical")
    return f"{'horizontal' if aspect == 'horizontal' else 'vertical'}_1080"


def overlay_dir_for(delivery: str, project: dict) -> str:
    primary = default_delivery(project, None)
    return DEFAULT_OVERLAY_REL if delivery == primary else f"{DEFAULT_OVERLAY_REL}_{delivery}"


def build_overlay(project_arg: str, delivery: str | None = None, force: bool = False, dry_run: bool = False, blender: str | None = None, quiet: bool = False) -> dict[str, Any]:
    """Render the overlay; returns the manifest. Raises StudioError on any problem."""
    schemas, load_json, now_iso, sha256_file, write_json_atomic, ROOT, StudioError, resolve_project = _studio_imports()
    project_dir = resolve_project(project_arg)
    project = load_json(project_dir / "project.json")
    captions_path = project_dir / "edit" / "captions.json"
    timeline_path = project_dir / "plans" / "timeline.json"
    if not captions_path.is_file():
        raise StudioError("edit/captions.json is missing: run scripts/captions/build_captions.py first")
    captions = load_json(captions_path)
    errors = schemas.validate(captions, "captions")
    if errors:
        raise StudioError("edit/captions.json is invalid:\n  " + "\n  ".join(errors))
    timeline = load_json(timeline_path)
    fps, total = int(timeline["fps"]), int(timeline["total_frames"])
    edit_path = project_dir / "edit" / "edit.json"
    edit_doc = load_json(edit_path) if edit_path.is_file() else None
    delivery = delivery or default_delivery(project, edit_doc)
    presets = load_json(ROOT / "config" / "render_presets.json")
    if delivery not in presets["deliveries"]:
        raise StudioError(f"unknown delivery '{delivery}' (config/render_presets.json → deliveries: {', '.join(presets['deliveries'])})")
    dspec = presets["deliveries"][delivery]
    width, height = int(dspec["width"]), int(dspec["height"])
    horizontal = dspec["aspect"] == "horizontal"

    style = captions["style"]
    registry = load_json(ROOT / "assets" / "registry.json")
    font_entry = next((a for a in registry["assets"] if a["id"] == style["font_asset_id"]), None)
    if font_entry is None or font_entry["type"] != "font":
        raise StudioError(f"caption font '{style['font_asset_id']}' is not registered as a font in assets/registry.json (never render with an unregistered or system font)")
    font_path = ROOT / font_entry["path"]
    if not font_path.is_file():
        raise StudioError(f"registered font file {font_entry['path']} does not exist")
    if project.get("brief", {}).get("monetized") and font_entry["license"]["commercial_use"] != "allowed":
        raise StudioError(f"font {font_entry['id']} has commercial_use '{font_entry['license']['commercial_use']}': blocked for a monetized project")
    font_sha = sha256_file(font_path)
    if font_entry.get("sha256") and font_entry["sha256"] != font_sha:
        raise StudioError(f"font file {font_entry['path']} does not match the sha256 in the registry")

    overlay_rel = overlay_dir_for(delivery, project)
    if delivery == default_delivery(project, None) and captions.get("overlay") != overlay_rel and not dry_run:
        captions["overlay"] = overlay_rel
        captions["meta"]["updated_at"] = now_iso()
        write_json_atomic(captions_path, captions)

    chunks = captions["chunks"]
    highlight = bool(style.get("word_highlight", True)) and bool(style.get("highlight_color"))
    pop_in = style.get("animation") == "pop_in_subtle"
    frames, warnings = plan_frames(chunks, fps, total, pop_in, highlight)
    max_chars = int(style["max_chars_per_line"])
    max_lines = int(style.get("max_lines", 2))

    box_min_x, box_max_x = (0.08, 0.92) if horizontal else (0.08, 0.86)
    look = {
        "renderer": RENDERER_VERSION, "resolution": [width, height], "font_sha256": font_sha,
        "font_size_px": style["font_size_px"], "text_color": style["text_color"],
        "highlight_color": style.get("highlight_color"), "box_color": style["box_color"], "box_opacity": style["box_opacity"],
        "box_x": [box_min_x, 0.5, box_max_x],
    }
    state_dir = project_dir / STATE_DIR_REL
    job_chunks: dict[int, dict[str, Any]] = {}
    frame_files: list[str] = []
    used_states: dict[str, dict[str, Any]] = {}
    chunk_layout: dict[int, tuple[list[list[str]], list[tuple[int, int]], float]] = {}
    for ci, chunk in enumerate(chunks):
        tokens = chunk["text"].split()
        line_idx, overflow = wrap_tokens(tokens, max_chars, max_lines)
        if overflow:
            warnings.append(f"{chunk['id']}: '{chunk['text']}' does not fit {max_lines} line(s) of {max_chars} characters")
        lines = [[tokens[i] for i in li] for li in line_idx]
        tok_pos = [(l, j) for l, li in enumerate(line_idx) for j in range(len(li))]
        if horizontal and project.get("brief", {}).get("aspect") != "horizontal":
            pos_pct = HORIZONTAL_POSITION_Y
        else:
            pos_pct = float(chunk.get("position_override_y_pct", style["position_y_pct"]))
        if not horizontal and "position_override_y_pct" not in chunk and not 62 <= pos_pct <= 70:
            warnings.append(f"{chunk['id']}: caption centre at {pos_pct}% is outside the house band (62–70%)")
        chunk_layout[ci] = (lines, tok_pos, pos_pct)

    empty_name = f"empty_{width}x{height}.png"
    for g, st in enumerate(frames, 1):
        if st is None:
            frame_files.append(empty_name)
            continue
        ci, tok, scale = st
        lines, tok_pos, pos_pct = chunk_layout[ci]
        active = list(tok_pos[tok]) if tok >= 0 else None
        spec = {**look, "lines": lines, "active": active, "scale": scale, "center_y_px": round(pos_pct / 100.0 * height, 2)}
        name = state_hash(spec) + ".png"
        frame_files.append(name)
        if name not in used_states:
            used_states[name] = {"chunk": ci, "active": active, "scale": scale}
            if force or png_info(state_dir / name) is None:
                job = job_chunks.setdefault(ci, {"id": chunks[ci]["id"], "lines": lines, "center_y_px": spec["center_y_px"], "states": []})
                job["states"].append({"file": str(state_dir / name), "active": active, "scale": scale})

    to_render = sum(len(c["states"]) for c in job_chunks.values())
    if dry_run:
        print(f"{len(chunks)} captions, {len(used_states)} caption states ({to_render} to render), {total} frames at {width}x{height} → {overlay_rel}/")
        for w in warnings:
            print(f"warning: {w}")
        return {}

    state_dir.mkdir(parents=True, exist_ok=True)
    png_rgba_transparent(state_dir / empty_name, width, height)
    render_seconds = 0.0
    if job_chunks:
        tmp_dir = project_dir / "edit" / "captions"
        job_file = tmp_dir / ".overlay_job.json"
        result_file = tmp_dir / ".overlay_result.json"
        job_doc = {
            "resolution": [width, height], "font_path": str(font_path), "style": style,
            "box_min_x": box_min_x, "box_max_x": box_max_x, "box_center_x": 0.5,
            "chunks": list(job_chunks.values()), "result_path": str(result_file),
        }
        job_file.write_text(json.dumps(job_doc), encoding="utf-8")
        result_file.unlink(missing_ok=True)
        studio_cfg = load_json(ROOT / "config" / "studio.json")
        blender_bin = blender or studio_cfg["tools"]["blender"]
        cmd = [blender_bin, "--background", "--factory-startup", "--python-exit-code", "1",
               "--python", str(Path(__file__).resolve()), "--", "--blender-job", str(job_file)]
        t0 = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True)
        render_seconds = time.time() - t0
        if proc.returncode != 0 or not result_file.is_file():
            tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-25:])
            raise StudioError(f"Blender overlay render failed (exit {proc.returncode}):\n{tail}")
        result = json.loads(result_file.read_text(encoding="utf-8"))
        warnings += [r["warning"] for r in result["results"] if "warning" in r]
        job_file.unlink(missing_ok=True)
        result_file.unlink(missing_ok=True)

    for name in set(frame_files):
        info = png_info(state_dir / name)
        if info is None or info[0] != width or info[1] != height or info[2] != 6:
            raise StudioError(f"state image {STATE_DIR_REL}/{name} is missing or not a {width}x{height} RGBA PNG")

    out_dir = project_dir / overlay_rel
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    linked = copied = 0
    for g, name in enumerate(frame_files, 1):
        dst = out_dir / f"{g:04d}.png"
        try:
            os.link(state_dir / name, dst)
            linked += 1
        except OSError:
            shutil.copyfile(state_dir / name, dst)
            copied += 1

    manifest = {
        "renderer_version": RENDERER_VERSION,
        "created_at": now_iso(),
        "delivery": delivery,
        "resolution": [width, height],
        "fps": fps,
        "total_frames": total,
        "overlay_dir": overlay_rel,
        "frame_pattern": "%04d.png",
        "captions_sha256": sha256_file(captions_path),
        "timeline_sha256": sha256_file(timeline_path),
        "font_asset_id": font_entry["id"],
        "font_sha256": font_sha,
        "states": len(used_states) + 1,
        "states_rendered": to_render,
        "frames_with_caption": sum(1 for f in frames if f is not None),
        "render_seconds": round(render_seconds, 2),
        "hardlinked_frames": linked,
        "copied_frames": copied,
        "warnings": warnings,
    }
    write_json_atomic(project_dir / MANIFEST_REL, manifest)
    # remove state images no longer referenced by this delivery's overlay
    keep = set(frame_files)
    for old in state_dir.glob("*.png"):
        if old.name not in keep and old.stat().st_nlink <= 1:
            old.unlink()
    if not quiet:
        print(f"{overlay_rel}/: {total} frames ({manifest['frames_with_caption']} with a caption) at {width}x{height}; "
              f"{manifest['states']} states, {to_render} rendered in {render_seconds:.1f} s")
        for w in warnings:
            print(f"warning: {w}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--blender-job" in argv:
        if bpy is None:
            print("error: --blender-job only runs inside Blender", file=sys.stderr)
            return 1
        blender_main(argv[argv.index("--blender-job") + 1])
        return 0
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project_pos", nargs="?", metavar="project", help="slug under projects/ or a path (same as --project)")
    parser.add_argument("--project", help="slug under projects/ or a path to a project folder")
    parser.add_argument("--delivery", help="delivery name from config/render_presets.json (default: first edit.json output, else the project aspect at 1080)")
    parser.add_argument("--force", action="store_true", help="re-render every state image even if a cached one exists")
    parser.add_argument("--dry-run", action="store_true", help="plan only: print state and frame counts")
    args = parser.parse_args(argv)
    project_arg = args.project or args.project_pos
    if not project_arg:
        parser.error("--project is required")
    _, _, _, _, _, _, StudioError, _ = _studio_imports()
    try:
        build_overlay(project_arg, args.delivery, args.force, args.dry_run)
        return 0
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    if bpy is not None and "--blender-job" in sys.argv:
        blender_main(sys.argv[sys.argv.index("--blender-job") + 1])
    else:
        sys.exit(main())
