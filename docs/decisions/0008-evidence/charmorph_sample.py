"""Comparison build: the same sample character (Theo spec: male, late 20s, slightly lanky, narrow
shoulders, 1.78 m) with CharMorph 0.4.0 (downloader branch 1df2cc5) + Vitruvian 1.6.1, headless.

Run: Blender --background --factory-startup --python charmorph_sample.py -- OUTDIR
Writes OUTDIR/charmorph_sample.blend and OUTDIR/charmorph_metrics.json.
Uses only CharMorph's own controls (morph sliders, finalize with its Rigify rig and expressions),
the counterpart of mpfb_sample.py before the studio layer.
"""
import json
import resource
import sys
import time
import traceback

import addon_utils
import bpy

OUT = sys.argv[sys.argv.index("--") + 1]
T0 = time.time()
metrics = {"generator": "CharMorph", "steps": {}, "notes": [], "errors": []}


def step(name, t):
    metrics["steps"][name] = round(time.time() - t, 2)


addon_utils.enable("rigify", default_set=True)
mod = addon_utils.enable("CharMorph", default_set=True)
metrics["charmorph_version"] = ".".join(str(v) for v in addon_utils.module_bl_info(mod)["version"])
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
wm = bpy.context.window_manager
ui = wm.charmorph_ui

# 1. import the base character
t = time.time()
ui.base_model = "Vitruvian"
ui.tex_downscale = "2K"
r = bpy.ops.charmorph.import_char()
metrics["import_result"] = list(r)
char = bpy.context.view_layer.objects.active
step("import", t)

# 2. morph to the sample spec with CharMorph's sliders
t = time.time()
targets = {"Gender_Male": 1.0, "BodyType_EctoMorph": 0.35, "BodyType_Lean": 0.3,
           "Shoulders_ShoulderWidth": -0.25, "Hands_Size": 0.3, "Eyes_Size": 0.3}
applied = {}
for name, val in targets.items():
    prop = "prop_" + name
    if hasattr(wm, "charmorphs") and hasattr(wm.charmorphs, prop):
        setattr(wm.charmorphs, prop, val)
        applied[name] = val
    else:
        metrics["notes"].append(f"morph not found: {name}")
metrics["morphs_applied"] = applied
bpy.context.view_layer.update()
step("morph", t)

# 3. hair (particle hair from the Vitruvian library)
t = time.time()
try:
    ui.hair_style = "SlickedBack"
    r = bpy.ops.charmorph.hair_create()
    metrics["hair_result"] = list(r)
except Exception as e:  # report, keep going: hair is not essential to the comparison
    metrics["errors"].append(f"hair: {e}")
step("hair", t)

# 4. finalize: apply morphs, expressions for character + assets, Rigify rig (CharMorph's modified metarig)
t = time.time()
bpy.context.view_layer.objects.active = char
ui.fin_morph = "AL"
ui.fin_expressions = "CA"
ui.fin_rig = True
ui.rig = "rigify"
ui.fin_subdivision = "RO"
try:
    r = bpy.ops.charmorph.finalize()
    metrics["finalize_result"] = list(r)
except Exception:
    metrics["errors"].append("finalize: " + traceback.format_exc()[-1500:])
step("finalize", t)

# 5. measurements
rig = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
metrics["rig_bones"] = len(rig.data.bones) if rig else 0
metrics["deform_bones"] = sum(1 for b in rig.data.bones if b.use_deform) if rig else 0
metrics["face_controls"] = sum(1 for b in rig.data.bones if b.name.startswith(
    ("lip", "brow", "lid", "jaw", "nose", "cheek", "chin", "teeth", "tongue"))) if rig else 0
metrics["rig_is_generated_rigify"] = bool(rig and rig.data.get("rig_id"))
me = char.data
metrics["body_verts"] = len(me.vertices)
metrics["body_faces"] = len(me.polygons)
metrics["body_quads"] = sum(1 for p in me.polygons if len(p.vertices) == 4)
keys = [k.name for k in me.shape_keys.key_blocks] if me.shape_keys else []
metrics["shape_keys"] = len(keys) - 1 if keys else 0
metrics["shape_key_sample"] = keys[1:12]
metrics["arkit_named_keys"] = sum(1 for k in keys if k in ("eyeBlinkLeft", "jawOpen", "mouthSmileLeft"))
metrics["scene_verts"] = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH")
dg = bpy.context.evaluated_depsgraph_get()
ev = char.evaluated_get(dg)
zs = [(ev.matrix_world @ v.co).z for v in ev.data.vertices]
metrics["height_m"] = round(max(zs) - min(zs), 3)
metrics["materials"] = sorted({s.material.name for o in bpy.data.objects if o.type == "MESH"
                               for s in o.material_slots if s.material})
metrics["objects"] = sorted(f"{o.name} ({o.type})" for o in bpy.data.objects)
metrics["particle_systems"] = sum(len(o.particle_systems) for o in bpy.data.objects if o.type == "MESH")
metrics["armature_modifiers"] = [(o.name, m.object.name if m.object else None) for o in bpy.data.objects
                                 if o.type == "MESH" for m in o.modifiers if m.type == "ARMATURE"]
metrics["total_s"] = round(time.time() - T0, 2)
metrics["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024, 1)
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/charmorph_sample.blend")
json.dump(metrics, open(f"{OUT}/charmorph_metrics.json", "w"), indent=1)
print("METRICS", json.dumps(metrics))
