"""Reference implementation of house VFX recipes (visual-effects-artist).

Status: Phase 2 sample, run headless on Blender 5.2.2 LTS with --selftest (see bottom).
Phase 5 moves these into scripts/blender/vfx/; until then the scene_build pass copies
functions from here. Recipe names match plans/vfx.json `recipe` values.

Implemented: ghost_trail, air_streaks, measure_line, cutaway_plane, rim_atmosphere.
Documented only (references/vfx-recipes.md): regolith_puff, exploded_view, heat_haze,
shockwave, glow, scale_ladder, time_ticker, cross_section.

Conventions
- Times are scene-local seconds (start_s, end_s) plus the scene's first frame and fps,
  exactly like plans/vfx.json effects. to_frame() converts.
- Objects are named <scene>__fx__<name> and live in the FX collection.
- Blender 5.x: Action.fcurves is gone (use channelbags, see fcurves_of); EEVEE bloom
  is gone (glow = emission + compositor Glare node in scene.compositing_node_group);
  Musgrave is gone (Noise texture with noise_type); transparency is
  material.surface_render_method = "BLENDED" | "DITHERED".
- Every recipe is idempotent: it deletes the FX objects it owns before rebuilding.

Run the self-test (builds a test scene, checks every recipe, renders one small EEVEE frame):
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
      --python .claude/skills/visual-effects-artist/scripts/vfx_recipes_sample.py -- --selftest [--out DIR]
"""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

import bpy
from bpy_extras import anim_utils
from mathutils import Vector

HOUSE = {
    "ember_orange": "#FF6A2B",
    "deep_teal": "#0F6E78",
    "graphite": "#1E2126",
    "bone": "#F2EDE4",
    "signal_yellow": "#FFC83D",
    "coral": "#E8735A",
}


# --------------------------------------------------------------------------- helpers
def to_frame(t_s: float, frame_start: int, fps: int) -> float:
    return frame_start + t_s * fps


def hex_rgba(value: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    """sRGB hex -> linear RGBA (Blender colour sockets are linear)."""
    value = value.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(value[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (out[0], out[1], out[2], alpha)


def fx_collection(scene: bpy.types.Scene) -> bpy.types.Collection:
    coll = bpy.data.collections.get("FX")
    if coll is None:
        coll = bpy.data.collections.new("FX")
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    return coll


def fx_name(scene_id: str, name: str) -> str:
    return f"{scene_id}__fx__{name}"


def remove_objects(prefix: str) -> None:
    for obj in [o for o in bpy.data.objects if o.name.startswith(prefix)]:
        bpy.data.objects.remove(obj, do_unlink=True)


def link(obj: bpy.types.Object, scene: bpy.types.Scene) -> bpy.types.Object:
    fx_collection(scene).objects.link(obj)
    return obj


def fcurves_of(id_data) -> list:
    """All F-curves of id_data's action (Blender 4.4+ slotted actions; Action.fcurves is gone)."""
    ad = getattr(id_data, "animation_data", None)
    if ad is None or ad.action is None:
        return []
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(bag.fcurves) if bag else []


def set_constant_interpolation(id_data) -> None:
    for fc in fcurves_of(id_data):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


def emission_material(name: str, color: str, strength: float = 4.0, alpha: float = 1.0) -> bpy.types.Material:
    """Unlit emissive material, optionally transparent (BLENDED render method in EEVEE)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if mat.node_tree is None:  # 5.2 creates node trees by default; use_nodes is deprecated for 6.0
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = hex_rgba(color)
    emit.inputs["Strength"].default_value = strength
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
    return mat


# --------------------------------------------------------------------------- ghost_trail
def ghost_trail(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, start_s: float, end_s: float,
                frame_start: int, fps: int, copies: int = 3, interval_frames: int = 6, color: str = HOUSE["bone"],
                base_alpha: float = 0.45) -> list[bpy.types.Object]:
    """House Ghost Trail: `copies` fading after-images of target at fixed time lags.

    Copies share the target's mesh (linked duplicates), use a transparent emissive material
    and are keyframed per frame from the target's evaluated world matrix k*interval frames
    earlier. Baked keys (not drivers/handlers) render identically in every process.
    """
    prefix = fx_name(scene_id, f"{target.name.split('__')[-1]}_ghost")
    remove_objects(prefix)
    f0 = int(round(to_frame(start_s, frame_start, fps)))
    f1 = int(round(to_frame(end_s, frame_start, fps)))
    # sample the target first (frame_set evaluates its animation)
    samples: dict[int, object] = {}
    for f in range(f0 - copies * interval_frames, f1 + 1):
        scene.frame_set(f)
        samples[f] = target.matrix_world.copy()
    ghosts = []
    for k in range(1, copies + 1):
        ghost = bpy.data.objects.new(f"{prefix}{k}", target.data)
        link(ghost, scene)
        alpha = base_alpha * (1 - (k - 1) / copies)
        _object_material(ghost, emission_material(f"{prefix}{k}_mat", color, strength=1.5, alpha=alpha))
        lag = k * interval_frames
        for f in range(f0, f1 + 1):
            ghost.matrix_world = samples[f - lag]
            ghost.keyframe_insert("location", frame=f)
            ghost.keyframe_insert("rotation_euler", frame=f)
            ghost.keyframe_insert("scale", frame=f)
        # hidden outside the effect window
        ghost.hide_render = True
        ghost.keyframe_insert("hide_render", frame=f0 - 1)
        ghost.hide_render = False
        ghost.keyframe_insert("hide_render", frame=f0)
        ghost.hide_render = True
        ghost.keyframe_insert("hide_render", frame=f1 + 1)
        for fc in fcurves_of(ghost):
            if fc.data_path == "hide_render":
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"
        ghosts.append(ghost)
    scene.frame_set(f0)
    return ghosts


def _object_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    """Assign a material on the object (not the shared mesh) so linked ghosts differ from the hero."""
    if not obj.material_slots:
        obj.data.materials.append(None)  # one empty slot on the shared mesh; the hero's look is unchanged
    for slot in obj.material_slots:
        slot.link = "OBJECT"
        slot.material = mat


# --------------------------------------------------------------------------- air_streaks
def air_streaks(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, start_s: float, end_s: float,
                frame_start: int, fps: int, count: int = 40, radius: float = 0.15, height: float = 0.6,
                speed: float = 1.2, streak_length: float = 0.08, direction: str = "+Z", color: str = HOUSE["bone"],
                seed: int = 7) -> bpy.types.Object:
    """Thin emissive streaks flowing past target, built with Geometry Nodes (no simulation bake).

    Each point's position is a pure function of its index and scene time:
    z = (fract(random + time * speed / height) - 0.5) * height, so any frame renders
    the same in any process. The emitter follows the target (child of it).
    """
    name = fx_name(scene_id, "air_streaks")
    remove_objects(name)
    mesh = bpy.data.meshes.new(name)
    obj = link(bpy.data.objects.new(name, mesh), scene)
    obj.parent = target
    obj.matrix_parent_inverse = target.matrix_world.inverted()
    obj.location = target.matrix_world.translation.copy()
    if direction == "-Z":
        obj.rotation_euler = (math.pi, 0, 0)

    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = ng.nodes
    lk = ng.links
    gin = n.new("NodeGroupInput")
    gout = n.new("NodeGroupOutput")

    def rand(lo: float, hi: float, s: int):
        node = n.new("FunctionNodeRandomValue")
        node.data_type = "FLOAT"
        node.inputs["Min"].default_value = lo
        node.inputs["Max"].default_value = hi
        node.inputs["Seed"].default_value = seed + s
        return node.outputs["Value"]

    def math_node(op: str, a, b=None):
        node = n.new("ShaderNodeMath")
        node.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                node.inputs[i].default_value = v
            else:
                lk.new(v, node.inputs[i])
        return node.outputs["Value"]

    time = n.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    phase = math_node("ADD", rand(0.0, 1.0, 3), math_node("MULTIPLY", time, speed / height))
    z = math_node("MULTIPLY", math_node("SUBTRACT", math_node("FRACT", phase), 0.5), height)
    xyz = n.new("ShaderNodeCombineXYZ")
    lk.new(rand(-radius, radius, 1), xyz.inputs["X"])
    lk.new(rand(-radius, radius, 2), xyz.inputs["Y"])
    lk.new(z, xyz.inputs["Z"])

    points = n.new("GeometryNodePoints")
    points.inputs["Count"].default_value = count
    lk.new(xyz.outputs["Vector"], points.inputs["Position"])
    streak = n.new("GeometryNodeMeshCylinder")
    streak.inputs["Vertices"].default_value = 6
    streak.inputs["Radius"].default_value = 0.0025
    streak.inputs["Depth"].default_value = streak_length
    inst = n.new("GeometryNodeInstanceOnPoints")
    lk.new(points.outputs["Points"], inst.inputs["Points"])
    lk.new(streak.outputs["Mesh"], inst.inputs["Instance"])
    realize = n.new("GeometryNodeRealizeInstances")
    lk.new(inst.outputs["Instances"], realize.inputs["Geometry"])
    setmat = n.new("GeometryNodeSetMaterial")
    setmat.inputs["Material"].default_value = emission_material(name + "_mat", color, strength=2.0, alpha=0.6)
    lk.new(realize.outputs["Geometry"], setmat.inputs["Geometry"])
    lk.new(setmat.outputs["Geometry"], gout.inputs[0])
    del gin  # input geometry is ignored: the emitter mesh is empty

    mod = obj.modifiers.new("AirStreaks", "NODES")
    mod.node_group = ng
    _window_visibility(obj, start_s, end_s, frame_start, fps)
    return obj


def _window_visibility(obj: bpy.types.Object, start_s: float, end_s: float, frame_start: int, fps: int) -> None:
    f0 = int(round(to_frame(start_s, frame_start, fps)))
    f1 = int(round(to_frame(end_s, frame_start, fps)))
    for frame, hidden in ((f0 - 1, True), (f0, False), (f1 + 1, True)):
        obj.hide_render = hidden
        obj.hide_viewport = hidden
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)
    set_constant_interpolation(obj)


# --------------------------------------------------------------------------- measure_line
def measure_line(scene: bpy.types.Scene, scene_id: str, a: tuple[float, float, float], b: tuple[float, float, float],
                 start_s: float, end_s: float, frame_start: int, fps: int, draw_s: float = 0.6,
                 thickness: float = 0.006, tick_length: float = 0.06, color: str = HOUSE["signal_yellow"]) -> bpy.types.Object:
    """House Measure Line: a Signal Yellow dimension line that draws itself from a to b.

    Growth is curve.bevel_factor_end keyed 0 -> 1 over draw_s from start_s (ease-out).
    End ticks pop on when the line arrives. The value label is a separate text object
    built by the scene pass (text needs the registered house font).
    """
    name = fx_name(scene_id, "measure_line")
    remove_objects(name)
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = thickness
    curve.bevel_resolution = 2
    curve.bevel_factor_mapping_end = "SPLINE"
    spline = curve.splines.new("POLY")
    spline.points.add(1)
    spline.points[0].co = (*a, 1.0)
    spline.points[1].co = (*b, 1.0)
    obj = link(bpy.data.objects.new(name, curve), scene)
    obj.data.materials.append(emission_material(name + "_mat", color, strength=3.0))

    f_start = to_frame(start_s, frame_start, fps)
    f_drawn = to_frame(start_s + draw_s, frame_start, fps)
    curve.bevel_factor_end = 0.0
    curve.keyframe_insert("bevel_factor_end", frame=f_start)
    curve.bevel_factor_end = 1.0
    curve.keyframe_insert("bevel_factor_end", frame=f_drawn)
    for fc in fcurves_of(curve):
        for kp in fc.keyframe_points:
            kp.interpolation = "SINE"
            kp.easing = "EASE_OUT"

    direction = (Vector(b) - Vector(a)).normalized()
    side = direction.cross(Vector((0, 1, 0)))
    if side.length < 1e-6:
        side = direction.cross(Vector((1, 0, 0)))
    side.normalize()
    for i, point in enumerate((a, b)):
        tick_curve = bpy.data.curves.new(f"{name}_tick{i + 1}", "CURVE")
        tick_curve.dimensions = "3D"
        tick_curve.bevel_depth = thickness
        sp = tick_curve.splines.new("POLY")
        sp.points.add(1)
        p = Vector(point)
        sp.points[0].co = (*(p - side * tick_length / 2), 1.0)
        sp.points[1].co = (*(p + side * tick_length / 2), 1.0)
        tick = link(bpy.data.objects.new(f"{name}_tick{i + 1}", tick_curve), scene)
        tick.data.materials.append(obj.data.materials[0])
        tick.parent = obj
        appear_s = start_s if i == 0 else start_s + draw_s
        _window_visibility(tick, appear_s, end_s, frame_start, fps)
    _window_visibility(obj, start_s, end_s, frame_start, fps)
    return obj


# --------------------------------------------------------------------------- cutaway_plane
def cutaway_plane(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, start_s: float, end_s: float,
                  frame_start: int, fps: int, axis: str = "Z", sweep_s: float = 1.0, solver: str = "EXACT",
                  cap_color: str = HOUSE["coral"], plane_color: str = HOUSE["deep_teal"]) -> bpy.types.Object:
    """House Cutaway Plane: a glowing Deep Teal plane sweeps down `axis` and removes the part
    of target above it (Boolean DIFFERENCE with a cutter box that follows the plane).

    The cut faces take the cutter's material (material_mode TRANSFER), so the inside reads in
    a contrasting cap colour. EXACT solver is robust on closed meshes; MANIFOLD is faster on
    manifold input (both exist in 5.2; FLOAT is the old FAST solver).
    """
    plane_name = fx_name(scene_id, "cutaway_plane")
    cutter_name = fx_name(scene_id, "cutaway_cutter")
    remove_objects(plane_name)
    remove_objects(cutter_name)
    for m in [m for m in target.modifiers if m.name == "Cutaway"]:
        target.modifiers.remove(m)

    depsgraph = bpy.context.evaluated_depsgraph_get()
    bbox = [target.matrix_world @ Vector(c) for c in target.evaluated_get(depsgraph).bound_box]
    idx = "XYZ".index(axis)
    lo = min(v[idx] for v in bbox)
    hi = max(v[idx] for v in bbox)
    center = sum(bbox, Vector()) / 8
    size = max((max(v[i] for v in bbox) - min(v[i] for v in bbox)) for i in range(3)) * 1.6

    bpy.ops.mesh.primitive_cube_add(size=1.0)
    cutter = bpy.context.active_object
    cutter.name = cutter_name
    for coll in list(cutter.users_collection):
        coll.objects.unlink(cutter)
    link(cutter, scene)
    cutter.scale = (size, size, size)
    cutter.display_type = "WIRE"
    cutter.hide_render = True
    cutter.data.materials.append(emission_material(cutter_name + "_cap", cap_color, strength=0.6))

    bpy.ops.mesh.primitive_plane_add(size=size)
    plane = bpy.context.active_object
    plane.name = plane_name
    for coll in list(plane.users_collection):
        coll.objects.unlink(plane)
    link(plane, scene)
    plane.data.materials.append(emission_material(plane_name + "_mat", plane_color, strength=2.5, alpha=0.35))
    if axis == "X":
        plane.rotation_euler = (0, math.pi / 2, 0)
    elif axis == "Y":
        plane.rotation_euler = (math.pi / 2, 0, 0)

    mod = target.modifiers.new("Cutaway", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    mod.solver = solver
    mod.material_mode = "TRANSFER"

    f0 = to_frame(start_s, frame_start, fps)
    f1 = to_frame(start_s + sweep_s, frame_start, fps)
    margin = (hi - lo) * 0.02
    for frame, cut_level in ((f0, hi + margin), (f1, center[idx])):
        plane_loc = center.copy()
        plane_loc[idx] = cut_level
        plane.location = plane_loc
        cutter_loc = center.copy()
        cutter_loc[idx] = cut_level + size / 2
        cutter.location = cutter_loc
        plane.keyframe_insert("location", frame=frame)
        cutter.keyframe_insert("location", frame=frame)
    _window_visibility(plane, start_s, end_s, frame_start, fps)
    return plane


# --------------------------------------------------------------------------- rim_atmosphere
def rim_atmosphere(scene: bpy.types.Scene, scene_id: str, target: bpy.types.Object, color: str = "#7FB8FF",
                   thickness: float = 0.02, strength: float = 3.0, falloff: float = 3.0) -> bpy.types.Object:
    """Thin glowing atmosphere limb around a planet: a slightly larger shell sphere whose
    emission follows a Fresnel-like rim (Layer Weight Facing ^ falloff) over transparency.

    Cheap in EEVEE (no volume). Pair with a compositor Glare node for bloom, since EEVEE's
    bloom setting no longer exists in 5.x.
    """
    name = fx_name(scene_id, "rim_atmosphere")
    remove_objects(name)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    radius = max(target.evaluated_get(depsgraph).dimensions) / 2
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=radius * (1 + thickness))
    shell = bpy.context.active_object
    shell.name = name
    for coll in list(shell.users_collection):
        coll.objects.unlink(shell)
    link(shell, scene)
    bpy.ops.object.shade_smooth()
    shell.parent = target
    shell.matrix_parent_inverse = target.matrix_world.inverted()
    shell.location = target.matrix_world.translation.copy()

    mat = bpy.data.materials.new(name + "_mat")
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    rim = nt.nodes.new("ShaderNodeMath")  # Facing is 0 toward the camera, 1 at the limb
    rim.operation = "POWER"
    nt.links.new(lw.outputs["Facing"], rim.inputs[0])
    rim.inputs[1].default_value = falloff
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = hex_rgba(color)
    emit.inputs["Strength"].default_value = strength
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(rim.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    shell.data.materials.append(mat)
    return shell


# --------------------------------------------------------------------------- self-test
def _selftest(out_dir: Path) -> int:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start, scene.frame_end = 1, 120
    fps, f_start = 30, 1
    results: dict[str, str] = {}
    failures: list[str] = []

    def check(name: str, cond: bool, detail: str) -> None:
        results[name] = ("ok " if cond else "FAIL ") + detail
        if not cond:
            failures.append(name)

    # hero: a falling 'feather' (cube) keyed from z=2 to z=0 over 2 s
    bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0, 0, 2))
    feather = bpy.context.active_object
    feather.name = "s02__prop__feather"
    feather.keyframe_insert("location", frame=1)
    feather.location.z = 0.0
    feather.keyframe_insert("location", frame=61)
    for fc in fcurves_of(feather):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

    ghosts = ghost_trail(scene, "s02", feather, 0.5, 2.0, f_start, fps, copies=3, interval_frames=6)
    scene.frame_set(40)
    z_target = feather.matrix_world.translation.z
    z_g1 = ghosts[0].matrix_world.translation.z
    scene.frame_set(34)
    z_target_lag = feather.matrix_world.translation.z
    check("ghost_trail", len(ghosts) == 3 and abs(z_g1 - z_target_lag) < 1e-4 and z_g1 > z_target and not ghosts[0].hide_render,
          f"3 ghosts; ghost1 z at f40 = target z at f34 ({z_g1:.3f} vs {z_target_lag:.3f})")
    scene.frame_set(200)
    check("ghost_trail_window", ghosts[0].hide_render, "ghosts hidden after the effect window")

    streaks = air_streaks(scene, "s02", feather, 0.5, 3.0, f_start, fps, count=40)
    dg = bpy.context.evaluated_depsgraph_get()
    scene.frame_set(20)
    dg.update()
    me1 = streaks.evaluated_get(dg).to_mesh()
    verts1 = len(me1.vertices)
    z1 = sum(v.co.z for v in me1.vertices) / max(1, verts1)
    streaks.evaluated_get(dg).to_mesh_clear()
    scene.frame_set(27)
    dg.update()
    me2 = streaks.evaluated_get(dg).to_mesh()
    z2 = sum(v.co.z for v in me2.vertices) / max(1, len(me2.vertices))
    streaks.evaluated_get(dg).to_mesh_clear()
    check("air_streaks", verts1 == 40 * 12 and abs(z1 - z2) > 1e-4, f"{verts1} verts (40 streaks x 12); mean z moves {z1:.3f} -> {z2:.3f}")

    line = measure_line(scene, "s04", (0.3, 0, 0), (0.3, 0, 2), 0.25, 2.65, f_start, fps, draw_s=0.6)
    scene.frame_set(int(to_frame(0.25, f_start, fps)))
    b0 = line.data.bevel_factor_end
    scene.frame_set(int(to_frame(0.25 + 0.6, f_start, fps)) + 1)
    b1 = line.data.bevel_factor_end
    check("measure_line", b0 < 0.01 and b1 > 0.99 and len(line.children) == 2, f"bevel_factor_end {b0:.2f} -> {b1:.2f}; 2 end ticks")

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(2, 0, 1))
    body = bpy.context.active_object
    body.name = "s03__prop__planet"
    verts_before = len(body.data.vertices)
    plane = cutaway_plane(scene, "s03", body, 0.2, 2.5, f_start, fps, axis="Z", sweep_s=1.0)
    scene.frame_set(int(to_frame(1.4, f_start, fps)))
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    max_z = max((body.matrix_world @ v.co).z for v in me.vertices)
    n_after = len(me.vertices)
    ev.to_mesh_clear()
    check("cutaway_plane", max_z <= 1.0 + 1e-3 and n_after != verts_before and abs(plane.location.z - 1.0) < 1e-3,
          f"top of sphere clipped to z={max_z:.3f} (plane at {plane.location.z:.3f}); {verts_before} -> {n_after} verts")

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, location=(1.0, 0, 0.35))
    earth = bpy.context.active_object
    earth.name = "s04__prop__earth"
    earth.data.materials.append(emission_material("earth_test_mat", HOUSE["deep_teal"], strength=0.4))
    shell = rim_atmosphere(scene, "s04", earth)
    linked = shell.active_material and any(l.to_socket.name == "Surface" for l in shell.active_material.node_tree.links)
    check("rim_atmosphere", bool(linked) and shell.active_material.surface_render_method == "BLENDED" and abs(shell.dimensions.x / earth.dimensions.x - 1.02) < 0.01,
          f"shell {shell.dimensions.x:.3f} m around {earth.dimensions.x:.3f} m body; BLENDED rim material")

    names_ok = all(o.name.startswith(("s02__fx__", "s03__fx__", "s04__fx__")) for o in bpy.data.collections["FX"].all_objects)
    check("naming", names_ok, "every FX object is <scene>__fx__<name> in the FX collection")

    # API facts this file relies on (Blender 5.2)
    check("api_facts", not hasattr(bpy.types.Action, "fcurves") and hasattr(scene, "compositing_node_group"),
          "Action.fcurves absent; scene.compositing_node_group present")

    # one small EEVEE render proves the materials and node trees compile
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("s00__cam__test", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (1.1, -7.5, 1.1)
    cam.rotation_euler = (math.radians(88), 0, 0)
    scene.camera = cam
    light = bpy.data.objects.new("s00__light__key", bpy.data.lights.new("key", "SUN"))
    scene.collection.objects.link(light)
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 180, 320
    scene.render.resolution_percentage = 100
    scene.eevee.taa_render_samples = 4
    scene.frame_set(40)
    out_dir.mkdir(parents=True, exist_ok=True)
    still = out_dir / "vfx_selftest_f040.png"
    scene.render.filepath = str(still)
    bpy.ops.render.render(write_still=True)
    check("render", still.is_file() and still.stat().st_size > 0, f"EEVEE frame written: {still}")

    for name, line_text in results.items():
        print(f"  {name:<20} {line_text}")
    if failures:
        print("SELFTEST_FAIL", ", ".join(failures))
        return 1
    print("SELFTEST_OK", len(results), "checks")
    return 0


if __name__ == "__main__" and ("--selftest" in sys.argv or "--self-test" in sys.argv):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else Path(tempfile.mkdtemp(prefix="vfx-selftest-"))
    code = _selftest(out)
    sys.stdout.flush()
    sys.exit(code)
