"""Thin glowing atmosphere limb around a planet: a slightly larger shell whose emission follows a
Fresnel-like rim (Layer Weight Facing ^ falloff) over transparency. Strength is multiplied by the
shell's `anim_value` custom property (keyable: plans animate it as a 'value')."""
from __future__ import annotations

import bmesh
import bpy

from .core import emission_material, fx_name, hex_rgba, link, remove_objects  # noqa: F401


def rim_atmosphere(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, color: str = "#7FB8FF",
                   thickness: float = 0.02, strength: float = 3.0, falloff: float = 3.0) -> bpy.types.Object:
    """Cheap in EEVEE (no volume). Pair with a compositor Glare node for bloom (EEVEE's bloom
    setting no longer exists in 5.x)."""
    name = fx_name(scene_id, "rim_atmosphere")
    remove_objects(name)
    if target.type == "MESH" and target.data.vertices:
        radius = max(v.co.length for v in target.data.vertices) * max(target.scale)
    else:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        radius = max(target.evaluated_get(depsgraph).dimensions) / 2
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=radius * (1 + thickness))
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    shell = link(bpy.data.objects.new(name, me), scene)
    shell.parent = target
    shell.matrix_parent_inverse = target.matrix_world.inverted()
    shell.location = target.matrix_world.translation.copy()
    shell["anim_value"] = 1.0
    shell["studio_value_path"] = '["anim_value"]'

    mat = bpy.data.materials.new(name + "_mat")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    rim = nt.nodes.new("ShaderNodeMath")  # Facing is 0 toward the camera, 1 at the limb
    rim.operation = "POWER"
    nt.links.new(lw.outputs["Facing"], rim.inputs[0])
    rim.inputs[1].default_value = falloff
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "OBJECT"
    attr.attribute_name = "anim_value"
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength
    nt.links.new(attr.outputs["Fac"], mul.inputs[0])
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = hex_rgba(color)
    nt.links.new(mul.outputs["Value"], emit.inputs["Strength"])
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(rim.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    shell.data.materials.append(mat)
    return shell
