"""Shape-key face: brows, upper/lower lids and mouth in one mesh on the head bone.

Every expression is a parameter set; the mesh topology is fixed, so each shape key is the
same vertex list evaluated with different parameters (relative keys, additive). Features
sit on a head surface described by ellipsoids (frontmost wins), so they stay glued to the
face as they move.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import bpy
from mathutils import Vector

from ..lib.common import new_object, parent_to_bone

NEUTRAL = {
    "brow_L": (0.0, 0.0), "brow_R": (0.0, 0.0),          # (raise m, outer-end tilt m)
    "lid_L": 58.0, "lid_R": 58.0,                         # upper-lid edge, degrees from the top
    "low_L": 126.0, "low_R": 126.0,                       # lower-lid edge, degrees from the top
    "mouth": (0.023, 0.0025, 0.004, 0.002, 0.0, 0.001),  # half width, upper, lower, smile, shift x, asym
}
# expression -> parameter overrides (all values are absolute, the delta to NEUTRAL is the key)
EXPRESSIONS = {
    "curious": {"brow_L": (0.012, 0.004), "brow_R": (-0.002, 0.0), "lid_L": 46.0,
                "mouth": (0.02, 0.0025, 0.005, 0.004, 0.004, 0.003)},
    "surprise": {"brow_L": (0.014, 0.0), "brow_R": (0.014, 0.0), "lid_L": 34.0, "lid_R": 34.0,
                 "mouth": (0.014, 0.011, 0.017, -0.002, 0.0, 0.0)},
    "smile": {"brow_L": (0.003, 0.0), "brow_R": (0.003, 0.0), "low_L": 118.0, "low_R": 118.0,
              "mouth": (0.03, 0.002, 0.009, 0.012, 0.0, 0.004)},
    "grin": {"brow_L": (0.005, 0.0), "brow_R": (0.005, 0.0), "low_L": 114.0, "low_R": 114.0,
             "mouth": (0.033, 0.005, 0.014, 0.013, 0.0, 0.004)},
    "awe": {"brow_L": (0.010, -0.004), "brow_R": (0.010, -0.004), "lid_L": 40.0, "lid_R": 40.0,
            "mouth": (0.018, 0.007, 0.014, 0.0, 0.0, 0.0)},
    "fear": {"brow_L": (0.012, -0.006), "brow_R": (0.012, -0.006), "lid_L": 34.0, "lid_R": 34.0,
             "mouth": (0.026, 0.004, 0.01, -0.006, 0.0, 0.0)},
    "wince": {"brow_L": (-0.006, 0.004), "brow_R": (-0.006, 0.004), "lid_L": 85.0, "lid_R": 85.0,
              "low_L": 112.0, "low_R": 112.0, "mouth": (0.028, 0.003, 0.003, -0.004, 0.0, 0.0)},
    "thinking": {"brow_L": (-0.003, 0.0), "brow_R": (0.006, 0.0), "mouth": (0.016, 0.0025, 0.004, 0.0, 0.006, -0.002)},
    "skeptical": {"brow_L": (0.010, 0.003), "brow_R": (-0.006, -0.002), "lid_R": 62.0,
                  "mouth": (0.02, 0.0025, 0.004, -0.004, -0.006, -0.004)},
    "blink_L": {"lid_L": 118.0}, "blink_R": {"lid_R": 118.0},
    "brow_up_L": {"brow_L": (0.012, 0.0)}, "brow_up_R": {"brow_R": (0.012, 0.0)},
    "brow_down_L": {"brow_L": (-0.006, -0.004)}, "brow_down_R": {"brow_R": (-0.006, -0.004)},
    "eyes_wide": {"lid_L": 36.0, "lid_R": 36.0},
    "jaw_open": {"mouth": (0.02, 0.006, 0.02, 0.0, 0.0, 0.0)},
}


@dataclass
class FaceLayout:
    """Where the features sit (metres, rest pose, character facing -Y)."""
    ellipsoids: list[tuple[tuple[float, float, float], tuple[float, float, float]]]
    eye_centres: dict[str, tuple[float, float, float]]
    eye_radius: float
    brow_z: float
    mouth_z: float
    surface_y: Callable[[float, float], float] | None = None  # exact head surface, if the head is not plain ellipsoids

    def front_y(self, x: float, z: float) -> float:
        if self.surface_y is not None:
            return self.surface_y(x, z)
        best = None
        for (cx, cy, cz), (rx, ry, rz) in self.ellipsoids:
            k = 1.0 - ((x - cx) / rx) ** 2 - ((z - cz) / rz) ** 2
            if k <= 0:
                continue
            y = cy - ry * math.sqrt(k)
            best = y if best is None else min(best, y)
        return best if best is not None else -0.09


def _brow(layout: FaceLayout, side: float, raise_m: float, tilt: float, out: list[Vector]) -> None:
    cols = 7
    for i in range(cols):
        u = i / (cols - 1)
        x = side * (0.013 + 0.046 * u)
        z = layout.brow_z + 0.006 * math.sin(math.pi * u) - 0.002 * u + raise_m * (0.8 + 0.2 * u) + tilt * u
        thick = 0.0105 - 0.004 * u
        for dz in (-thick / 2, thick / 2):
            for dy in (0.0015, -0.0045):
                out.append(Vector((x, layout.front_y(x, z + dz) + dy, z + dz)))


def _lid(layout: FaceLayout, side: str, theta0: float, theta1: float, out: list[Vector]) -> None:
    c = Vector(layout.eye_centres[side])
    r = layout.eye_radius * 1.1
    rows, cols = 6, 10
    for i in range(rows + 1):
        th = math.radians(theta0 + (theta1 - theta0) * i / rows)
        for j in range(cols + 1):
            ph = math.pi + math.pi * j / cols          # front half (y < 0)
            out.append(c + Vector((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph) * 1.05,
                                   r * math.cos(th))))


def _mouth(layout: FaceLayout, params, out: list[Vector]) -> None:
    a, b_up, b_lo, smile, shift, asym = params
    cz = layout.mouth_z
    n = 20
    out.append(Vector((shift, layout.front_y(shift, cz) - 0.0035, cz)))
    for i in range(n):
        ph = 2 * math.pi * i / n
        x = shift + a * math.cos(ph)
        b = b_up if math.sin(ph) >= 0 else b_lo
        u = (x - shift) / a
        z = cz + b * math.sin(ph) + smile * u * u + asym * u
        out.append(Vector((x, layout.front_y(x, z) - 0.0035, z)))


def positions(layout: FaceLayout, p: dict) -> list[Vector]:
    out: list[Vector] = []
    _brow(layout, 1.0, *p["brow_L"], out)
    _brow(layout, -1.0, *p["brow_R"], out)
    _lid(layout, "L", 0.0, p["lid_L"], out)
    _lid(layout, "R", 0.0, p["lid_R"], out)
    _lid(layout, "L", p["low_L"], 180.0, out)
    _lid(layout, "R", p["low_R"], 180.0, out)
    _mouth(layout, p["mouth"], out)
    return out


def _faces(n_brow_cols=7, rows=6, cols=10, mouth_n=20):
    faces, mat = [], []
    base = 0
    for _ in range(2):  # brows: 4 verts per column (bottom/top x out/in)
        for i in range(n_brow_cols - 1):
            a, b = base + 4 * i, base + 4 * (i + 1)
            # quads: front, top, back, bottom
            for q in ((a + 0, b + 0, b + 2, a + 2), (a + 2, b + 2, b + 3, a + 3),
                      (a + 3, b + 3, b + 1, a + 1), (a + 1, b + 1, b + 0, a + 0)):
                faces.append(q)
                mat.append(0)
        faces.append((base + 0, base + 2, base + 3, base + 1))
        mat.append(0)
        e = base + 4 * (n_brow_cols - 1)
        faces.append((e + 0, e + 1, e + 3, e + 2))
        mat.append(0)
        base += 4 * n_brow_cols
    for _ in range(4):  # lids
        w = cols + 1
        for i in range(rows):
            for j in range(cols):
                faces.append((base + i * w + j, base + i * w + j + 1, base + (i + 1) * w + j + 1, base + (i + 1) * w + j))
                mat.append(1)
        base += (rows + 1) * w
    centre = base
    for i in range(mouth_n):
        faces.append((centre, centre + 1 + i, centre + 1 + (i + 1) % mouth_n))
        mat.append(2)
    return faces, mat


def build_face(ctx, rig, layout: FaceLayout, mats: dict[str, bpy.types.Material],
               expressions: list[str] | None = None) -> bpy.types.Object:
    """mats: 'brow', 'lid' (skin), 'mouth'. Returns the face object with its shape keys."""
    s = rig.scale
    basis = [v * s for v in positions(layout, NEUTRAL)]
    faces, mat_idx = _faces()
    me = bpy.data.meshes.new(f"{rig.armature.name}_face_mesh")
    me.from_pydata([tuple(v) for v in basis], [], faces)
    me.update()
    for poly, mi in zip(me.polygons, mat_idx):
        poly.material_index = mi
        poly.use_smooth = mi == 1
    for key in ("brow", "lid", "mouth"):
        me.materials.append(mats[key])
    obj = new_object(f"{rig.armature.name}_face", me, ctx.colls["CHAR"])
    obj.shape_key_add(name="Basis", from_mix=False)
    names = expressions or list(EXPRESSIONS)
    for name in names:
        p = dict(NEUTRAL)
        p.update(EXPRESSIONS[name])
        kb = obj.shape_key_add(name=name, from_mix=False)
        kb.value = 0.0  # new keys start at 1.0 in Blender 5.2
        for i, v in enumerate(positions(layout, p)):
            kb.data[i].co = v * s
    parent_to_bone(obj, rig.armature, "head")
    rig.face = obj
    rig.shape_keys = names
    rig.parts.append(obj)
    return obj
