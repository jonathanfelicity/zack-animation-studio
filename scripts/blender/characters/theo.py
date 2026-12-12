"""Theo, the studio's original house protagonist, built procedurally from his library entry.

Look comes from assets/characters/theo/character.json (skin, hair, eyes, wardrobe palette):
6.5 heads, 1.78 m, head x1.12, eyes +10 %, hands +10 %, narrow shoulders (0.44 m). Silhouette:
the swept hair wave on his LEFT (+X) plus the boxy Ember Orange utility jacket with two chest
flap pockets and a stand-up collar with a Deep Teal stripe. No logos or text anywhere.
"""
from __future__ import annotations

import math

import bmesh
from mathutils import Euler, Matrix, Vector

from ..lib.common import BuildError, add_box, add_capsule, add_ellipsoid, lathe, principled
from ..lib.context import ROOT, load_json
from . import face as face_mod
from .rig import PartSet, add_aim, add_ik, build_armature

SKULL = ((0.0, -0.005, 1.635), (0.092, 0.102, 0.122))
JAW = ((0.0, -0.03, 1.566), (0.07, 0.07, 0.06))
EYE_INSET = 0.0055  # eye centre behind the skull surface (smaller = more eye shows)


def load_spec(library_id: str = "theo") -> dict:
    path = ROOT / "assets" / "characters" / library_id / "character.json"
    if not path.exists():
        raise BuildError(f"character library entry missing: assets/characters/{library_id}/character.json")
    return load_json(path)


def _materials(spec: dict, wardrobe_id: str) -> dict:
    app = spec["appearance"]
    wardrobe = next((w for w in app["wardrobes"] if w["id"] == wardrobe_id), None)
    if wardrobe is None:
        raise BuildError(f"theo has no wardrobe '{wardrobe_id}' (has {[w['id'] for w in app['wardrobes']]})")
    if wardrobe_id != "utility_jacket":
        raise BuildError(f"procedural Theo implements wardrobe 'utility_jacket' only; '{wardrobe_id}' is not built yet")
    jacket, teal, bone, graphite = wardrobe["palette"][:4]
    return {
        "skin": principled("mat__theo_skin", app["skin_tone"], roughness=0.5, subsurface=0.12),
        "hair": principled("mat__theo_hair", app["hair"]["color"], roughness=0.55, sheen=0.2),
        "eye_white": principled("mat__theo_eye_white", "#F4F1EA", roughness=0.25, specular=0.6),
        "iris": principled("mat__theo_iris", app.get("eye_color", "#5A3A22"), roughness=0.2, specular=0.7),
        "pupil": principled("mat__theo_pupil", graphite, roughness=0.15, specular=0.8),
        "jacket": principled("mat__theo_jacket", jacket, roughness=0.72, sheen=0.25),
        "jacket_dark": principled("mat__theo_jacket_seam", "#D9531D", roughness=0.75, sheen=0.2),
        "teal": principled("mat__theo_collar_stripe", teal, roughness=0.6),
        "tee": principled("mat__theo_tee", bone, roughness=0.8, sheen=0.2),
        "trousers": principled("mat__theo_trousers", graphite, roughness=0.8, sheen=0.15),
        "shoe": principled("mat__theo_shoe", graphite, roughness=0.6),
        "sole": principled("mat__theo_sole", bone, roughness=0.7),
        "zip": principled("mat__theo_zip", graphite, roughness=0.4, metallic=0.4),
        "mouth": principled("mat__theo_mouth", "#4A2320", roughness=0.6),
    }


def _ray_far(o: Vector, u: Vector, ell) -> float:
    """Distance from o along unit u to where the ray leaves ellipsoid ell (0 if it misses)."""
    (cx, cy, cz), (rx, ry, rz) = ell
    oc = Vector(((o.x - cx) / rx, (o.y - cy) / ry, (o.z - cz) / rz))
    ud = Vector((u.x / rx, u.y / ry, u.z / rz))
    a, b, c = ud.dot(ud), 2 * oc.dot(ud), oc.dot(oc) - 1
    disc = b * b - 4 * a * c
    if disc < 0:
        return 0.0
    return max(0.0, (-b + math.sqrt(disc)) / (2 * a))


HEAD_O = Vector(SKULL[0])
HEAD_BLEND = 0.014  # smooth-union width between skull and jaw (m): no crease, so no shadow line


def head_radius(u: Vector) -> float:
    """Head shell = smooth union of SKULL and JAW, as a radius from the skull centre along unit u."""
    a, b = _ray_far(HEAD_O, u, SKULL), _ray_far(HEAD_O, u, JAW)
    return 0.5 * (a + b + math.sqrt((a - b) ** 2 + HEAD_BLEND ** 2))


def _front_y(x: float, z: float) -> float:
    """Front (-Y) surface of the head shell at (x, z); -0.09 when (x, z) is off the head."""
    def inside(y: float) -> bool:
        d = Vector((x, y, z)) - HEAD_O
        n = d.length
        return n < 1e-9 or n < head_radius(d / n)
    lo, hi = HEAD_O.y, HEAD_O.y - 0.3
    if not inside(lo):
        return -0.09
    for _ in range(32):
        mid = 0.5 * (lo + hi)
        if inside(mid):
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _head_shell(bm, s: float) -> list:
    res = bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=28, radius=1.0)
    verts = set(res["verts"])
    for v in verts:
        u = v.co.normalized()
        v.co = (HEAD_O + u * head_radius(u)) * s
    return [f for f in bm.faces if all(v in verts for v in f.verts)]


def _torso_front(z: float, r: float, x: float = 0.0, depth: float = 0.62) -> float:
    return -depth * math.sqrt(max(r * r - x * x, 0.0))


def _partial_ring(bm, z0, z1, r0, r1, gap_deg, segments=28, scale_y=0.95):
    """Ring band open at the front (-Y) by gap_deg: the stand-up collar."""
    verts = []
    start = -math.pi / 2 + math.radians(gap_deg / 2)
    span = 2 * math.pi - math.radians(gap_deg)
    for z, r in ((z0, r0), (z1, r1)):
        row = []
        for i in range(segments + 1):
            a = start + span * i / segments
            row.append(bm.verts.new((r * math.cos(a), r * math.sin(a) * scale_y, z)))
        verts.append(row)
    faces = []
    for i in range(segments):
        faces.append(bm.faces.new((verts[0][i], verts[0][i + 1], verts[1][i + 1], verts[1][i])))
    return faces


def build_body(ps: PartSet, m: dict, s: float = 1.0) -> None:
    S = lambda *v: Vector(v) * s  # noqa: E731
    # --- head
    bm = ps.bm("head")
    ps.add("head", _head_shell(bm, s), m["skin"])
    for sx in (1, -1):
        ps.add("head", add_ellipsoid(bm, S(sx * 0.091, 0.006, 1.628), (0.013 * s, 0.021 * s, 0.03 * s), 12, 8), m["skin"])
    ps.add("head", add_ellipsoid(bm, S(0.0, _front_y(0, 1.612) - 0.006, 1.612), (0.0135 * s, 0.017 * s, 0.024 * s), 14, 10),
           m["skin"])
    for sx in (1, -1):
        c = Vector((sx * 0.034, _front_y(sx * 0.034, 1.648) + EYE_INSET, 1.648))
        ps.add("head", add_ellipsoid(bm, c * s, (0.0175 * s,) * 3, 18, 12), m["eye_white"])
        ps.add("head", add_ellipsoid(bm, (c + Vector((0, -0.0158, 0))) * s, (0.0088 * s, 0.0035 * s, 0.0094 * s), 14, 8),
               m["iris"])
        ps.add("head", add_ellipsoid(bm, (c + Vector((0, -0.0178, 0))) * s, (0.0042 * s, 0.0025 * s, 0.0046 * s), 10, 6),
               m["pupil"])
    # hair: cap + back mass + the signature wave swept up to his LEFT (+X)
    ps.add("head", add_ellipsoid(bm, S(0.0, 0.016, 1.73), (0.1 * s, 0.112 * s, 0.066 * s), 28, 16), m["hair"])
    ps.add("head", add_ellipsoid(bm, S(0.0, 0.035, 1.645), (0.095 * s, 0.085 * s, 0.09 * s), 24, 14), m["hair"])
    wave = Euler((math.radians(-12), math.radians(-24), math.radians(8))).to_matrix().to_4x4()
    ps.add("head", add_ellipsoid(bm, S(0.04, -0.035, 1.76), (0.075 * s, 0.058 * s, 0.036 * s), 22, 12, wave), m["hair"])
    ps.add("head", add_ellipsoid(bm, S(0.075, -0.05, 1.735), (0.032 * s, 0.04 * s, 0.026 * s), 14, 10, wave), m["hair"])
    # --- neck
    bm = ps.bm("neck")
    ps.add("neck", add_capsule(bm, S(0, 0.0, 1.41), S(0, -0.004, 1.545), 0.047 * s, 0.044 * s, 18, 3), m["skin"])
    # --- chest: jacket upper body, rounded shoulders, collar, pockets, tee V and zip
    bm = ps.bm("chest")
    prof = [(1.20, 0.176), (1.29, 0.183), (1.37, 0.19), (1.42, 0.172), (1.455, 0.115), (1.462, 0.0)]
    ps.add("chest", lathe(bm, [(z * s, r * s) for z, r in prof], 32, None, (1.0, 0.62)), m["jacket"])
    for sx in (1, -1):
        ps.add("chest", add_ellipsoid(bm, S(sx * 0.166, 0.0, 1.398), (0.056 * s, 0.07 * s, 0.056 * s), 16, 10), m["jacket"])
        y = _torso_front(1.29, 0.183, 0.085) - 0.004
        ps.add("chest", add_box(bm, S(sx * 0.085, y, 1.285), S(0.084, 0.012, 0.088), 0.004 * s), m["jacket_dark"], False)
        ps.add("chest", add_box(bm, S(sx * 0.085, y - 0.004, 1.333), S(0.092, 0.014, 0.026), 0.004 * s), m["jacket_dark"], False)
    ps.add("chest", _partial_ring(bm, 1.418 * s, 1.497 * s, 0.083 * s, 0.077 * s, 48), m["jacket"])
    ps.add("chest", _partial_ring(bm, 1.484 * s, 1.508 * s, 0.0805 * s, 0.0795 * s, 48, scale_y=0.96), m["teal"])
    ps.add("chest", add_box(bm, S(0.0, _torso_front(1.39, 0.19) + 0.002, 1.392), S(0.05, 0.008, 0.11), 0.002 * s),
           m["tee"], False)
    ps.add("chest", add_box(bm, S(0.0, _torso_front(1.27, 0.183) - 0.001, 1.255), S(0.007, 0.006, 0.11)), m["zip"], False)
    # --- spine: lower jacket and hem band
    bm = ps.bm("spine")
    prof = [(0.865, 0.0), (0.866, 0.174), (0.95, 0.17), (1.05, 0.166), (1.15, 0.171), (1.215, 0.177)]
    ps.add("spine", lathe(bm, [(z * s, r * s) for z, r in prof], 32, None, (1.0, 0.62)), m["jacket"])
    ps.add("spine", lathe(bm, [(0.858 * s, 0.177 * s), (0.9 * s, 0.176 * s)], 32, None, (1.0, 0.63)), m["jacket_dark"])
    ps.add("spine", add_box(bm, S(0.0, _torso_front(1.05, 0.166) - 0.001, 1.06), S(0.007, 0.006, 0.38)), m["zip"], False)
    # --- hips: trousers seat
    bm = ps.bm("hips")
    ps.add("hips", lathe(bm, [(0.79 * s, 0.0), (0.81 * s, 0.148 * s), (0.88 * s, 0.158 * s), (0.93 * s, 0.156 * s)], 28,
                         None, (1.0, 0.62)), m["trousers"])
    for side, sx in (("L", 1), ("R", -1)):
        ua, fa, hd, fg = f"upper_arm.{side}", f"forearm.{side}", f"hand.{side}", f"fingers.{side}"
        sh, el, wr = S(sx * 0.19, 0.0, 1.40), S(sx * 0.215, 0.035, 1.12), S(sx * 0.23, 0.0, 0.87)
        ps.add(ua, add_capsule(ps.bm(ua), sh, el, 0.053 * s, 0.047 * s, 18, 4), m["jacket"])
        ps.add(fa, add_ellipsoid(ps.bm(fa), el, (0.047 * s,) * 3, 14, 8), m["jacket"])
        ps.add(fa, add_capsule(ps.bm(fa), el, wr + S(0, 0, 0.03), 0.046 * s, 0.041 * s, 18, 3), m["jacket"])
        ps.add(fa, add_capsule(ps.bm(fa), wr + S(0, 0, 0.055), wr + S(0, 0, 0.022), 0.0445 * s, 0.0445 * s, 18, 2),
               m["jacket_dark"])
        bh = ps.bm(hd)
        ps.add(hd, add_capsule(bh, wr + S(0, 0, 0.02), wr - S(0, 0, 0.03), 0.026 * s, 0.027 * s, 14, 3), m["skin"])
        ps.add(hd, add_box(bh, wr + S(sx * 0.002, -0.004, -0.048), S(0.03, 0.086, 0.096), 0.011 * s), m["skin"])
        ps.add(hd, add_capsule(bh, wr + S(-sx * 0.004, -0.04, -0.03), wr + S(-sx * 0.012, -0.062, -0.075), 0.0115 * s,
                               0.0105 * s, 10, 3), m["skin"])
        bf = ps.bm(fg)
        for k, dy in enumerate((-0.03, -0.01, 0.01, 0.03)):
            length = (0.083, 0.092, 0.088, 0.072)[k]
            top = S(sx * 0.235, -0.006 + dy, 0.778)
            ps.add(fg, add_capsule(bf, top, top - S(0, 0, length), 0.0108 * s, 0.0098 * s, 10, 3), m["skin"])
        th, sn, ft = f"thigh.{side}", f"shin.{side}", f"foot.{side}"
        hip, knee, ankle = S(sx * 0.095, 0, 0.93), S(sx * 0.1, -0.012, 0.5), S(sx * 0.1, 0.012, 0.09)
        ps.add(th, add_capsule(ps.bm(th), hip, knee, 0.08 * s, 0.059 * s, 18, 4), m["trousers"])
        ps.add(sn, add_ellipsoid(ps.bm(sn), knee, (0.058 * s,) * 3, 14, 8), m["trousers"])
        ps.add(sn, add_capsule(ps.bm(sn), knee, ankle + S(0, 0, 0.02), 0.056 * s, 0.047 * s, 18, 3), m["trousers"])
        bfoot = ps.bm(ft)
        ps.add(ft, add_box(bfoot, S(sx * 0.1, -0.045, 0.058), S(0.098, 0.262, 0.085), 0.034 * s), m["shoe"])
        ps.add(ft, add_box(bfoot, S(sx * 0.1, -0.045, 0.013), S(0.104, 0.278, 0.026), 0.009 * s), m["sole"], False)
        ps.add(ft, add_box(bfoot, S(sx * 0.1495, -0.03, 0.05), S(0.004, 0.13, 0.022), 0.0015 * s), m["sole"], False)


def build(ctx, ref: str, entry: dict, res):
    library_id = entry.get("library_id", "theo")
    spec = load_spec(library_id)
    wardrobe = entry.get("wardrobe") or spec["appearance"]["default_wardrobe"]
    mats = _materials(spec, wardrobe)
    height = float(spec["appearance"]["height_m"])
    rig = build_armature(ctx, ref, height)
    ps = PartSet()
    build_body(ps, mats, rig.scale)
    ps.finish(ctx, rig)
    layout = face_mod.FaceLayout(ellipsoids=[SKULL, JAW], surface_y=_front_y,
                                 eye_centres={"L": (0.034, _front_y(0.034, 1.648) + EYE_INSET, 1.648),
                                              "R": (-0.034, _front_y(-0.034, 1.648) + EYE_INSET, 1.648)},
                                 eye_radius=0.0175, brow_z=1.676, mouth_z=1.572)
    wanted = [k for k in spec.get("rig", {}).get("shape_keys", []) if k in face_mod.EXPRESSIONS]
    face_mod.build_face(ctx, rig, layout, {"brow": mats["hair"], "lid": mats["skin"], "mouth": mats["mouth"]}, wanted)
    add_ik(ctx, rig)
    add_aim(ctx, rig)
    res.info(f"{ref}: procedural Theo ({library_id}, wardrobe {wardrobe}), {height} m, {len(rig.parts)} rigid parts, "
             f"{len(rig.shape_keys)} shape keys")
    return rig
