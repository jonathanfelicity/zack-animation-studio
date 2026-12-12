"""Generic EVA astronaut: plain white suit, backpack box, rounded helmet, gold visor always down.

Built for cast `requests` with plan procedural_bpy (e.g. the demo's anonymous astronaut).
No flags, patches, name tags, agency insignia or likeness of any real astronaut; the visor
hides the face, so there are no face shape keys (head/helmet tilts come from the head bone).
"""
from __future__ import annotations

import math

import bmesh
from mathutils import Matrix, Vector

from ..lib.common import add_box, add_capsule, add_ellipsoid, lathe, principled
from .rig import PartSet, add_aim, add_ik, build_armature

HEIGHT = 1.85  # suit-inflated 6.5 heads


def _visor(bm, centre: Vector, radius: float, s: float):
    """Front cap of a sphere (y < centre.y - 0.25 r), squashed a little in Z."""
    res = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=radius,
                                    matrix=Matrix.Translation(centre) @ Matrix.Diagonal((1.0, 1.0, 0.86, 1.0)))
    verts = res["verts"]
    kill = [v for v in verts if v.co.y > centre.y - 0.25 * radius or v.co.z > centre.z + 0.72 * radius
            or v.co.z < centre.z - 0.62 * radius]
    keep = set(verts) - set(kill)
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    return [f for f in bm.faces if all(v in keep for v in f.verts)]


def build(ctx, ref: str, entry: dict, res):
    m = {
        "suit": principled("mat__astro_suit", "#ECEAE4", roughness=0.78, sheen=0.35),
        "seam": principled("mat__astro_seam", "#C8C5BE", roughness=0.8, sheen=0.2),
        "glove": principled("mat__astro_glove", "#D9D6CF", roughness=0.7, sheen=0.25),
        "boot": principled("mat__astro_boot", "#BDB9B1", roughness=0.8),
        "sole": principled("mat__astro_sole", "#5F5D59", roughness=0.85),
        "metal": principled("mat__astro_ring", "#9EA3A8", roughness=0.35, metallic=1.0),
        "visor": principled("mat__astro_visor", "#C9A04A", roughness=0.1, metallic=1.0),
        "pack": principled("mat__astro_pack", "#E2DFD8", roughness=0.75),
        "dark": principled("mat__astro_knob", "#3A3D42", roughness=0.5),
    }
    rig = build_armature(ctx, ref, HEIGHT)
    s = rig.scale
    S = lambda *v: Vector(v) * s  # noqa: E731
    ps = PartSet()
    bm = ps.bm("head")
    hc = S(0.0, -0.01, 1.655)
    ps.add("head", add_ellipsoid(bm, hc, (0.165 * s, 0.17 * s, 0.168 * s), 32, 20), m["suit"])
    ps.add("head", _visor(bm, hc + S(0, -0.012, -0.004), 0.168 * s, s), m["visor"])
    ps.add("neck", lathe(ps.bm("neck"), [(1.43 * s, 0.13 * s), (1.47 * s, 0.135 * s), (1.5 * s, 0.12 * s)], 28),
           m["metal"])
    bm = ps.bm("chest")
    prof = [(1.18, 0.215), (1.3, 0.225), (1.4, 0.222), (1.45, 0.17), (1.47, 0.0)]
    ps.add("chest", lathe(bm, [(z * s, r * s) for z, r in prof], 32, None, (1.0, 0.72)), m["suit"])
    for sx in (1, -1):
        ps.add("chest", add_ellipsoid(bm, S(sx * 0.19, 0.0, 1.39), (0.085 * s, 0.09 * s, 0.075 * s), 16, 10), m["suit"])
    ps.add("chest", add_box(bm, S(0, 0.25, 1.22), S(0.42, 0.2, 0.56), 0.035 * s), m["pack"])
    ps.add("chest", add_box(bm, S(0, 0.355, 1.3), S(0.3, 0.02, 0.18), 0.006 * s), m["seam"], False)
    ps.add("chest", add_box(bm, S(0, -0.17, 1.24), S(0.2, 0.07, 0.11), 0.012 * s), m["seam"])
    for k in range(3):
        ps.add("chest", add_ellipsoid(bm, S(-0.06 + 0.06 * k, -0.21, 1.25), (0.012 * s,) * 3, 10, 6), m["dark"])
    bm = ps.bm("spine")
    prof = [(0.88, 0.0), (0.89, 0.205), (1.0, 0.2), (1.1, 0.205), (1.2, 0.215)]
    ps.add("spine", lathe(bm, [(z * s, r * s) for z, r in prof], 32, None, (1.0, 0.72)), m["suit"])
    ps.add("spine", lathe(bm, [(1.0 * s, 0.207 * s), (1.03 * s, 0.207 * s)], 32, None, (1.0, 0.73)), m["seam"])
    ps.add("hips", lathe(ps.bm("hips"), [(0.78 * s, 0.0), (0.8 * s, 0.17 * s), (0.9 * s, 0.19 * s), (0.97 * s, 0.19 * s)],
                         28, None, (1.0, 0.75)), m["suit"])
    for side, sx in (("L", 1), ("R", -1)):
        ua, fa, hd, fg = f"upper_arm.{side}", f"forearm.{side}", f"hand.{side}", f"fingers.{side}"
        sh, el, wr = S(sx * 0.19, 0.0, 1.40), S(sx * 0.215, 0.035, 1.12), S(sx * 0.23, 0.0, 0.87)
        ps.add(ua, add_capsule(ps.bm(ua), sh, el, 0.072 * s, 0.064 * s, 18, 4), m["suit"])
        ps.add(fa, add_ellipsoid(ps.bm(fa), el, (0.064 * s,) * 3, 14, 8), m["seam"])
        ps.add(fa, add_capsule(ps.bm(fa), el, wr + S(0, 0, 0.04), 0.062 * s, 0.056 * s, 18, 3), m["suit"])
        ps.add(fa, add_capsule(ps.bm(fa), wr + S(0, 0, 0.06), wr + S(0, 0, 0.03), 0.058 * s, 0.058 * s, 18, 2), m["metal"])
        bh = ps.bm(hd)
        ps.add(hd, add_capsule(bh, wr + S(0, 0, 0.03), wr - S(0, 0, 0.03), 0.04 * s, 0.038 * s, 14, 3), m["glove"])
        ps.add(hd, add_box(bh, wr + S(sx * 0.002, -0.004, -0.05), S(0.042, 0.1, 0.1), 0.016 * s), m["glove"])
        ps.add(hd, add_capsule(bh, wr + S(-sx * 0.006, -0.048, -0.03), wr + S(-sx * 0.014, -0.072, -0.078), 0.016 * s,
                               0.014 * s, 10, 3), m["glove"])
        bf = ps.bm(fg)
        for k, dy in enumerate((-0.033, -0.011, 0.011, 0.033)):
            top = S(sx * 0.235, -0.006 + dy, 0.778)
            ps.add(fg, add_capsule(bf, top, top - S(0, 0, (0.08, 0.088, 0.085, 0.07)[k]), 0.0145 * s, 0.013 * s, 10, 3),
                   m["glove"])
        th, sn, ft = f"thigh.{side}", f"shin.{side}", f"foot.{side}"
        hip, knee, ankle = S(sx * 0.1, 0, 0.93), S(sx * 0.1, -0.012, 0.5), S(sx * 0.1, 0.012, 0.09)
        ps.add(th, add_capsule(ps.bm(th), hip, knee, 0.098 * s, 0.08 * s, 18, 4), m["suit"])
        ps.add(sn, add_ellipsoid(ps.bm(sn), knee, (0.082 * s,) * 3, 14, 8), m["seam"])
        ps.add(sn, add_capsule(ps.bm(sn), knee, ankle + S(0, 0, 0.06), 0.078 * s, 0.07 * s, 18, 3), m["suit"])
        bb = ps.bm(ft)
        ps.add(ft, add_box(bb, S(sx * 0.1, -0.035, 0.085), S(0.13, 0.3, 0.15), 0.045 * s), m["boot"])
        ps.add(ft, add_box(bb, S(sx * 0.1, -0.035, 0.016), S(0.136, 0.31, 0.032), 0.01 * s), m["sole"], False)
    ps.finish(ctx, rig)
    rig.kind = "suit"
    add_ik(ctx, rig)
    add_aim(ctx, rig, frac=0.86)
    res.info(f"{ref}: generic astronaut (white suit, gold visor down, no insignia), {HEIGHT} m, "
             f"{len(rig.parts)} rigid parts")
    return rig
