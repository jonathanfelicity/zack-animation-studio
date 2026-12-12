"""Small procedural prop library. Every prop is one mesh object (ghost trails link its mesh).

Prop frame: the origin is the grip point and the long axis runs along local +X, so a held
prop points away from the hand (the right hand adds 180 deg of yaw). Custom properties:
- studio_prop: library name
- studio_settle_deg: rotation (local Euler, degrees) added when the prop lands and tips over
  onto its side; fall recipes use it to finish lying flat on the ground.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise as mnoise

from ..lib.common import add_box, add_capsule, add_ellipsoid, lathe, new_object, principled, tag_faces


def _finish(name: str, bm: bmesh.types.BMesh, coll, mats: list, prop: str, settle=(90.0, 0.0, 0.0)) -> bpy.types.Object:
    me = bpy.data.meshes.new(f"{name}_mesh")
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    obj = new_object(name, me, coll)
    for m in mats:
        me.materials.append(m)
    obj["studio_prop"] = prop
    obj["studio_settle_deg"] = list(settle)
    return obj


def _smooth(faces, flag=True):
    for f in faces:
        f.smooth = flag
    return faces


def hammer(name: str, coll, seed: int = 0) -> bpy.types.Object:
    """Steel claw hammer with a wooden handle, no branding. Head axis vertical (face down)."""
    wood = principled("mat__hammer_handle", "#A8764A", roughness=0.55, sheen=0.1)
    steel = principled("mat__hammer_steel", "#9BA1A8", roughness=0.32, metallic=1.0)
    bm = bmesh.new()
    tag_faces(_smooth(add_capsule(bm, (-0.07, 0, 0), (0.235, 0, 0), 0.0155, 0.0128, 16, 3, (1.0, 0.78))), 0)
    tag_faces(_smooth(add_capsule(bm, (-0.075, 0, 0), (-0.045, 0, 0), 0.0172, 0.016, 16, 3, (1.0, 0.8))), 0)
    hx = 0.252
    tag_faces(add_box(bm, (hx, 0, 0.0), (0.034, 0.028, 0.05), 0.004), 1)          # eye block around the handle
    tag_faces(_smooth(add_capsule(bm, (hx, 0, -0.012), (hx, 0, -0.062), 0.0145, 0.0165, 18, 2)), 1)  # neck + face
    tag_faces(_smooth(lathe(bm, [(-0.068, 0.0), (-0.066, 0.0172), (-0.058, 0.0175)], 18,
                            Matrix.Translation((hx, 0, 0)))), 1)
    for sy in (-0.0062, 0.0062):                                                   # split claw curving back
        prev = None
        for i in range(7):
            a = math.radians(5 + 13 * i)
            p = Vector((hx - 0.055 * (1 - math.cos(a)) * 1.25, sy, 0.022 + 0.055 * math.sin(a)))
            if prev is not None:
                d = p - prev
                rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
                w = 0.016 - 0.0015 * i
                tag_faces(add_box(bm, (prev + p) / 2, (w, 0.0085, d.length * 1.15), 0.0, rot), 1)
            prev = p
    return _finish(name, bm, coll, [wood, steel], "hammer")


def feather(name: str, coll, seed: int = 0) -> bpy.types.Object:
    """Large white-grey flight feather: quill + rachis + asymmetric vane in the XZ plane."""
    rng = random.Random(seed or 7)
    vane = principled("mat__feather_vane", "#F2EDE4", roughness=0.7, sheen=0.6, subsurface=0.25)
    tip = principled("mat__feather_tip", "#B9B4AC", roughness=0.7, sheen=0.5, subsurface=0.2)
    shaft = principled("mat__feather_shaft", "#FBF8F2", roughness=0.4, subsurface=0.3)
    bm = bmesh.new()
    length, x0 = 0.30, 0.055
    curve = lambda x: 0.012 * ((x - x0) / (length - x0)) ** 2 if x > x0 else 0.0  # noqa: E731
    tag_faces(_smooth(add_capsule(bm, (-0.008, 0, 0), (length, 0, curve(length)), 0.0032, 0.0008, 10, 2)), 2)
    cols, rows = 30, 5
    # a few soft splits in the vane (two columns wide, shallow) so it reads as a feather, not a leaf
    notches = {}
    for _ in range(3):
        i, depth = rng.randrange(5, cols - 4), rng.uniform(0.72, 0.85)
        notches[i] = min(notches.get(i, 1.0), depth)
        notches[i + 1] = min(notches.get(i + 1, 1.0), (1 + depth) / 2)
    for side, wmax in ((1, 0.024), (-1, 0.036)):
        grid = []
        for i in range(cols + 1):
            u = i / cols
            x = x0 + (length - x0) * u
            w = wmax * math.sin(math.pi * min(1.0, u ** 0.75 * 1.02)) ** 0.8 * (1 - 0.15 * u)
            w *= notches.get(i, 1.0)
            row = []
            for j in range(rows + 1):
                v = j / rows
                z = curve(x) + side * (0.002 + w * v) - 0.006 * v * v * u
                y = 0.0035 * v * v + 0.0008 * mnoise.noise(Vector((x * 40, v * 6, side)))
                row.append(bm.verts.new((x, y, z)))
            grid.append(row)
        for i in range(cols):
            for j in range(rows):
                f = bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
                f.material_index = 1 if i > cols * 0.72 else 0
                f.smooth = True
    return _finish(name, bm, coll, [vane, tip, shaft], "feather")


def rock(name: str, coll, seed: int = 0) -> bpy.types.Object:
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.12)
    off = Vector((rng.random() * 50, rng.random() * 50, rng.random() * 50))
    for v in bm.verts:
        v.co *= 1 + 0.3 * mnoise.noise(v.co * 9 + off)
        v.co.z = max(v.co.z * 0.7, -0.03)
    _smooth(bm.faces)
    return _finish(name, bm, coll, [principled("mat__prop_rock", "#6E6C68", roughness=0.92)], "rock", (0, 0, 0))


def meter_post(name: str, coll, seed: int = 0) -> bpy.types.Object:
    """Scale reference: 1 m post in alternating 10 cm Bone / Graphite bands on a base disc."""
    bone = principled("mat__scale_bone", "#F2EDE4", roughness=0.6)
    graphite = principled("mat__scale_graphite", "#1E2126", roughness=0.6)
    bm = bmesh.new()
    for k in range(10):
        faces = lathe(bm, [(k * 0.1, 0.018), ((k + 1) * 0.1, 0.018)], 16)
        tag_faces(faces, k % 2)
    tag_faces(lathe(bm, [(0.0, 0.0), (0.0, 0.08), (0.012, 0.08), (0.012, 0.0)], 24), 1)
    tag_faces(lathe(bm, [(1.0, 0.0001), (1.0, 0.018)], 16), 0)
    return _finish(name, bm, coll, [bone, graphite], "meter_post", (0, 0, 0))


def scale_figure(name: str, coll, seed: int = 0) -> bpy.types.Object:
    """Scale reference: 1.78 m faceless Graphite mannequin (reads as 'a person' in a wide shot)."""
    mat = principled("mat__scale_figure", "#2B2F36", roughness=0.7)
    bm = bmesh.new()
    add_ellipsoid(bm, (0, 0, 1.64), (0.095, 0.105, 0.125), 20, 12)
    add_capsule(bm, (0, 0, 0.9), (0, 0, 1.45), 0.17, 0.2, 20, 3, (1.0, 0.62))
    for sx in (1, -1):
        add_capsule(bm, (sx * 0.2, 0, 1.4), (sx * 0.24, 0, 0.8), 0.05, 0.04, 12, 3)
        add_capsule(bm, (sx * 0.1, 0, 0.92), (sx * 0.1, 0, 0.05), 0.075, 0.05, 12, 3)
    _smooth(bm.faces)
    return _finish(name, bm, coll, [mat], "scale_figure", (0, 0, 0))


REGISTRY = {
    "hammer": hammer,
    "feather": feather,
    "rock": rock,
    "meter_post": meter_post,
    "scale_figure": scale_figure,
}
ALIASES = {"claw_hammer": "hammer", "geology_hammer": "hammer", "boulder": "rock", "stone": "rock",
           "ruler": "meter_post", "scale_post": "meter_post", "person_silhouette": "scale_figure"}


def resolve_recipe(name: str) -> str | None:
    key = name.lower().replace("-", "_").replace(" ", "_")
    if key in REGISTRY:
        return key
    if key in ALIASES:
        return ALIASES[key]
    return None
