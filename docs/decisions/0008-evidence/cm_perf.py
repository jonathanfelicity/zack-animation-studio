"""Render-time probe on a comparison .blend (as built / without particle hair / without hair and subdivision).
Run: Blender -b charmorph_sample.blend --python cm_perf.py -- OUTDIR"""
import bpy, time, json, sys
OUT = sys.argv[sys.argv.index("--") + 1]
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x, sc.render.resolution_y = 720, 1280
cam_d = bpy.data.cameras.new("c"); cam = bpy.data.objects.new("c", cam_d); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, -4.2, 0.9); cam.rotation_euler = (1.5708, 0, 0)
res = {}
def r(tag):
    sc.render.filepath = f"{OUT}/cm_perf_{tag}.png"; t = time.time(); bpy.ops.render.render(write_still=True); res[tag] = round(time.time() - t, 2)
r("as_built")
for o in sc.objects:
    for m in o.modifiers:
        if m.type == "PARTICLE_SYSTEM": m.show_render = False
r("no_particle_hair")
for o in sc.objects:
    for m in o.modifiers:
        if m.type == "SUBSURF": m.show_render = False
r("no_hair_no_subdiv")
res["subsurf_levels"] = sorted({m.render_levels for o in sc.objects for m in o.modifiers if m.type == "SUBSURF"})
res["particle_counts"] = [(o.name, ps.settings.count, ps.settings.rendered_child_count if ps.settings.child_type != "NONE" else 0) for o in sc.objects if o.type == "MESH" for ps in o.particle_systems]
res["images"] = sorted((i.name, list(i.size)) for i in bpy.data.images if i.size[0] > 0)
print("PERF", json.dumps(res))
