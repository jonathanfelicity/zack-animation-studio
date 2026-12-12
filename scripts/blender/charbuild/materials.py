"""House materials for a built character (Diorama Realism: clean, satin, readable colour; no photo skin).

Colours come from the character spec (skin_tone, eye_color, hair.color) and are converted from sRGB hex
to scene-linear. MPFB's own MakeSkin materials are replaced, except the procedural eye node group,
which is kept and recoloured (iris colours are its inputs).
"""
from __future__ import annotations

import bpy
import numpy as np

from lib.common import hex_rgba


def _new(name: str) -> tuple[bpy.types.Material, bpy.types.Node]:
    old = bpy.data.materials.get(name)
    if old is not None:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.new(name)
    return mat, mat.node_tree.nodes["Principled BSDF"]


def _set_all_slots(obj, mat) -> None:
    if not obj.material_slots:
        obj.data.materials.append(mat)
    for i in range(len(obj.material_slots)):
        obj.material_slots[i].material = mat


def _scale(rgba, k: tuple[float, float, float]):
    return (rgba[0] * k[0], rgba[1] * k[1], rgba[2] * k[2], 1.0)


def skin(body, char_id: str, skin_hex: str) -> bpy.types.Material:
    """Satin skin with light subsurface, warmer lips from MPFB's 'lips' vertex group, micro bump."""
    base = hex_rgba(skin_hex)
    lips = _scale(base, (0.86, 0.60, 0.58))
    me = body.data
    attr = me.color_attributes.get("lips_mask") or me.color_attributes.new("lips_mask", "FLOAT_COLOR", "POINT")
    vg = body.vertex_groups.get("lips")
    w = np.zeros(len(me.vertices), np.float32)
    if vg is not None:
        gi = vg.index
        for v in me.vertices:
            for g in v.groups:
                if g.group == gi:
                    w[v.index] = g.weight
    attr.data.foreach_set("color", np.repeat(w, 4).ravel())

    mat, bsdf = _new(f"{char_id}__skin")
    nt = mat.node_tree
    ca = nt.nodes.new("ShaderNodeVertexColor")
    ca.layer_name = "lips_mask"
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = base
    mix.inputs["B"].default_value = lips
    nt.links.new(ca.outputs["Color"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.5
    bsdf.inputs["Specular IOR Level"].default_value = 0.4
    bsdf.inputs["Subsurface Weight"].default_value = 0.12
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
    bsdf.inputs["Subsurface Scale"].default_value = 0.01
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 900.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.0005
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = base
    _set_all_slots(body, mat)
    return mat


def eyes(eye_obj, char_id: str, eye_hex: str) -> bpy.types.Material:
    """MPFB's eye texture with the iris (its saturated region) recoloured to the spec eye colour.
    Brightness is kept, so the pupil and limbal ring stay dark; the texture alpha drives the cornea."""
    img = _first_image(eye_obj)
    mat, bsdf = _new(f"{char_id}__eyes")
    nt = mat.node_tree
    base = hex_rgba(eye_hex)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    hsv = nt.nodes.new("ShaderNodeSeparateColor")
    hsv.mode = "HSV"
    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
    mask = nt.nodes.new("ShaderNodeMapRange")
    mask.inputs["From Min"].default_value, mask.inputs["From Max"].default_value = 0.22, 0.4
    nt.links.new(hsv.outputs["Green"], mask.inputs["Value"])            # saturation
    gain = nt.nodes.new("ShaderNodeMath")
    gain.operation = "MULTIPLY"
    gain.inputs[1].default_value = 3.2
    nt.links.new(hsv.outputs["Blue"], gain.inputs[0])                   # value
    iris = nt.nodes.new("ShaderNodeVectorMath")
    iris.operation = "SCALE"
    iris.inputs[0].default_value = base[:3]
    nt.links.new(gain.outputs[0], iris.inputs["Scale"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(mask.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mix.inputs["A"])
    nt.links.new(iris.outputs["Vector"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Coat Weight"].default_value = 0.6
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    mat.surface_render_method = "DITHERED"
    mat.diffuse_color = (0.9, 0.9, 0.9, 1.0)
    _set_all_slots(eye_obj, mat)
    return mat


def _first_image(obj):
    for slot in obj.material_slots:
        if slot.material:
            for n in slot.material.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is not None:
                    return n.image
    return None


def alpha_card(obj, char_id: str, part: str, hex_color: str) -> bpy.types.Material:
    """Brows / lashes: flat colour, alpha from MPFB's card texture."""
    img = _first_image(obj)
    mat, bsdf = _new(f"{char_id}__{part}")
    bsdf.inputs["Base Color"].default_value = hex_rgba(hex_color)
    bsdf.inputs["Roughness"].default_value = 0.6
    if img is not None:
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = img
        mat.node_tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        mat.surface_render_method = "DITHERED"
    mat.diffuse_color = hex_rgba(hex_color)
    _set_all_slots(obj, mat)
    return mat


def flat(obj, char_id: str, part: str, hex_color: str, roughness: float, subsurface: float = 0.0):
    mat, bsdf = _new(f"{char_id}__{part}")
    bsdf.inputs["Base Color"].default_value = hex_rgba(hex_color)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Subsurface Weight"].default_value = subsurface
    mat.diffuse_color = hex_rgba(hex_color)
    _set_all_slots(obj, mat)
    return mat


def hair(obj, char_id: str, hex_color: str) -> bpy.types.Material:
    """Sculpted hair mass: satin colour with soft strand grooves along the head's front-back axis."""
    base = hex_rgba(hex_color)
    mat, bsdf = _new(f"{char_id}__hair")
    nt = mat.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (90.0, 9.0, 90.0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.0
    noise.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = _scale(base, (0.7, 0.7, 0.7))
    mix.inputs["B"].default_value = _scale(base, (1.35, 1.3, 1.25))
    nt.links.new(noise.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.003
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.58
    bsdf.inputs["Sheen Weight"].default_value = 0.1
    mat.diffuse_color = base
    _set_all_slots(obj, mat)
    return mat
