"""Hair as one sculpted mass grown from the scalp (house look: readable silhouette, no strands or cards).

The scalp faces of the body mesh (MPFB 'scalp' group, grown by a few rings so the hairline reaches the
forehead and temples) are copied and pushed out along their normals: a base thickness everywhere, more
on top, and an optional sweep that lifts the front of the top and pushes it towards one side (Theo:
up and to his left). Solidify closes the shell, subdivision smooths it, and the mass is parented to the
head deform bone so it follows the head rigidly.
"""
from __future__ import annotations

import bmesh
import bpy
import numpy as np
from mathutils import Vector

SIDE = {"left": 1.0, "right": -1.0, "none": 0.0}  # character left = +X


def grow_mass(body, rig, head_bone: str, spec: dict, name: str) -> bpy.types.Object:
    me = body.data
    vg = body.vertex_groups.get("scalp")
    if vg is None:
        raise RuntimeError("body mesh has no 'scalp' vertex group")
    gi = vg.index
    scalp = {v.index for v in me.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)}

    bm = bmesh.new()
    bm.from_mesh(me)
    for kb_layer in list(bm.verts.layers.shape):
        bm.verts.layers.shape.remove(kb_layer)
    bm.verts.ensure_lookup_table()
    keep = {f for f in bm.faces if all(v.index in scalp for v in f.verts)}
    zline = _hairline_z(bm, scalp, spec)
    for _ in range(int(spec.get("grow_rings", 2))):
        ring = {f2 for f in keep for v in f.verts for f2 in v.link_faces}
        keep |= {f for f in ring if f.calc_center_median().z > zline}
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in keep], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.normal_update()

    bm.verts.ensure_lookup_table()
    co = np.array([v.co[:] for v in bm.verts], np.float32)
    nrm = np.array([v.normal[:] for v in bm.verts], np.float32)
    ring = _rings_from_edge(bm, int(spec.get("taper_rings", 3)))
    taper = 0.15 + 0.85 * _smooth(ring / max(int(spec.get("taper_rings", 3)), 1))
    zlo, zhi = float(co[:, 2].min()), float(co[:, 2].max())
    ylo, yhi = float(co[:, 1].min()), float(co[:, 1].max())
    t_top = np.clip((co[:, 2] - zlo) / max(zhi - zlo, 1e-6), 0, 1) ** float(spec.get("top_power", 1.5))
    period = float(spec.get("ridge_period_m", 0.024))
    ridges = float(spec.get("ridge_m", 0.003)) * t_top * 0.5 * (1 + np.sin(2 * np.pi * (co[:, 0] + 0.25 * co[:, 1]) / period))
    off = (spec["thickness_m"] + spec["top_extra_m"] * t_top + ridges) * taper
    new = co + nrm * off[:, None]
    side = SIDE[spec.get("sweep", "none")]
    if side and spec.get("sweep_m", 0.0) > 0:
        front = np.clip((yhi - co[:, 1]) / max(yhi - ylo, 1e-6), 0, 1)       # 1 at the forehead (-Y)
        lean = np.clip(0.5 + side * co[:, 0] / max(float(np.ptp(co[:, 0])), 1e-6), 0, 1)  # more on the sweep side
        w = t_top * front ** 1.5 * (0.5 + 0.5 * lean) * taper
        new[:, 0] += side * spec["sweep_m"] * w
        new[:, 2] += 0.9 * spec["sweep_m"] * w
        new[:, 1] -= 0.35 * spec["sweep_m"] * w
    for v, c in zip(bm.verts, new):
        v.co = Vector(c.tolist())

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    for c in body.users_collection:
        c.objects.link(obj)
    obj.matrix_world = body.matrix_world.copy()
    sol = obj.modifiers.new("hair_shell", "SOLIDIFY")
    sol.thickness = 0.004
    sol.offset = -1.0
    sol.use_rim = True
    sol.use_even_offset = True
    sub = obj.modifiers.new("hair_smooth", "SUBSURF")
    sub.levels, sub.render_levels = 1, 2
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = head_bone
    obj.matrix_parent_inverse = _parent_inverse(rig, head_bone)
    return obj


def _parent_inverse(rig, bone):
    """Inverse of the bone's world matrix at its tail (Blender bone parenting is relative to the tail)."""
    pb = rig.pose.bones[bone]
    m = rig.matrix_world @ pb.matrix
    m.translation = rig.matrix_world @ pb.tail
    return m.inverted()


def _smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _rings_from_edge(bm, cap: int) -> np.ndarray:
    """Edge-ring distance of every vertex from the open boundary (hairline), capped."""
    dist = np.full(len(bm.verts), cap, np.float32)
    frontier = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
    for v in frontier:
        dist[v.index] = 0
    for d in range(1, cap):
        nxt = []
        for v in frontier:
            for e in v.link_edges:
                o = e.other_vert(v)
                if dist[o.index] > d:
                    dist[o.index] = d
                    nxt.append(o)
        frontier = nxt
    return dist


def _hairline_z(bm, scalp, spec) -> float:
    zs = [bm.verts[i].co.z for i in scalp]
    lo, hi = min(zs), max(zs)
    return lo + (hi - lo) * float(spec.get("hairline_frac", 0.0)) - float(spec.get("hairline_drop_m", 0.02))
