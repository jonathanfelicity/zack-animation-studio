"""Runs INSIDE Blender. Builds a synthetic test scene for render tests and preset benchmarks.

    Blender --background --factory-startup --python scripts/rendering/bench_scene.py -- \
        --out <file.blend> [--frames 48] [--size 1080x1920] [--kind simple|bench] [--black]

simple : ground, one animated cube, sun, camera. Seconds to render; used by the unit tests.
bench  : closer to a house-style shot: displaced procedural ground, 40 instanced rocks, a
         character-sized capsule with a rim light, sky texture world, AgX - Punchy. Used by
         benchmark.py to measure seconds per frame for each preset on this machine.
--black: no lights and a black world (to test black-frame detection).
The scene follows the media contract: frame range 1..N, 30 fps, base resolution at 100%.
It is a test fixture, not a production scene (those come from scripts/blender/build_scene.py).
"""
from __future__ import annotations

import math
import sys

import bpy


def _args() -> dict:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"frames": 48, "size": "1080x1920", "kind": "simple", "black": False, "out": None}
    i = 0
    while i < len(argv):
        key = argv[i]
        if key == "--black":
            opts["black"] = True
            i += 1
            continue
        opts[key.lstrip("-")] = argv[i + 1]
        i += 2
    if not opts["out"]:
        print("usage: -- --out file.blend [--frames N] [--size WxH] [--kind simple|bench] [--black]")
        sys.exit(2)
    opts["frames"] = int(opts["frames"])
    w, h = opts["size"].lower().split("x")
    opts["width"], opts["height"] = int(w), int(h)
    return opts


def _mat(name: str, rgb: tuple[float, float, float], rough: float = 0.6):
    m = bpy.data.materials.new(name)
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*rgb, 1.0)
    return m


def _world(scene, black: bool, sky: bool) -> None:
    world = bpy.data.worlds.new("bench_world")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    bg = nodes.get("Background") or nodes.new("ShaderNodeBackground")
    out = nodes.get("World Output") or nodes.new("ShaderNodeOutputWorld")
    if black:
        bg.inputs["Color"].default_value = (0, 0, 0, 1)
        bg.inputs["Strength"].default_value = 0
        world.color = (0, 0, 0)
    elif sky:
        tex = nodes.new("ShaderNodeTexSky")
        tex.sky_type = "HOSEK_WILKIE"
        links.new(tex.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.6
    else:
        bg.inputs["Color"].default_value = (0.05, 0.06, 0.08, 1)
        world.color = (0.05, 0.06, 0.08)
    links.new(bg.outputs["Background"], out.inputs["Surface"])


def build(opts: dict) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end = 1, opts["frames"]
    scene.render.resolution_x, scene.render.resolution_y = opts["width"], opts["height"]
    scene.render.resolution_percentage = 100
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    bench = opts["kind"] == "bench"
    _world(scene, opts["black"], sky=bench)

    bpy.ops.mesh.primitive_plane_add(size=40)
    ground = bpy.context.active_object
    ground.name = "s00__env__ground"
    ground.data.materials.append(_mat("ground", (0.32, 0.30, 0.27), 0.9))
    if bench:
        sub = ground.modifiers.new("subdiv", "SUBSURF")
        sub.subdivision_type = "SIMPLE"
        sub.levels = sub.render_levels = 6
        tex = bpy.data.textures.new("ground_noise", "CLOUDS")
        tex.noise_scale = 2.5
        disp = ground.modifiers.new("disp", "DISPLACE")
        disp.texture = tex
        disp.strength = 0.6
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.35)
        rock = bpy.context.active_object
        rock.name = "s00__env__rock"
        rock.data.materials.append(_mat("rock", (0.45, 0.43, 0.40), 0.8))
        for i in range(40):
            dup = bpy.data.objects.new(f"s00__env__rock_{i:02d}", rock.data)  # linked duplicates share one mesh
            scene.collection.objects.link(dup)
            ang = i * 2.399963
            r = 2.5 + (i % 7) * 1.4
            dup.location = (math.cos(ang) * r, 6 + math.sin(ang) * r, 0.1)
            dup.scale = (1 + (i % 3) * 0.6,) * 3
        bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=1.4, location=(0.8, 1.5, 1.0))
        body = bpy.context.active_object
        body.name = "s00__char__capsule"
        body.data.materials.append(_mat("jacket", (1.0, 0.145, 0.025), 0.5))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, location=(0.8, 1.5, 1.95))
        bpy.context.active_object.name = "s00__char__head"

    bpy.ops.mesh.primitive_cube_add(size=0.6, location=(-1.5, 0, 0.6))
    cube = bpy.context.active_object
    cube.name = "s00__prop__cube"
    cube.data.materials.append(_mat("prop", (0.9, 0.85, 0.75), 0.4))
    cube.keyframe_insert("location", frame=1)
    cube.keyframe_insert("rotation_euler", frame=1)
    cube.location.x = 1.5
    cube.rotation_euler.z = math.pi
    cube.keyframe_insert("location", frame=opts["frames"])
    cube.keyframe_insert("rotation_euler", frame=opts["frames"])

    if not opts["black"]:
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy = 3.0
        sun.color = (1.0, 0.93, 0.85)
        sun_obj = bpy.data.objects.new("s00__light__key", sun)
        sun_obj.rotation_euler = (math.radians(50), 0, math.radians(35))
        scene.collection.objects.link(sun_obj)
        if bench:
            rim = bpy.data.lights.new("rim", "AREA")
            rim.energy = 400
            rim.size = 2
            rim.color = (0.6, 0.85, 0.9)
            rim_obj = bpy.data.objects.new("s00__light__rim", rim)
            rim_obj.location = (2, 5, 3)
            rim_obj.rotation_euler = (math.radians(-60), 0, math.radians(160))
            scene.collection.objects.link(rim_obj)

    cam = bpy.data.cameras.new("cam")
    cam.lens = 35
    cam_obj = bpy.data.objects.new("s00__cam__main", cam)
    cam_obj.location = (0, -7, 2.2)
    cam_obj.rotation_euler = (math.radians(80), 0, 0)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    bpy.context.preferences.filepaths.save_version = 0  # no .blend1 backups
    bpy.ops.wm.save_as_mainfile(filepath=opts["out"])
    print(f"BENCH_SCENE_SAVED {opts['out']}")


build(_args())
