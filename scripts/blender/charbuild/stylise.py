"""House proportions on the baked base mesh, before any rig or asset is fitted (stylise before rigging).

A temporary MPFB 'default' skeleton deforms the mesh: head x head_scale, hands x hand_scale (from the
wrist pivot), clavicles stretched along their length for shoulder_scale. The deformation is applied,
the temporary rig and its weights are removed, the eye regions are scaled about each eyeball centre
(eye_scale, so MPFB's eyes fit the bigger sockets), and the mesh is scaled to the spec height on the
skin vertices only (helper geometry such as the hair helper sits above the scalp and must not count).
"""
from __future__ import annotations

import bpy
import numpy as np

BODY_GROUP = "body"


def _coords(me) -> np.ndarray:
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def _group_mask(obj, name: str, threshold: float = 0.5) -> np.ndarray:
    vg = obj.vertex_groups.get(name)
    mask = np.zeros(len(obj.data.vertices), bool)
    if vg is None:
        return mask
    gi = vg.index
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group == gi and g.weight > threshold:
                mask[v.index] = True
                break
    return mask


def _weights(obj, name: str) -> np.ndarray:
    vg = obj.vertex_groups.get(name)
    w = np.zeros(len(obj.data.vertices), np.float32)
    if vg is None:
        return w
    gi = vg.index
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group == gi:
                w[v.index] = g.weight
    return w


def apply(bm, tmp_rig, st: dict, height_m: float) -> dict:
    view = bpy.context.view_layer
    view.objects.active = tmp_rig
    bpy.ops.object.mode_set(mode="POSE")
    pb = tmp_rig.pose.bones
    pb["head"].scale = (st["head_scale"],) * 3
    for side in "LR":
        pb[f"wrist.{side}"].scale = (st["hand_scale"],) * 3
        if abs(st["shoulder_scale"] - 1.0) > 1e-4:
            for child in tmp_rig.data.bones[f"clavicle.{side}"].children:
                child.inherit_scale = "NONE"
            pb[f"clavicle.{side}"].scale = (1.0, st["shoulder_scale"], 1.0)
        if abs(st.get("leg_scale", 1.0) - 1.0) > 1e-4:
            for seg in ("upperleg01", "upperleg02", "lowerleg01", "lowerleg02"):
                for child in tmp_rig.data.bones[f"{seg}.{side}"].children:
                    child.inherit_scale = "NONE"
                pb[f"{seg}.{side}"].scale = (1.0, st["leg_scale"], 1.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    view.update()
    head_w = _weights(bm, "head") + _weights(bm, "jaw")
    hand_bones = ["wrist.L"] + [b.name for b in tmp_rig.data.bones["wrist.L"].children_recursive]
    hand_w = sum(_weights(bm, n) for n in hand_bones)
    mod = next(m for m in bm.modifiers if m.type == "ARMATURE" and m.object == tmp_rig)
    view.objects.active = bm
    bpy.ops.object.modifier_apply(modifier=mod.name)
    mw = bm.matrix_world.copy()
    bm.parent = None
    bm.matrix_world = mw
    bone_names = {b.name for b in tmp_rig.data.bones}
    joints = {n: (tmp_rig.matrix_world @ tmp_rig.pose.bones[n].head).copy()
              for n in ("upperarm01.L", "upperarm01.R", "wrist.L", "wrist.R", "upperleg01.L") if n in tmp_rig.pose.bones}
    bpy.data.objects.remove(tmp_rig)
    for g in list(bm.vertex_groups):
        if g.name in bone_names:
            bm.vertex_groups.remove(g)

    me = bm.data
    co = _coords(me)
    for side in "lr":
        eye = _group_mask(bm, f"helper-{side}-eye")
        c = co[eye].mean(0)
        r = float(np.linalg.norm(co[eye] - c, axis=1).max())
        d = np.linalg.norm(co - c, axis=1)
        w = np.clip(1.0 - (d - r * 1.15) / (r * 0.85), 0.0, 1.0)
        co += (co - c) * ((st["eye_scale"] - 1.0) * w)[:, None]

    body = _group_mask(bm, BODY_GROUP)
    z0, z1 = float(co[body, 2].min()), float(co[body, 2].max())
    s = height_m / (z1 - z0)
    co[:, 0] *= s
    co[:, 1] *= s
    co[:, 2] = (co[:, 2] - z0) * s
    me.vertices.foreach_set("co", co.ravel())
    me.update()

    # measurements against the design-language table (all at the spec height)
    def at_height(p):
        return np.array([p.x * s, p.y * s, (p.z - z0) * s], np.float32)

    head = (head_w >= 0.95) & body
    head_h = float(co[body, 2].max() - co[head, 2].min()) if head.any() else None
    out = {"height_m": round(float(co[body, 2].max()), 3),
           "head_height_m": round(head_h, 3) if head_h else None,
           "head_heights": round(height_m / head_h, 2) if head_h else None,
           "scale_to_spec_height": round(s, 4)}
    if "upperarm01.L" in joints:
        zsh = at_height(joints["upperarm01.L"])[2]
        band = body & (co[:, 2] >= zsh) & (co[:, 2] <= zsh + 0.03)
        out["shoulder_width_m"] = round(float(np.ptp(co[band, 0])), 3) if band.any() else None
    if "wrist.L" in joints:
        hand = body & (hand_w >= 0.5)
        wrist = at_height(joints["wrist.L"])
        out["hand_length_m"] = round(float(np.linalg.norm(co[hand] - wrist, axis=1).max()), 3) if hand.any() else None
    if "upperleg01.L" in joints:
        out["hip_height_m"] = round(float(at_height(joints["upperleg01.L"])[2]), 3)
    return out


def eye_width(eyelashes) -> float | None:
    """Width of the left eye opening, taken from the fitted eyelash mesh (it follows the lid edge)."""
    co = _coords(eyelashes.data)
    left = co[co[:, 0] > 0]
    return round(float(np.ptp(left[:, 0])), 4) if len(left) else None
