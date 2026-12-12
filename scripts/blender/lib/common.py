"""Shared helpers for every build pass: naming, collections, meshes, materials, keyframes.

Verified on Blender 5.2.2 LTS (headless):
- Action.fcurves is gone; F-curves live in channelbags (fcurves_of()).
- Material node trees exist on creation; transparency is surface_render_method = "BLENDED".
- bmesh.ops.create_* take a `matrix` argument, so parts are built in place without operators.
"""
from __future__ import annotations

import logging
import math
import re
import sys
import zlib
from typing import Iterable, Sequence

import bmesh
import bpy
from bpy_extras import anim_utils
from mathutils import Matrix, Vector

HOUSE = {
    "ember_orange": "#FF6A2B",
    "deep_teal": "#0F6E78",
    "graphite": "#1E2126",
    "bone": "#F2EDE4",
    "signal_yellow": "#FFC83D",
    "coral": "#E8735A",
}
COLLECTIONS = ("ENV", "CHAR", "PROP", "FX", "CAM", "LIGHT")
ROLE_FOR_COLLECTION = {"ENV": "env", "CHAR": "char", "PROP": "prop", "FX": "fx", "CAM": "cam", "LIGHT": "light"}
COLLECTION_COLOURS = {"ENV": "COLOR_04", "CHAR": "COLOR_01", "PROP": "COLOR_03", "FX": "COLOR_06", "CAM": "COLOR_05", "LIGHT": "COLOR_02"}


class BuildError(Exception):
    """A planned item cannot be built (unknown recipe, missing asset, bad plan value)."""


# --------------------------------------------------------------------------- logging
def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    root = logging.getLogger("pass")
    if not root.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("[%(name)s] %(levelname)s %(message)s"))
        root.addHandler(handler)
        root.setLevel(logging.INFO)
        root.propagate = False
    return logger


# --------------------------------------------------------------------------- naming / seeds
def slug(name: str) -> str:
    """Plan name -> lowercase token allowed by the naming rule ([a-z0-9_-])."""
    return re.sub(r"[^a-z0-9_-]+", "_", name.strip().lower()).strip("_") or "unnamed"


def obj_name(scene_id: str, role: str, name: str) -> str:
    return f"{scene_id}__{role}__{slug(name)}"


def seed_for(*parts: object) -> int:
    return zlib.crc32(":".join(str(p) for p in parts).encode("utf-8"))


# --------------------------------------------------------------------------- colour
def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgba(value: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    """sRGB hex -> linear RGBA (Blender colour sockets are scene-linear)."""
    v = value.lstrip("#")
    if len(v) != 6:
        raise BuildError(f"bad colour {value!r}: expected #RRGGBB")
    r, g, b = (srgb_to_linear(int(v[i:i + 2], 16) / 255.0) for i in (0, 2, 4))
    return (r, g, b, alpha)


def hex_rgb(value: str) -> tuple[float, float, float]:
    return hex_rgba(value)[:3]


def mix_hex(a: str, b: str, t: float) -> tuple[float, float, float, float]:
    ca, cb = hex_rgba(a), hex_rgba(b)
    return tuple(ca[i] * (1 - t) + cb[i] * t for i in range(4))  # type: ignore[return-value]


# --------------------------------------------------------------------------- collections / objects
def ensure_collections(scene: bpy.types.Scene) -> dict[str, bpy.types.Collection]:
    out = {}
    for name in COLLECTIONS:
        coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
        if coll.name not in scene.collection.children:
            scene.collection.children.link(coll)
        coll.color_tag = COLLECTION_COLOURS[name]
        out[name] = coll
    return out


def child_collection(parent: bpy.types.Collection, name: str, hide_render: bool = False) -> bpy.types.Collection:
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if coll.name not in parent.children:
        parent.children.link(coll)
    coll.hide_render = hide_render
    return coll


def link(obj: bpy.types.Object, coll: bpy.types.Collection) -> bpy.types.Object:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def new_object(name: str, data, coll: bpy.types.Collection) -> bpy.types.Object:
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    obj = bpy.data.objects.new(name, data)
    coll.objects.link(obj)
    return obj


def new_empty(name: str, coll: bpy.types.Collection, size: float = 0.1, display: str = "PLAIN_AXES",
              location: Sequence[float] = (0, 0, 0)) -> bpy.types.Object:
    obj = new_object(name, None, coll)
    obj.empty_display_type = display
    obj.empty_display_size = size
    obj.location = location
    return obj


def mesh_object(name: str, bm: bmesh.types.BMesh, coll: bpy.types.Collection, smooth: bool = False,
                material: bpy.types.Material | None = None) -> bpy.types.Object:
    me = bpy.data.meshes.new(f"{name}_mesh")
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.shade_smooth()
    obj = new_object(name, me, coll)
    if material is not None:
        me.materials.append(material)
    return obj


def set_parent(child: bpy.types.Object, parent: bpy.types.Object, keep_world: bool = False) -> None:
    world = child.matrix_world.copy()
    child.parent = parent
    if keep_world:
        child.matrix_parent_inverse = parent.matrix_world.inverted()
        child.matrix_world = world
    else:
        child.matrix_parent_inverse = Matrix.Identity(4)


def parent_to_bone(child: bpy.types.Object, armature: bpy.types.Object, bone: str) -> None:
    """Rigid bone parenting that keeps the child's current world placement (armature at rest)."""
    # child.matrix_basis still equals its world matrix here (no parent yet). With the parent
    # inverse set to the bone's rest matrix, world = bone_now @ bone_rest^-1 @ basis.
    bpy.context.view_layer.update()
    pb = armature.pose.bones[bone]
    bone_tail_world = armature.matrix_world @ pb.bone.matrix_local @ Matrix.Translation((0, pb.bone.length, 0))
    child.parent = armature
    child.parent_type = "BONE"
    child.parent_bone = bone
    child.matrix_parent_inverse = bone_tail_world.inverted()


# --------------------------------------------------------------------------- mesh building
def gn_input_ids(mod) -> dict[str, str]:
    """Interface input name -> socket identifier of a Geometry Nodes modifier."""
    if mod.node_group is None:
        return {}
    return {it.name: it.identifier for it in mod.node_group.interface.items_tree
            if getattr(it, "item_type", "SOCKET") == "SOCKET" and getattr(it, "in_out", None) == "INPUT"}


def set_gn_input(mod, name: str, value) -> str:
    """Set a GN modifier input by its interface name; returns the RNA path (relative to the object).

    Blender 5.2 keeps modifier inputs at ``mod.properties.inputs.<identifier>.value``; the
    old ``mod["Socket_1"] = v`` ID-property access raises a TypeError there.
    """
    ident = gn_input_ids(mod).get(name)
    if ident is None:
        raise BuildError(f"geometry-nodes modifier '{mod.name}' has no input '{name}'")
    getattr(mod.properties.inputs, ident).value = value
    return f'modifiers["{mod.name}"].properties.inputs.{ident}.value'


def align_matrix(p0: Sequence[float], p1: Sequence[float]) -> Matrix:
    """Matrix taking local +Z (origin at 0) onto the segment p0 -> p1."""
    a, b = Vector(p0), Vector(p1)
    d = b - a
    if d.length < 1e-9:
        return Matrix.Translation(a)
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    return Matrix.Translation(a) @ rot


def lathe(bm: bmesh.types.BMesh, profile: Sequence[tuple[float, float]], segments: int = 16,
          matrix: Matrix | None = None, scale_xy: tuple[float, float] = (1.0, 1.0)) -> list:
    """Revolve a (z, r) profile (bottom to top) around local Z. r == 0 gives a pole.

    Returns the created faces. scale_xy squashes the rings into ellipses (flattened limbs).
    """
    matrix = matrix or Matrix.Identity(4)
    rings: list[list] = []
    for z, r in profile:
        if r <= 1e-6:
            rings.append([bm.verts.new(matrix @ Vector((0, 0, z)))])
            continue
        ring = []
        for i in range(segments):
            a = 2 * math.pi * i / segments
            ring.append(bm.verts.new(matrix @ Vector((math.cos(a) * r * scale_xy[0], math.sin(a) * r * scale_xy[1], z))))
        rings.append(ring)
    faces = []
    for lo, hi in zip(rings, rings[1:]):
        if len(lo) == 1 and len(hi) == 1:
            continue
        if len(lo) == 1:
            for i in range(segments):
                faces.append(bm.faces.new((lo[0], hi[i], hi[(i + 1) % segments])))
        elif len(hi) == 1:
            for i in range(segments):
                faces.append(bm.faces.new((lo[i], lo[(i + 1) % segments], hi[0])))
        else:
            for i in range(segments):
                j = (i + 1) % segments
                faces.append(bm.faces.new((lo[i], lo[j], hi[j], hi[i])))
    return faces


def capsule_profile(r0: float, r1: float, length: float, cap_rings: int = 5) -> list[tuple[float, float]]:
    """Tapered capsule from z=0 (radius r0) to z=length (radius r1), with rounded ends."""
    prof: list[tuple[float, float]] = []
    for i in range(cap_rings + 1):
        a = -math.pi / 2 + (math.pi / 2) * i / cap_rings
        prof.append((r0 * math.sin(a), r0 * math.cos(a)))
    for i in range(1, cap_rings + 1):
        a = (math.pi / 2) * i / cap_rings
        prof.append((length + r1 * math.sin(a), r1 * math.cos(a)))
    return prof


def add_capsule(bm, p0, p1, r0, r1, segments=16, cap_rings=5, scale_xy=(1.0, 1.0)) -> list:
    length = (Vector(p1) - Vector(p0)).length
    return lathe(bm, capsule_profile(r0, r1, length, cap_rings), segments, align_matrix(p0, p1), scale_xy)


def add_ellipsoid(bm, center, radii, segments=24, rings=14, rotation: Matrix | None = None) -> list:
    m = Matrix.Translation(Vector(center)) @ (rotation or Matrix.Identity(4)) @ Matrix.Diagonal((*radii, 1.0))
    res = bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=1.0, matrix=m)
    verts = set(res["verts"])
    return [f for f in bm.faces if all(v in verts for v in f.verts)]


def add_box(bm, center, size, bevel: float = 0.0, rotation: Matrix | None = None) -> list:
    """Axis box (size = full extents), optionally bevelled for the soft diorama look."""
    before = set(bm.faces)
    m = Matrix.Translation(Vector(center)) @ (rotation or Matrix.Identity(4)) @ Matrix.Diagonal((*size, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    if bevel > 0:
        edges = list({e for v in res["verts"] for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", profile=0.5)
    return [f for f in bm.faces if f not in before]


def tag_faces(faces: Iterable, material_index: int) -> None:
    for f in faces:
        f.material_index = material_index


# --------------------------------------------------------------------------- materials
def principled(name: str, color: str | Sequence[float], roughness: float = 0.6, metallic: float = 0.0,
               sheen: float = 0.0, subsurface: float = 0.0, specular: float = 0.5, alpha: float = 1.0,
               emission: str | None = None, emission_strength: float = 0.0) -> bpy.types.Material:
    """House Principled material (Diorama Realism: matte to satin). Same name -> same material."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    rgba = hex_rgba(color) if isinstance(color, str) else tuple(color)
    bsdf.inputs["Base Color"].default_value = rgba if len(rgba) == 4 else (*rgba, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Sheen Weight"].default_value = sheen
    bsdf.inputs["Subsurface Weight"].default_value = subsurface
    bsdf.inputs["Specular IOR Level"].default_value = specular
    if emission:
        bsdf.inputs["Emission Color"].default_value = hex_rgba(emission)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.surface_render_method = "BLENDED"
    mat.diffuse_color = bsdf.inputs["Base Color"].default_value  # Workbench / solid view colour
    return mat


def emission_material(name: str, color: str, strength: float = 4.0, alpha: float = 1.0,
                      animated_strength: bool = False) -> bpy.types.Material:
    """Unlit emissive material, optionally transparent (BLENDED in EEVEE).

    animated_strength: multiply the strength by the object's custom property `anim_value`
    (Attribute node, type OBJECT), so a plan's `value` keyframes can brighten or fade it.
    """
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = hex_rgba(color)
    emit.inputs["Strength"].default_value = strength
    if animated_strength:
        attr = nt.nodes.new("ShaderNodeAttribute")
        attr.attribute_type = "OBJECT"
        attr.attribute_name = "anim_value"
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = strength
        nt.links.new(attr.outputs["Fac"], mul.inputs[0])
        nt.links.new(mul.outputs["Value"], emit.inputs["Strength"])
    if alpha < 1.0:
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs["Fac"].default_value = alpha
        nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
        nt.links.new(emit.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        mat.surface_render_method = "BLENDED"
    else:
        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    mat.diffuse_color = hex_rgba(color)
    return mat


def assign_materials(obj: bpy.types.Object, mats: Sequence[bpy.types.Material]) -> None:
    obj.data.materials.clear()
    for m in mats:
        obj.data.materials.append(m)


def object_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    """Material on the object slot (not the mesh), so linked duplicates can differ."""
    if not obj.material_slots:
        obj.data.materials.append(None)
    for slot in obj.material_slots:
        slot.link = "OBJECT"
        slot.material = mat


# --------------------------------------------------------------------------- animation helpers
def frame_at(t_s: float, fps: int) -> int:
    """Scene-local seconds -> scene-local frame (frames start at 1)."""
    return 1 + round(t_s * fps)


def frame_f(t_s: float, fps: int) -> float:
    return 1.0 + t_s * fps


def fcurves_of(id_data) -> list:
    ad = getattr(id_data, "animation_data", None)
    if ad is None or ad.action is None:
        return []
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(bag.fcurves) if bag else []


def find_fcurve(id_data, data_path: str, index: int = 0):
    for fc in fcurves_of(id_data):
        if fc.data_path == data_path and fc.array_index == index:
            return fc
    return None


def clear_keys(id_data, data_path: str, f0: float, f1: float, indices: Iterable[int] = (0, 1, 2)) -> None:
    for i in indices:
        fc = find_fcurve(id_data, data_path, i)
        if fc is None:
            continue
        for kp in reversed(list(fc.keyframe_points)):
            if f0 - 1e-3 <= kp.co.x <= f1 + 1e-3:
                fc.keyframe_points.remove(kp)


def apply_easing(kp, interpolation: str | None, easing: str | None) -> None:
    """Plan interpolation/easing -> Blender keyframe settings.

    Blender ignores `easing` for BEZIER keys (the handles shape the curve), so eased plan keys
    use the QUAD easing curve; `auto` and `ease_in_out` keep auto-clamped Bezier handles,
    which already ease in and out of each key.
    """
    interp = (interpolation or "bezier").lower()
    ease = (easing or "auto").lower()
    if interp == "constant":
        kp.interpolation = "CONSTANT"
    elif interp == "linear":
        kp.interpolation = "LINEAR"
    elif ease in ("ease_in", "ease_out"):
        kp.interpolation = "QUAD"
        kp.easing = "EASE_IN" if ease == "ease_in" else "EASE_OUT"
    else:
        kp.interpolation = "BEZIER"
        kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"


def set_key_interp(id_data, frames: Iterable[float], interpolation: str | None, easing: str | None,
                   data_path: str | None = None) -> None:
    targets = {round(f, 3) for f in frames}
    for fc in fcurves_of(id_data):
        if data_path is not None and fc.data_path != data_path:
            continue
        for kp in fc.keyframe_points:
            if round(kp.co.x, 3) in targets:
                apply_easing(kp, interpolation, easing)


def set_all_interp(id_data, interpolation: str, data_path: str | None = None, f0: float = -1e9, f1: float = 1e9) -> None:
    for fc in fcurves_of(id_data):
        if data_path is not None and fc.data_path != data_path:
            continue
        for kp in fc.keyframe_points:
            if f0 - 1e-3 <= kp.co.x <= f1 + 1e-3:
                kp.interpolation = interpolation


def window_visibility(obj: bpy.types.Object, f0: int, f1: int, scene_end: int | None = None) -> None:
    """Visible (render + viewport) only inside [f0, f1]; CONSTANT keys."""
    keys = []
    if f0 > 1:
        keys.append((f0 - 1, True))
    keys.append((f0, False))
    if scene_end is None or f1 < scene_end:
        keys.append((f1 + 1, True))
    for frame, hidden in keys:
        obj.hide_render = hidden
        obj.hide_viewport = hidden
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)
    for fc in fcurves_of(obj):
        if fc.data_path in ("hide_render", "hide_viewport"):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def world_location_at(scene: bpy.types.Scene, obj: bpy.types.Object, frame: int) -> Vector:
    scene.frame_set(frame)
    return obj.matrix_world.translation.copy()


def bottom_offset(obj: bpy.types.Object) -> float:
    """Distance from the object's origin down to its lowest vertex (local, unrotated)."""
    if obj.type != "MESH" or not obj.data.vertices:
        return 0.0
    zs = [v.co.z * obj.scale.z for v in obj.data.vertices]
    return max(0.0, -min(zs))
