"""Lighting presets (lighting-rendering/references/lighting-recipes.md) and the plain-language
direction parser used by plans/lighting.json.

A light's placement is relative to the scene's subject (main character aim point, else the
first storyboard object, else the origin) and the first shot's camera:
  around: degrees from the camera axis toward camera left/right (default per role)
  up:     elevation in degrees; "low" = 10
  "behind" = from the far side (around 150 unless given); "opposite the sun/key" = other side
  "from the <name> side" = toward that scene object (e.g. Earth for earthshine)
  "N m" = distance (SUN lights ignore distance)
Explicit location / rotation_deg in the plan win over the text.
"""
from __future__ import annotations

import math
import re

from mathutils import Euler, Vector

ROLE_DEFAULTS = {
    "key": {"around": 45, "up": 35, "side": "left", "dist": 4.0},
    "fill": {"around": 40, "up": 10, "side": "right", "dist": 3.5},
    "rim": {"around": 150, "up": 30, "side": "opposite", "dist": 2.5},
    "kick": {"around": 120, "up": 15, "side": "right", "dist": 3.0},
    "sun": {"around": 70, "up": 15, "side": "right", "dist": 10.0},
    "bounce": {"around": 0, "up": -30, "side": "left", "dist": 3.0},
    "accent": {"around": 90, "up": 20, "side": "left", "dist": 2.5},
    "practical": {"around": 60, "up": 5, "side": "left", "dist": 1.5},
}

PRESETS: dict[str, list[dict]] = {
    "house_three_point": [
        {"role": "key", "type": "AREA", "energy": 400, "color": "#FFE2C4", "size": 2.0},
        {"role": "fill", "type": "AREA", "energy": 120, "color": "#9FCFD4", "size": 2.0},
        {"role": "rim", "type": "AREA", "energy": 300, "color": "#FFF3E6", "size": 1.0},
    ],
    "space_hard_sun": [
        {"role": "sun", "type": "SUN", "energy": 7, "color": "#FFF6EA", "angle_deg": 0.53},
        {"role": "fill", "type": "AREA", "energy": 20, "color": "#9FCFD4", "size": 6.0},
    ],
    "planet_atmosphere": [
        {"role": "sun", "type": "SUN", "energy": 5, "color": "#FFE9D2", "angle_deg": 1.0},
        {"role": "fill", "type": "AREA", "energy": 60, "color": "#8FC2E8", "size": 8.0},
    ],
    "interior_soft": [
        {"role": "key", "type": "AREA", "energy": 250, "color": "#FFE6CC", "size": 3.0},
        {"role": "fill", "type": "AREA", "energy": 100, "color": "#E8EEF2", "size": 3.0},
    ],
    "night_exterior": [
        {"role": "key", "type": "SUN", "energy": 0.6, "color": "#9DB8E8", "angle_deg": 1.0},
        {"role": "practical", "type": "POINT", "energy": 80, "color": "#FFB46B"},
    ],
    "underwater": [
        {"role": "sun", "type": "SUN", "energy": 2.5, "color": "#7FD6E0", "angle_deg": 3.0},
        {"role": "fill", "type": "AREA", "energy": 80, "color": "#0F6E78", "size": 6.0},
    ],
    "body_interior_glow": [
        {"role": "key", "type": "POINT", "energy": 120, "color": "#E8735A"},
        {"role": "rim", "type": "AREA", "energy": 150, "color": "#FFC83D", "size": 1.5},
    ],
    "studio_void": [
        {"role": "key", "type": "AREA", "energy": 350, "color": "#FFF3E6", "size": 3.0},
        {"role": "fill", "type": "AREA", "energy": 120, "color": "#E8EEF2", "size": 3.0},
        {"role": "rim", "type": "AREA", "energy": 250, "color": "#FFF3E6", "size": 1.0},
    ],
    "dramatic_silhouette": [
        {"role": "rim", "type": "AREA", "energy": 600, "color": "#FFC83D", "size": 2.0},
        {"role": "fill", "type": "AREA", "energy": 15, "color": "#0F6E78", "size": 4.0},
    ],
}


def merged_rig(preset: str, plan_lights: list[dict]) -> list[dict]:
    """Preset lights, with plan lights overriding by role (first plan light per role) or added."""
    rig = [dict(l) for l in PRESETS[preset]]
    for pl in plan_lights:
        for base in rig:
            if base["role"] == pl["role"] and not base.get("_overridden"):
                base.update(pl)
                base["_overridden"] = True
                break
        else:
            rig.append(dict(pl, _overridden=True))
    return rig


def parse_direction(text: str | None, role: str) -> dict:
    d = dict(ROLE_DEFAULTS.get(role, ROLE_DEFAULTS["key"]))
    d["toward"] = None
    t = (text or "").lower()
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*°?\s*(?:deg\w*\s*)?around", t)
    if m:
        d["around"] = float(m.group(1))
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*°?\s*(?:deg\w*\s*)?up", t)
    if m:
        d["up"] = float(m.group(1))
    elif re.search(r"\blow\b", t):
        d["up"] = 10.0
    elif re.search(r"\bhigh\b|\boverhead\b", t):
        d["up"] = 60.0
    if "behind" in t and not re.search(r"around", t):
        d["around"] = 150.0
    if re.search(r"camera left|\bleft\b", t):
        d["side"] = "left"
    elif re.search(r"camera right|\bright\b", t):
        d["side"] = "right"
    if re.search(r"opposite the (sun|key)", t):
        d["side"] = "opposite"
    m = re.search(r"(\d+(?:\.\d+)?)\s*m\b", t)
    if m:
        d["dist"] = float(m.group(1))
    m = re.search(r"from the ([a-z0-9_\- ]+?) side", t)
    if m and m.group(1).strip() not in ("left", "right", "camera"):
        d["toward"] = m.group(1).strip().replace(" ", "_")
    return d


def light_direction(d: dict, subject: Vector, camera: Vector, key_side: str | None) -> Vector:
    """Unit vector from the subject toward the light."""
    front = camera - subject
    front.z = 0
    if front.length < 1e-6:
        front = Vector((0, -1, 0))
    front.normalize()
    cam_left = front.cross(Vector((0, 0, 1)))  # (subject -> camera) x up = camera left
    side = d["side"]
    if side == "opposite":
        side = "right" if key_side == "left" else "left"
    side_vec = cam_left if side == "left" else -cam_left
    az = math.radians(d["around"])
    horiz = front * math.cos(az) + side_vec * math.sin(az)
    el = math.radians(d["up"])
    return (horiz * math.cos(el) + Vector((0, 0, 1)) * math.sin(el)).normalized()


def parse_animated(text: str | None) -> dict | None:
    """'... from 15 W to 25 W ... (0.25 s -> 6.25 s)' -> {role?, e0, e1, t0, t1}."""
    if not text:
        return None
    t = text.lower()
    m = re.search(r"from\s+(\d+(?:\.\d+)?)\s*w\s+to\s+(\d+(?:\.\d+)?)\s*w", t)
    n = re.search(r"\(?\s*(\d+(?:\.\d+)?)\s*s\s*(?:→|->|to|–|-)\s*(\d+(?:\.\d+)?)\s*s", t)
    if not m or not n:
        return None
    role = next((r for r in ("key", "fill", "rim", "kick", "sun", "bounce", "accent", "practical") if r in t), None)
    return {"role": role, "e0": float(m.group(1)), "e1": float(m.group(2)), "t0": float(n.group(1)),
            "t1": float(n.group(2))}


def euler_for(direction_to_light: Vector) -> Euler:
    """Rotation that points a light's -Z axis from the light toward the subject."""
    return (-direction_to_light).to_track_quat("-Z", "Y").to_euler()
