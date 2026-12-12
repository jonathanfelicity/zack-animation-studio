"""Wardrobe: MPFB clothes (CC0) recoloured to palette-exact colours, keeping their fold and seam detail.

A garment mesh from MakeHuman is one object holding several loose parts (jacket, shirt, trousers ...)
and one texture atlas. Parts are found by connectivity and ranked by face count (ties: left to right),
which is stable for a given asset. Each recolour rule picks faces by part rank and/or the nearest
source colour, optionally only a band measured from the part's top or bottom (collar stripe, sole).
Rules apply in order; the first match wins. The new material multiplies the target colour by the
texture's relative luminance (detail) and keeps the asset's normal map.
"""
from __future__ import annotations

import bpy
import numpy as np

from lib.common import hex_rgba


def _image(obj, tag: str):
    for slot in obj.material_slots:
        if slot.material:
            for n in slot.material.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is not None and tag in n.image.name.lower():
                    return n.image
    return None


def _parts(me) -> np.ndarray:
    parent = np.arange(len(me.vertices))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            parent[a] = b
    roots = np.array([find(p.vertices[0]) for p in me.polygons])
    return roots


def _lum(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def recolour(obj, rules: list[dict], char_id: str, wardrobe_id: str, asset: str) -> dict:
    me = obj.data
    diffuse, normal = _image(obj, "diffuse"), _image(obj, "normal")
    if diffuse is None:
        raise RuntimeError(f"{obj.name}: no diffuse texture to recolour")
    w, h = diffuse.size
    px = np.empty(w * h * 4, np.float32)
    diffuse.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[:, :, :3]
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    nf = len(me.polygons)
    col = np.zeros((nf, 3), np.float32)
    zc = np.empty(nf * 3, np.float32)
    me.polygons.foreach_get("center", zc)
    centers = zc.reshape(-1, 3)
    for p in me.polygons:
        li = list(p.loop_indices)
        u = np.clip((uv[li, 0] * w).astype(int), 0, w - 1)
        v = np.clip((uv[li, 1] * h).astype(int), 0, h - 1)
        col[p.index] = px[v, u].mean(0)

    roots = _parts(me)
    uniq = list(set(roots.tolist()))
    stats = [(r, int((roots == r).sum()), float(centers[roots == r, 0].mean())) for r in uniq]
    stats.sort(key=lambda s: (-s[1], s[2]))
    rank = {r: i for i, (r, _, _) in enumerate(stats)}
    part = np.array([rank[r] for r in roots])
    part_zmin = {i: float(centers[part == i, 2].min()) for i in range(len(stats))}
    part_zmax = {i: float(centers[part == i, 2].max()) for i in range(len(stats))}
    part_col = {i: col[part == i].mean(0) for i in range(len(stats))}

    assigned = np.full(nf, -1)
    for ri, rule in enumerate(rules):
        sel = assigned < 0
        if "parts" in rule:
            sel &= np.isin(part, rule["parts"])
        if "from" in rule:
            src = np.array(hex_rgba(rule["from"])[:3], np.float32)
            others = [np.array(hex_rgba(r["from"])[:3], np.float32) for r in rules if "from" in r]
            nearest = {i: min(range(len(others)), key=lambda k: float(((part_col[i] - others[k]) ** 2).sum()))
                       for i in part_col}
            mine = [i for i in part_col if np.allclose(others[nearest[i]], src)]
            sel &= np.isin(part, mine)
        if "from_top_m" in rule:
            sel &= centers[:, 2] >= np.array([part_zmax[i] for i in part]) - rule["from_top_m"]
        if "from_bottom_m" in rule:
            sel &= centers[:, 2] <= np.array([part_zmin[i] for i in part]) + rule["from_bottom_m"]
        assigned[sel] = ri

    me.materials.clear()
    used = {}
    for ri, rule in enumerate(rules):
        faces = assigned == ri
        if not faces.any():
            continue
        mean_l = float(max(_lum(col[faces]).mean(), 1e-3))
        mat = _material(f"{char_id}__{wardrobe_id}__{rule['name']}", rule, diffuse, normal, mean_l)
        me.materials.append(mat)
        used[ri] = len(me.materials) - 1
    leftover = assigned < 0
    if leftover.any():
        fallback = rules[-1]
        me.materials.append(_material(f"{char_id}__{wardrobe_id}__unmatched", {**fallback, "name": "unmatched"},
                                      diffuse, normal, float(max(_lum(col[leftover]).mean(), 1e-3))))
        used[-1] = len(me.materials) - 1
    idx = np.array([used.get(int(a), used.get(-1, 0)) for a in assigned], np.int32)
    me.polygons.foreach_set("material_index", idx)
    me.update()
    return {
        "asset": asset,
        "parts": [{"rank": i, "faces": s[1], "mean_colour": "#" + "".join(f"{int(min(1, c) ** (1 / 2.2) * 255):02X}"
                                                                          for c in part_col[i])}
                  for i, s in enumerate(stats)],
        "rules": {r["name"]: int((assigned == i).sum()) for i, r in enumerate(rules)},
        "unmatched_faces": int(leftover.sum()),
    }


def _material(name, rule, diffuse, normal, mean_l) -> bpy.types.Material:
    old = bpy.data.materials.get(name)
    if old is not None:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    target = hex_rgba(rule["to"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = diffuse
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(tex.outputs["Color"], bw.inputs["Color"])
    rel = nt.nodes.new("ShaderNodeMath")
    rel.operation = "DIVIDE"
    rel.inputs[1].default_value = mean_l
    nt.links.new(bw.outputs["Val"], rel.inputs[0])
    clamp = nt.nodes.new("ShaderNodeMapRange")
    clamp.inputs["From Min"].default_value = 0.0
    clamp.inputs["From Max"].default_value = 2.0
    clamp.inputs["To Min"].default_value = 0.0
    clamp.inputs["To Max"].default_value = 2.0
    clamp.clamp = True
    nt.links.new(rel.outputs[0], clamp.inputs["Value"])
    detail = nt.nodes.new("ShaderNodeMix")
    detail.data_type = "FLOAT"
    detail.inputs["Factor"].default_value = float(rule.get("detail", 0.6))
    detail.inputs["A"].default_value = 1.0
    nt.links.new(clamp.outputs["Result"], detail.inputs["B"])
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "SCALE"
    mul.inputs[0].default_value = target[:3]
    nt.links.new(detail.outputs["Result"], mul.inputs["Scale"])
    nt.links.new(mul.outputs["Vector"], bsdf.inputs["Base Color"])
    if normal is not None:
        normal.colorspace_settings.name = "Non-Color"
        ntex = nt.nodes.new("ShaderNodeTexImage")
        ntex.image = normal
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = float(rule.get("roughness", 0.8))
    bsdf.inputs["Sheen Weight"].default_value = float(rule.get("sheen", 0.0))
    mat.diffuse_color = target
    return mat
