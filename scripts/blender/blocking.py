#!/usr/bin/env python3
"""Grey-box blocking stills for storyboard contact sheets (storyboard-director, Phase 4).

    uv run scripts/blender/blocking.py --project <slug|path> [--scene sNN] [--percentage 50] [--board-scale 0.5]

Reads storyboard/storyboard.json and renders one Workbench still per beat in headless Blender:
ground, simple primitives for each character and prop, and a camera placed from the scene's shot
size, angle, lens hint and movement (the move is spread across the scene's beats: a push-in starts
wide on beat 1 and ends close on the last beat). Each still carries its own labels, rendered as
Blender text because the local ffmpeg has no drawtext: beat id, estimated time, action and camera
in the bottom 20% band (the platform-UI zone, where nothing important may sit anyway), and two
thin Deep Teal lines marking the 62-70% caption band.

Outputs (in the project):
    storyboard/contact_sheets/beats/<beat_id>.png   one still per beat
    storyboard/contact_sheets/blocking_<sNN>.png    the scene's beats side by side
    storyboard/contact_sheets/blocking_board.png    every scene, one row each (scaled by --board-scale)

This is blocking, not art: positions come from simple rules (shot size → framing height, angle →
camera elevation, "raises / drops / lands" in a beat → where held props sit). It shows framing,
vertical staging and camera progression so the board can be judged before anything is built.
The same file runs inside Blender (it detects bpy) when launched by the driver with --job.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

try:
    import bpy  # type: ignore
    from mathutils import Quaternion, Vector  # type: ignore
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

ROOT = Path(__file__).resolve().parents[2]

HOUSE = {"Ember Orange": "#FF6A2B", "Deep Teal": "#0F6E78", "Graphite": "#1E2126", "Bone": "#F2EDE4",
         "Signal Yellow": "#FFC83D", "Coral": "#E8735A"}

# Vertical framing height as a multiple of the reference height (a 1.75 m character).
SHOT_FRAME = {"extreme_wide": 17.0, "wide": 4.5, "full": 1.35, "medium": 0.78, "medium_close": 0.52,
              "close_up": 0.3, "extreme_close_up": 0.14, "macro": 0.08, "pov": 1.2, "overhead": 4.0}
# Camera elevation in degrees above the aim point.
ANGLE_ELEV = {"eye_level": 2.0, "low": -18.0, "high": 32.0, "birds_eye": 72.0, "worms_eye": -38.0,
              "dutch": 4.0, "over_shoulder": 10.0}
CHAR_H = 1.75
BIG_WORDS = {"planet", "earth", "jupiter", "saturn", "mars", "venus", "neptune", "uranus", "sun", "star", "moon", "globe", "asteroid"}
SMALL_QUALIFIERS = {"rock", "dust", "model", "toy", "ball", "map", "sample", "lander", "flag", "suit"}
SPHERE_WORDS = ("ball", "rock", "boulder", "egg", "apple", "drop", "bubble", "orb", "head", "meteor", "pebble")
CYL_WORDS = ("can", "bottle", "pole", "tower", "pillar", "tube", "pipe", "column", "handle", "hammer", "cup")
CONE_WORDS = ("rocket", "cone", "spike", "tree", "funnel", "spire")
FLAT_WORDS = ("feather", "paper", "sheet", "card", "leaf", "page", "coin", "plate")
SPACE_WORDS = ("space", "starfield", "black sky", "orbit", "night", "lunar", "moon", "vacuum")
NO_GROUND = ("falling through", "free fall", "freefall", "in orbit", "deep space", "inside the atmosphere", "cloud layer", "mid-air")
GROUND_COLORS = (
    (("lawn", "grass", "garden", "field", "park", "meadow"), "#6E8A57"),
    (("moon", "lunar", "regolith", "crater", "dust"), "#8C8A86"),
    (("sand", "desert", "beach", "dune"), "#C8B48A"),
    (("snow", "ice", "glacier"), "#E3E7EA"),
    (("water", "ocean", "sea", "lake"), "#2F6F86"),
    (("street", "road", "asphalt", "city", "concrete"), "#6C6E72"),
    (("room", "floor", "lab", "kitchen", "indoor"), "#A8A095"),
)


# --------------------------------------------------------------------------------------------
# Driver (system Python)
# --------------------------------------------------------------------------------------------

def driver_main(argv: list[str] | None = None) -> int:
    import argparse
    import os
    import subprocess
    import tempfile

    sys.path.insert(0, str(ROOT / "scripts" / "pipeline"))
    sys.path.insert(0, str(ROOT / "scripts" / "rendering"))
    sys.path.insert(0, str(ROOT / "scripts" / "storyboard"))
    from studio_core.jsonio import load_json  # noqa: E402
    from studio_core.log import get_logger  # noqa: E402
    from studio_core.paths import CONFIG_DIR, StudioError, rel_to_root, resolve_project  # noqa: E402
    import frames as fr  # noqa: E402
    import grid  # noqa: E402

    p = argparse.ArgumentParser(description="Grey-box blocking stills and contact sheets from storyboard.json")
    p.add_argument("--project", required=True)
    p.add_argument("--scene", help="only this scene (default: all)")
    p.add_argument("--percentage", type=int, default=50, help="still size as %% of the delivery resolution (default 50)")
    p.add_argument("--board-scale", type=float, default=0.5, help="cell scale of the full board relative to the stills")
    p.add_argument("--blender")
    args = p.parse_args(argv)
    try:
        project_dir = resolve_project(args.project)
        sb = load_json(project_dir / "storyboard" / "storyboard.json")
    except StudioError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    log = get_logger(project_dir)
    studio = load_json(CONFIG_DIR / "studio.json")
    res = studio["defaults"]["resolution"].get(sb["aspect"]) or studio["defaults"]["resolution"]["vertical"]
    scenes = [s for s in sb["scenes"] if not args.scene or s["id"] == args.scene]
    if not scenes:
        print(f"error: scene {args.scene} not in the storyboard", file=sys.stderr)
        return 2
    out_dir = project_dir / "storyboard" / "contact_sheets"
    beats_dir = out_dir / "beats"
    beats_dir.mkdir(parents=True, exist_ok=True)
    job = {"title": sb["title"], "aspect": sb["aspect"], "width": res["width"], "height": res["height"],
           "percentage": args.percentage, "beats_dir": str(beats_dir.resolve()), "scenes": scenes}
    fd, job_path = tempfile.mkstemp(prefix="blocking_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(job, fh)
    blender = args.blender or os.environ.get("STUDIO_BLENDER") or studio["tools"]["blender"]
    cmd = [blender, "--background", "--factory-startup", "--python-exit-code", "1",
           "--python", str(Path(__file__).resolve()), "--", "--job", job_path]
    log.info(f"blocking {len(scenes)} scene(s), {sum(len(s['beats']) for s in scenes)} beat(s) in Blender (Workbench)")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    Path(job_path).unlink(missing_ok=True)
    rendered = dict(re.findall(r"^BLOCKING_BEAT (\S+) (.+)$", proc.stdout, re.M))
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-15:])
        log.error(f"Blender failed (exit {proc.returncode}):\n{tail}")
        return 1
    cell = fr.scaled_size(res["width"], res["height"], args.percentage)
    rows: list[list[Path]] = []
    for scene in scenes:
        stills = []
        for beat in scene["beats"]:
            path = Path(rendered.get(beat["id"], beats_dir / f"{beat['id']}.png"))
            info = fr.inspect_png(path)
            if not info["ok"]:
                log.error(f"{beat['id']}: still missing or broken ({info['reason']})")
                return 1
            stills.append(path)
        sheet = grid.compose_rows([stills], out_dir / f"blocking_{scene['id']}.png", cell, pad=8,
                                  ffmpeg=studio["tools"].get("ffmpeg"))
        log.info(f"{scene['id']}: {len(stills)} beat(s) → {rel_to_root(sheet)}")
        rows.append(stills)
    if not args.scene:
        small = (int(cell[0] * args.board_scale), int(cell[1] * args.board_scale))
        board = grid.compose_rows(rows, out_dir / "blocking_board.png", small, pad=6, ffmpeg=studio["tools"].get("ffmpeg"))
        log.info(f"board: {len(rows)} scene row(s) → {rel_to_root(board)}")
    return 0


# --------------------------------------------------------------------------------------------
# Blender side
# --------------------------------------------------------------------------------------------

def _lin(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)  # type: ignore[return-value]


def _color(obj, hex_color: str) -> None:
    obj.color = (*_lin(hex_color), 1.0)


def _has(text: str, words) -> bool:
    """Whole-word (or whole-phrase) match, so 'starfield' does not count as 'field'."""
    t = text.lower()
    return any(re.search(r"\b" + re.escape(w.strip().lower()) + r"\b", t) for w in words)


def _is_big(obj: dict) -> bool:
    tokens = set(re.split(r"[\s_\-]+", obj["name"].lower()))
    if tokens & BIG_WORDS and not tokens & SMALL_QUALIFIERS:
        return True
    return _has(obj.get("description", ""), ("planet", "gas giant"))


def _mesh(name: str, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _prim(kind: str, name: str, loc, size: float):
    if kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=size / 2, location=loc, segments=24, ring_count=12)
    elif kind == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(radius=size * 0.18, depth=size, location=loc, vertices=16)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(radius1=size * 0.3, depth=size, location=loc, vertices=16)
    elif kind == "flat":
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        bpy.context.active_object.scale = (size * 0.25, 0.02, size)
    else:
        bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _text(name: str, body: str, size: float, hex_color: str, parent, loc, align: str = "LEFT"):
    cu = bpy.data.curves.new(name, type="FONT")
    cu.body = body
    cu.size = size
    cu.align_x = align
    cu.align_y = "TOP"
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    _color(ob, hex_color)
    return ob


def _wrap(text: str, width: int, lines: int) -> str:
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) > width:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: max(0, width - 1)].rstrip() + "…"
    return "\n".join(out)


class Frame:
    """Maps frame fractions (u from left, v from top) to camera-local coordinates at depth z0."""

    def __init__(self, cam, width: int, height: int, z0: float = 0.02):
        self.cam, self.w, self.h, self.z0 = cam, width, height, z0

    def size(self) -> tuple[float, float, float]:
        larger = self.z0 * self.cam.data.sensor_width / self.cam.data.lens
        if self.h >= self.w:
            return larger * self.w / self.h, larger, larger
        return larger, larger * self.h / self.w, larger

    def at(self, u: float, v: float) -> tuple[float, float, float]:
        fw, fh, larger = self.size()
        return ((u - 0.5) * fw + self.cam.data.shift_x * larger, (0.5 - v) * fh + self.cam.data.shift_y * larger, -self.z0)


def _palette_hex(scene: dict, *roles: str) -> str | None:
    for item in scene.get("palette", []):
        role = item.get("role", "").lower()
        if any(r in role for r in roles):
            return item["hex"]
    return None


def _setup_render(width: int, height: int, pct: int) -> None:
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = width, height
    sc.render.resolution_percentage = pct
    sc.render.fps, sc.render.fps_base = 30, 1.0
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "OBJECT"
    sh.show_shadows = True
    sh.shadow_intensity = 0.35
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    sc.display.light_direction = (-0.45, -0.35, 0.82)
    sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"


def _world(hex_color: str) -> None:
    world = bpy.data.worlds.new("blocking_world")
    world.color = _lin(hex_color)
    bpy.context.scene.world = world


def _figure(ref: str, x: float, hex_color: str) -> dict:
    parts, arms = [], {}
    bpy.ops.mesh.primitive_cylinder_add(radius=0.15, depth=0.8, location=(x, 0, 0.4), vertices=16)
    parts.append(bpy.context.active_object)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.2, depth=0.62, location=(x, 0, 1.1), vertices=16)
    parts.append(bpy.context.active_object)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.135, location=(x, 0, 1.6), segments=24, ring_count=12)
    head = bpy.context.active_object
    parts.append(head)
    for side in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.055, depth=ARM_LEN, location=(x + side * 0.27, 0, 1.08), vertices=12)
        arms[side] = bpy.context.active_object
        parts.append(arms[side])
    for i, ob in enumerate(parts):
        ob.name = f"blk__char__{ref}_{i}"
        _color(ob, hex_color)
    fig = {"ref": ref, "x": x, "height": CHAR_H, "parts": parts, "head": head, "arms": arms}
    _pose_arms(fig, "down")
    return fig


ARM_LEN = 0.62
ARM_POSES = {  # arm direction from the shoulder (side = -1 screen left / the figure's right hand)
    "down": lambda side: Vector((side * 0.06, 0.0, -1.0)),
    "raised": lambda side: Vector((side * 0.1, -0.97, 0.22)),   # holding things out at shoulder height
    "open": lambda side: Vector((side * 0.14, -0.9, -0.28)),     # hands open in front, letting go
}


def _pose_arms(fig: dict, pose: str) -> dict:
    """Point both arms; returns hand positions keyed by side."""
    hands = {}
    for side, arm in fig["arms"].items():
        shoulder = Vector((fig["x"] + side * 0.27, 0.0, 1.39))
        d = ARM_POSES[pose](side).normalized()
        arm.location = shoulder + d * (ARM_LEN / 2)
        arm.rotation_euler = Vector((0, 0, 1)).rotation_difference(d).to_euler()
        hands[side] = shoulder + d * ARM_LEN
    fig["hands"] = hands
    return hands


def _object_kind(obj: dict) -> str:
    text = f"{obj['name']} {obj.get('description', '')}"
    for words, kind in ((FLAT_WORDS, "flat"), (CONE_WORDS, "cone"), (CYL_WORDS, "cyl"), (SPHERE_WORDS, "sphere")):
        if _has(obj["name"], words):
            return kind
    for words, kind in ((FLAT_WORDS, "flat"), (CONE_WORDS, "cone"), (CYL_WORDS, "cyl"), (SPHERE_WORDS, "sphere")):
        if _has(text, words):
            return kind
    return "cube"


def _build_scene(scene: dict) -> dict:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    env = f"{scene['environment'].get('ref', '')} {scene['environment'].get('description', '')} {scene['environment'].get('time_of_day', '')}"
    space = _has(env, SPACE_WORDS)
    sky = HOUSE["Graphite"] if space else (_palette_hex(scene, "sky") or "#C9D6DC")
    _world(sky)
    ground = None
    if not _has(env, NO_GROUND):
        ground_hex = next((c for words, c in GROUND_COLORS if _has(env, words)), "#A39E94")
        ground = _mesh("blk__env__ground", [(-80, -80, 0), (80, -80, 0), (80, 80, 0), (-80, 80, 0)], [(0, 1, 2, 3)])
        _color(ground, ground_hex)
    chars = []
    n = len(scene["characters"])
    for i, ch in enumerate(scene["characters"]):
        x = (i - (n - 1) / 2) * 1.3
        # a palette role naming the character wins; Theo wears Ember Orange; everyone else is light grey
        hex_color = _palette_hex(scene, ch["ref"].lower()) or (HOUSE["Ember Orange"] if ch["ref"].lower() == "theo" else "#D9D6CF")
        chars.append(_figure(ch["ref"], x, hex_color))
    props = []
    small_i = 0
    for obj in scene["objects"]:
        text = f"{obj['name']} {obj.get('description', '')}"
        if _is_big(obj):
            ob = _prim("sphere", f"blk__prop__{obj['name']}", (6, 70, 14), 18)
            _color(ob, "#B98E62" if _has(text, ("jupiter", "gas giant")) else "#5C8FB5")
            props.append({"name": obj["name"], "obj": ob, "size": 18, "big": True, "hand": None})
            continue
        inter = (obj.get("interaction") or "").lower()
        hand = "right" if "right" in inter else "left" if "left" in inter else None
        size = 0.42 if _object_kind(obj) != "flat" else 0.32
        ob = _prim(_object_kind(obj), f"blk__prop__{obj['name']}", (0, -0.7, size / 2), size)
        _color(ob, "#D8D2C6" if small_i % 2 == 0 else "#8F969C")
        small_i += 1
        props.append({"name": obj["name"], "obj": ob, "size": size, "big": False, "hand": hand, "slot": small_i})
    return {"chars": chars, "props": props, "ground": ground, "space": space, "labels": {}}


def _place_props(staged: dict, beat_text: str) -> None:
    t = beat_text.lower()
    high = any(w in t for w in ("raise", "lift", "holds out", "hold out", "shoulder height", "up into frame"))
    falling = any(w in t for w in ("drop", "fall", "release", "let go", "drift", "tumble"))
    landed = any(w in t for w in ("land", "hits the ground", "thud", "impact", "lie on", "rests"))
    first = staged["chars"][0] if staged["chars"] else None
    if first:
        hands = _pose_arms(first, "raised" if high and not (falling or landed) else "open" if falling or landed else "down")
    loose = 0
    for i, p in enumerate(staged["props"]):
        if p["big"]:
            continue
        ob, half = p["obj"], p["size"] / 2
        if first and p["hand"]:
            side = -1 if p["hand"] == "right" else 1  # the figure faces the camera: its right hand is screen left
            hand = hands[side]
            if landed:
                ob.location = (hand.x, hand.y, half)
            elif falling:  # on the way down: below the open hands, staggered so both read
                ob.location = (hand.x, hand.y, max(half, hand.z * (0.55 if i % 2 == 0 else 0.75)))
            else:
                ob.location = (hand.x, hand.y - 0.04, hand.z + half * 0.6)
        else:
            ob.location = ((loose - 0.5) * 0.7, -0.9, half if not falling or landed else 0.9)
            loose += 1
        lab = staged["labels"].get(p["name"])
        if lab is not None:
            lab.location = (ob.location.x, ob.location.y, ob.location.z + half + 0.1)


def _subject(staged: dict, scene: dict) -> tuple[Vector, float, str]:
    focus = (scene["camera"].get("focus_subject") or "").lower()
    for ch in staged["chars"]:
        if ch["ref"].lower() in focus:
            return Vector((ch["x"], 0, 0)), CHAR_H, "char"
    for p in staged["props"]:
        if p["name"].lower() in focus:
            return p["obj"].location.copy(), p["size"], "big" if p["big"] else "prop"
    if staged["chars"]:
        ch = staged["chars"][0]
        return Vector((ch["x"], 0, 0)), CHAR_H, "char"
    if staged["props"]:
        p = staged["props"][0]
        return p["obj"].location.copy(), p["size"], "big" if p["big"] else "prop"
    return Vector((0, 0, 1.0)), 1.0, "none"


def dist_scale_for(move: str, p: float) -> float:
    """Camera distance multiplier along a move (p = 0 first beat, 1 last beat)."""
    if move in ("push_in", "dolly"):
        return 1.45 - 0.55 * p
    if move == "pull_out":
        return 0.85 + 0.85 * p
    if move == "fly_through":
        return 2.4 - 1.8 * p
    return 1.0


def _camera_for(scene: dict, staged: dict, cam, progress: float, width: int, height: int) -> str:
    c = scene["camera"]
    size, angle, move = c["shot_size"], c["angle"], c["movement"]
    lens = float(c.get("lens_mm_hint") or 35)
    loc, subj_h, kind = _subject(staged, scene)
    ref = subj_h
    if kind == "prop":
        ref = CHAR_H if (staged["chars"] and size in ("extreme_wide", "wide", "full", "medium")) else max(subj_h * 2.5, 0.6)
    frame_h = SHOT_FRAME.get(size, 1.0) * ref
    shift_y = -0.08 if height >= width else -0.04  # subject in the upper-middle third
    if kind == "char":
        fh = frame_h * dist_scale_for(move, progress)
        if size in ("extreme_wide", "wide", "full"):
            aim_z = subj_h * 0.55
        else:  # keep 10% headroom above the head after the lens shift
            aim_z = subj_h - 0.4 * fh - shift_y * fh
        aim = Vector((loc.x, loc.y, max(aim_z, 0.2)))
    else:
        aim = loc.copy() if kind == "big" else Vector((loc.x, loc.y, max(loc.z, 0.2)))
    elev = 88.0 if size == "overhead" else ANGLE_ELEV.get(angle, 2.0)
    az = 0.0
    dist_scale = dist_scale_for(move, progress)
    p = progress
    if move == "orbit":
        az = -28 + 56 * p
    elif move == "crane":  # starts higher and comes down to the planned angle
        elev = min(elev + 28, 62) * (1 - p) + elev * p
    elif move in ("truck", "track"):
        aim.x += (p - 0.5) * frame_h * 0.6
    elif move == "pan":
        az = -12 + 24 * p
    elif move == "tilt":
        aim.z += (0.5 - p) * frame_h * 0.4
    elif move == "zoom":
        lens = lens * (0.8 + 0.5 * p)
    cam.data.lens = lens
    cam.data.sensor_width = 36
    cam.data.sensor_fit = "AUTO"
    cam.data.clip_start = 0.005
    cam.data.clip_end = 5000
    cam.data.shift_x = 0.0
    cam.data.shift_y = shift_y
    larger_ratio = 1.0 if height >= width else height / width
    dist = frame_h / larger_ratio * lens / 36 * dist_scale
    el, a = math.radians(elev), math.radians(az)
    pos = aim + Vector((math.sin(a) * math.cos(el), -math.cos(a) * math.cos(el), math.sin(el))) * dist
    if staged["ground"] is not None and pos.z < 0.12:
        pos.z = 0.12
    if size == "pov" and staged["chars"]:
        ch = staged["chars"][0]
        pos = Vector((ch["x"], -0.2, 1.62))
        ch["head"].hide_render = True
        target = next((pp["obj"].location for pp in staged["props"] if not pp["big"]), Vector((ch["x"], -3, 1.2)))
        aim = Vector(target)
    cam.location = pos
    direction = aim - pos
    if direction.length < 1e-6:
        direction = Vector((0, 1, 0))
    rot = direction.to_track_quat("-Z", "Y").to_euler()
    cam.rotation_euler = rot
    if angle == "dutch":  # roll 14 degrees around the viewing axis
        cam.rotation_euler = (cam.rotation_euler.to_quaternion() @ Quaternion((0, 0, 1), math.radians(14))).to_euler()
    return f"{size.replace('_', ' ')} · {angle.replace('_', ' ')} · {move.replace('_', ' ')} · {lens:.0f} mm", frame_h * dist_scale


def _overlay(cam, width: int, height: int) -> dict:
    fr = Frame(cam, width, height)
    fw, fh, _ = fr.size()
    objs = {}
    # bottom 20% band: Graphite, holds the labels (platform UI zone stays clear of action anyway)
    band_top, band_bot = fr.at(0, 0.80), fr.at(1, 1.0)
    z = -fr.z0 * 1.001
    band = _mesh("blk__ui__band", [(band_top[0], band_bot[1], z), (band_bot[0], band_bot[1], z),
                                    (band_bot[0], band_top[1], z), (band_top[0], band_top[1], z)], [(0, 1, 2, 3)])
    band.parent = cam
    _color(band, HOUSE["Graphite"])
    objs["band"] = band
    for name, v in (("cap_top", 0.62), ("cap_bot", 0.70)):
        a, b = fr.at(0.03, v), fr.at(0.97, v)
        t = fh * 0.0018
        line = _mesh(f"blk__ui__{name}", [(a[0], a[1] - t, z), (b[0], b[1] - t, z), (b[0], b[1] + t, z), (a[0], a[1] + t, z)], [(0, 1, 2, 3)])
        line.parent = cam
        _color(line, HOUSE["Deep Teal"])
    _text("blk__ui__caplabel", "caption band", fh * 0.016, HOUSE["Deep Teal"], cam, fr.at(0.97, 0.625), align="RIGHT")
    objs["head"] = _text("blk__ui__head", "", fh * 0.030, HOUSE["Signal Yellow"], cam, fr.at(0.04, 0.815))
    objs["action"] = _text("blk__ui__action", "", fh * 0.024, HOUSE["Bone"], cam, fr.at(0.04, 0.858))
    objs["camera"] = _text("blk__ui__camera", "", fh * 0.019, "#9FB7BA", cam, fr.at(0.04, 0.955))
    objs["mark"] = _text("blk__ui__mark", "BLOCKING · not final art", fh * 0.017, "#8C8F94", cam, fr.at(0.04, 0.02))
    objs["chars_per_line"] = int(0.92 * fw / (fh * 0.024 * 0.56))
    return objs


def _subject_labels(staged: dict, cam, frame_h: float) -> None:
    size = min(max(frame_h * 0.03, 0.035), 0.6)  # about 3% of the frame height
    for ch in staged["chars"]:
        lab = _text(f"blk__lbl__{ch['ref']}", ch["ref"], size, HOUSE["Bone"] if staged["space"] else HOUSE["Graphite"],
                    None, (ch["x"], 0, 1.8 + size * 0.4), align="CENTER")
        con = lab.constraints.new("TRACK_TO")
        con.target, con.track_axis, con.up_axis = cam, "TRACK_Z", "UP_Y"
    for p in staged["props"]:
        if p["big"]:
            continue
        loc = p["obj"].location
        lab = _text(f"blk__lbl__{p['name']}", p["name"], size * 0.7, HOUSE["Bone"] if staged["space"] else HOUSE["Graphite"],
                    None, (loc.x, loc.y, loc.z + p["size"] * 0.5 + 0.1), align="CENTER")
        staged["labels"][p["name"]] = lab
        con = lab.constraints.new("TRACK_TO")
        con.target, con.track_axis, con.up_axis = cam, "TRACK_Z", "UP_Y"


def blender_main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:]
    job = json.loads(Path(argv[argv.index("--job") + 1]).read_text(encoding="utf-8"))
    width, height, pct = job["width"], job["height"], job["percentage"]
    beats_dir = Path(job["beats_dir"])
    for scene in job["scenes"]:
        staged = _build_scene(scene)
        _setup_render(width, height, pct)
        cam_data = bpy.data.cameras.new("blk_cam")
        cam = bpy.data.objects.new("blk__cam__main", cam_data)
        bpy.context.scene.collection.objects.link(cam)
        bpy.context.scene.camera = cam
        n = len(scene["beats"])
        first_label = None
        for i, beat in enumerate(scene["beats"]):
            progress = i / (n - 1) if n > 1 else 0.0
            _place_props(staged, beat["action"])
            cam_text, frame_h = _camera_for(scene, staged, cam, progress, width, height)
            if first_label is None:
                overlay = _overlay(cam, width, height)
                _subject_labels(staged, cam, frame_h)
                _place_props(staged, beat["action"])  # place prop labels now that they exist
                first_label = overlay
            else:
                overlay = first_label
                # lens can change per beat (zoom): rebuild the overlay so it keeps filling the frame
                if scene["camera"]["movement"] == "zoom":
                    for ob in [o for o in bpy.data.objects if o.name.startswith("blk__ui__")]:
                        bpy.data.objects.remove(ob, do_unlink=True)
                    overlay = first_label = _overlay(cam, width, height)
            t = ""
            if beat.get("est_start_s") is not None and beat.get("est_end_s") is not None:
                t = f" · {beat['est_start_s']:.1f}–{beat['est_end_s']:.1f} s"
            overlay["head"].data.body = f"{beat['id']}{t} · {scene['title']}"[:60]
            overlay["action"].data.body = _wrap(beat["action"], overlay["chars_per_line"], 3)
            focus = scene["camera"].get("focus_subject")
            overlay["camera"].data.body = (cam_text + (f" · focus: {focus}" if focus else ""))[:90]
            out = beats_dir / f"{beat['id']}.png"
            bpy.context.scene.render.filepath = str(out)
            bpy.ops.render.render(write_still=True)
            print(f"BLOCKING_BEAT {beat['id']} {out}", flush=True)


if __name__ == "__main__":
    if IN_BLENDER:
        blender_main()
    else:
        sys.exit(driver_main())
