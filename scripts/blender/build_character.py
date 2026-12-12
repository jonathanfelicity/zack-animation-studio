"""Build a reusable character asset from its library entry, headless:
assets/characters/<id>/character.json (build block) -> assets/characters/<id>/<id>.blend
                                                       assets/characters/<id>/build_report.json
                                                       assets/characters/<id>/renders/*.jpg|png

    uv run scripts/blender/build_character.py --id theo            (launches Blender, then makes contact sheets)
    /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python-exit-code 1 \
        --python scripts/blender/build_character.py -- --id theo   (the build itself)

Generator: MPFB 2 (docs/decisions/0008-character-generator.md). Steps: base human -> house proportions
(stylise before rigging) -> Rigify metarig -> face parts and wardrobe fitted and weighted -> ARKit units
-> studio expression keys -> Rigify rig -> sculpted hair mass -> house materials and palette wardrobe
-> retargeted clips -> asset collection, saved -> review renders -> report.

Exit codes: 0 ok (warnings allowed), 1 build failed (report written), 2 bad arguments or missing input.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
HOUSE = {  # character-designer/references/design-language.md §1, adult at 1.78 m; tolerance in metres
    "head_height_m": (0.27, 0.02), "hand_length_m": (0.21, 0.02), "shoulder_width_m": (0.44, 0.03),
    "hip_height_m": (0.87, 0.04), "eye_width_m": (0.036, 0.004),
}

try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="build_character.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--id", required=True, help="library id: assets/characters/<id>/character.json")
    ap.add_argument("--no-renders", action="store_true", help="skip the review renders")
    ap.add_argument("--out", help="output folder (default assets/characters/<id>/)")
    ap.add_argument("--blender", default=BLENDER)
    return ap.parse_args(argv)


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ----------------------------------------------------------------------------------------------- in Blender
def build(args) -> int:
    import bpy
    from charbuild import (assetize, expressions, hair, materials, mpfb_gen, renders, retarget, spec, stylise,
                           wardrobe)

    out = Path(args.out).resolve() if args.out else ROOT / "assets" / "characters" / args.id
    report = {"id": args.id, "started_at": _now(), "status": "failed", "steps": {}, "warnings": [], "checks": {}}
    t_all = time.time()

    def step(name, fn, *a, **kw):
        t = time.time()
        r = fn(*a, **kw)
        report["steps"][name] = round(time.time() - t, 2)
        return r

    try:
        doc, build_spec, sha = spec.load(args.id)
    except (spec.SpecError, FileNotFoundError, json.JSONDecodeError) as e:
        print(f"build_character: {e}", file=sys.stderr)
        return 2
    report["spec_sha256"] = sha
    app = doc["appearance"]
    try:
        report["generator"] = {"name": "MPFB", "version": mpfb_gen.enable(), "blender": bpy.app.version_string}
        if report["generator"]["version"] not in mpfb_gen.TESTED:
            report["warnings"].append(f"MPFB {report['generator']['version']} is not a tested version "
                                      f"({', '.join(mpfb_gen.TESTED)})")
        sc = bpy.context.scene
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        sc.render.fps = 30
        sc.unit_settings.system = "METRIC"

        body_spec = build_spec["body"]
        bm = step("base_human", mpfb_gen.base_human, body_spec, spec.age_to_macro(body_spec["age_years"]))
        tmp = mpfb_gen.add_rig(bm, "default")
        report["proportions"] = step("stylise", stylise.apply, bm, tmp, build_spec["stylise"], app["height_m"])
        meta = step("metarig", mpfb_gen.add_rig, bm, "rigify.human")

        t = time.time()
        face = build_spec["face"]
        parts = {}
        for key, (folder, kind, mat_type) in mpfb_gen.BODYPART_KINDS.items():
            if face.get(key):
                parts[key] = mpfb_gen.add_asset(bm, folder, face[key], kind, mat_type)
                parts[key]["studio_asset"] = face[key]
        hair_spec = build_spec["hair"]
        if hair_spec["style"] == "asset":
            parts["hair"] = mpfb_gen.add_asset(bm, "hair", hair_spec["asset"], "Hair")
        worn = {}
        for wid, w in build_spec["wardrobes"].items():
            worn[wid] = []
            for a in w["assets"]:
                obj = mpfb_gen.add_asset(bm, "clothes", a["mpfb"], "Clothes")
                obj["studio_asset"] = a["mpfb"]
                worn[wid].append(obj)
        report["steps"]["fit_parts"] = round(time.time() - t, 2)
        if "eyelashes" in parts:
            report["proportions"]["eye_width_m"] = stylise.eye_width(parts["eyelashes"])

        t = time.time()
        recipes = spec.expression_recipes()
        units = mpfb_gen.load_face_units(bm)
        body_keys = expressions.bake(bm, recipes, require_units=True)
        mpfb_gen.copy_face_units_to_children(bm)
        child_keys = {}
        for obj in list(parts.values()) + [o for objs in worn.values() for o in objs]:
            made = expressions.bake(obj, recipes, require_units=False)
            if made:
                expressions.drive_from(obj, bm, made)
                child_keys[obj.get("studio_asset", obj.name)] = sorted(made)
        if not face.get("keep_arkit_units"):
            for obj in [bm] + list(parts.values()) + [o for objs in worn.values() for o in objs]:
                expressions.drop_units(obj, units)
        report["face"] = {"arkit_units_loaded": len(units), "studio_keys": body_keys, "child_keys": child_keys,
                          "arkit_units_kept": bool(face.get("keep_arkit_units"))}
        report["steps"]["expressions"] = round(time.time() - t, 2)

        rig = step("rigify_generate", mpfb_gen.generate_rigify, meta, f"{args.id}__rig")
        fixed = 0
        for o in bpy.data.objects:
            if o.type != "MESH":
                continue
            arms = [m for m in o.modifiers if m.type == "ARMATURE"]
            for m in arms[1:]:
                o.modifiers.remove(m)
                fixed += 1
            if arms and arms[0].object != rig:
                arms[0].object = rig
        report["rig"] = {"bones": len(rig.data.bones), "deform": sum(b.use_deform for b in rig.data.bones),
                         "duplicate_armature_modifiers_removed": fixed}

        t = time.time()
        named = {"body": bm, **{k: v for k, v in parts.items()}}
        if hair_spec["style"] == "mass":
            named["hair"] = hair.grow_mass(bm, rig, "DEF-spine.006", hair_spec, f"{args.id}__hair")
        report["steps"]["hair"] = round(time.time() - t, 2)

        t = time.time()
        materials.skin(bm, args.id, app["skin_tone"])
        if "eyes" in parts:
            materials.eyes(parts["eyes"], args.id, app["eye_color"])
        hair_hex = app["hair"]["color"]
        if "eyebrows" in parts:
            materials.alpha_card(parts["eyebrows"], args.id, "brows", hair_hex)
        if "eyelashes" in parts:
            materials.alpha_card(parts["eyelashes"], args.id, "lashes", "#16100C")
        if "teeth" in parts:
            materials.flat(parts["teeth"], args.id, "teeth", "#E9E1D0", 0.3, 0.05)
        if "tongue" in parts:
            materials.flat(parts["tongue"], args.id, "tongue", "#B0545A", 0.45, 0.1)
        if hair_spec["style"] == "mass":
            materials.hair(named["hair"], args.id, hair_hex)
        report["wardrobes"] = {}
        for wid, w in build_spec["wardrobes"].items():
            report["wardrobes"][wid] = []
            for obj, a in zip(worn[wid], w["assets"]):
                if a.get("recolour"):
                    r = wardrobe.recolour(obj, a["recolour"], args.id, wid, a["mpfb"])
                    report["wardrobes"][wid].append(r)
                    if r["unmatched_faces"]:
                        report["warnings"].append(f"{wid}/{a['mpfb']}: {r['unmatched_faces']} faces matched no "
                                                  "recolour rule")
        missing_wardrobes = [w["id"] for w in app["wardrobes"] if w["id"] not in build_spec["wardrobes"]]
        if missing_wardrobes:
            report["warnings"].append(f"wardrobes in the spec but not built: {missing_wardrobes}")
        report["steps"]["materials"] = round(time.time() - t, 2)

        t = time.time()
        actions, clip_report = {}, {}
        by_source = {}
        for c in build_spec["clips"]:
            by_source.setdefault(c["source"], []).append(c)
        for mesh in bpy.data.objects:
            if mesh.type == "MESH":
                for m in mesh.modifiers:
                    m.show_viewport = False
        for source, clips in by_source.items():
            rel, map_rel, src_fps = spec.CLIP_SOURCES[source]
            path = ROOT / rel
            if not path.is_file():
                raise FileNotFoundError(f"clip source missing: {rel}")
            src, imported = retarget.import_source(str(path))
            bmap = spec.retarget_map(map_rel)
            names = {a.name: a for a in imported}
            for c in clips:
                if c["action"] not in names:
                    raise KeyError(f"clip {c['id']}: action {c['action']!r} not in {rel}")
                act, rep = retarget.retarget(src, names[c["action"]], rig, bmap, f"{args.id}__{c['id']}",
                                             src_fps, 30, c.get("loop", False))
                act["studio_clip_source"] = source
                actions[c["id"]] = act
                clip_report[c["id"]] = {"source": source, "action": c["action"], "map": map_rel, **rep}
            retarget.cleanup_source(src, imported)
        for mesh in bpy.data.objects:
            if mesh.type == "MESH":
                for m in mesh.modifiers:
                    if not (m.type == "MASK" and m.name.startswith("Delete.")):
                        m.show_viewport = True
        assetize.set_wardrobe_masks(bm, worn, app["default_wardrobe"])
        for cid, act in actions.items():
            clip_report[cid]["feet"] = retarget.ground_check(rig, act)
        report["clips"] = clip_report
        report["steps"]["retarget"] = round(time.time() - t, 2)

        t = time.time()
        coll = assetize.organise(args.id, rig, named, worn, app["default_wardrobe"], sc)
        rig["studio_character"] = args.id
        rig["studio_spec_sha256"] = sha
        rig["studio_generator"] = f"MPFB {report['generator']['version']}"
        rig["studio_expression_keys"] = ",".join(sorted(body_keys))
        rig["studio_clips"] = ",".join(f"{cid}={a.name}" for cid, a in actions.items())
        assetize.mark_asset(coll, args.id, f"{doc['name']}: {doc['archetype']}. Built from character.json by "
                            "scripts/blender/build_character.py.", ["character", "rigify", "studio"])
        report["textures"] = assetize.localise_textures(out)
        blend = out / f"{args.id}.blend"
        assetize.save(blend)
        report["steps"]["save"] = round(time.time() - t, 2)
        report["outputs"] = {"blend": str(blend.relative_to(ROOT)) if blend.is_relative_to(ROOT) else str(blend),
                             "collection": coll.name, "rig": rig.name,
                             "objects": sorted(o.name for o in coll.all_objects),
                             "actions": {cid: a.name for cid, a in actions.items()}}
        report["counts"] = {
            "body_verts": len(bm.data.vertices),
            "scene_verts": sum(len(o.data.vertices) for o in coll.all_objects if o.type == "MESH"),
            "blend_mb": round(blend.stat().st_size / 1e6, 1),
        }
        for k, (target, tol) in HOUSE.items():
            v = report["proportions"].get(k)
            ok = v is not None and abs(v - target) <= tol
            report["checks"][k] = {"measured": v, "house": target, "tolerance": tol, "ok": ok}
            if not ok:
                report["warnings"].append(f"{k} {v} vs house {target} ± {tol}")
        expected = set(doc["rig"].get("shape_keys", []))
        report["checks"]["expression_keys"] = {"missing": sorted(expected - set(body_keys)), "ok": expected <= set(body_keys)}
        if not args.no_renders:
            for old in (out / "renders").glob("*") if (out / "renders").is_dir() else []:
                old.unlink()
            face_keys = [k for k in recipes if not k.startswith("vis_")]
            report["renders"] = step("renders", renders.render_all, coll, rig, bm, face_keys, actions,
                                     out / "renders")
        report["status"] = "ok"
        return_code = 0
    except Exception:
        report["error"] = traceback.format_exc()
        print(report["error"], file=sys.stderr)
        return_code = 1
    report["total_s"] = round(time.time() - t_all, 2)
    report["finished_at"] = _now()
    out.mkdir(parents=True, exist_ok=True)
    (out / "build_report.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(f"build_character: {report['status']} in {report['total_s']} s -> {out / 'build_report.json'}")
    return return_code


# --------------------------------------------------------------------------------------- outside Blender
def contact_sheets(out: Path) -> list[str]:
    """Turnaround, expression, silhouette and clip sheets (ffmpeg), then drop the single frames."""
    r = out / "renders"
    made = []

    def sheet(name, files, cols, scale_h):
        files = [f for f in files if f.is_file()]
        if not files:
            return
        rows = [files[i:i + cols] for i in range(0, len(files), cols)]
        inputs, filt, row_labels = [], [], []
        for f in files:
            inputs += ["-i", str(f)]
        idx = 0
        for ri, row in enumerate(rows):
            chain = "".join(f"[s{idx + j}]" for j in range(len(row)))
            for j in range(len(row)):
                filt.append(f"[{idx + j}]scale=-2:{scale_h}[s{idx + j}]")
            pad = cols - len(row)
            if pad:
                for p in range(pad):
                    filt.append(f"color=c=0x52575E:s=16x{scale_h}:d=1[p{ri}_{p}]")
                    chain += f"[p{ri}_{p}]"
            n = len(row) + pad
            filt.append(f"{chain}hstack={n}[r{ri}]" if n > 1 else f"{chain}copy[r{ri}]")
            idx += len(row)
        rows_chain = "".join(f"[r{i}]" for i in range(len(rows)))
        filt.append(f"{rows_chain}vstack={len(rows)}[o]" if len(rows) > 1 else f"{rows_chain}copy[o]")
        dst = r / name
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(filt),
                        "-map", "[o]", "-frames:v", "1", "-q:v", "4", str(dst)], check=True)
        made.append(dst.name)

    sheet("turnaround_sheet.jpg", [r / f"turnaround_{n}.png" for n in ("front", "threeq", "side", "back")], 4, 960)
    faces = sorted(r.glob("face_*.png"), key=lambda p: (p.stem != "face_neutral", p.stem))
    sheet("expressions_sheet.jpg", faces, 6, 400)
    sheet("silhouette_sheet.png", sorted(p for p in r.glob("silhouette_*.png") if p.stem != "silhouette_sheet"), 3, 128)
    sheet("clips_sheet.jpg", sorted(r.glob("clip_*.png")), 3, 640)
    singles = [*r.glob("turnaround_*.png"), *r.glob("face_*.png"), *r.glob("clip_*.png"), *r.glob("silhouette_*.png")]
    for f in singles:
        if not f.stem.endswith("_sheet"):
            f.unlink()
    return made


def main(argv) -> int:
    args = parse_args(argv)
    if IN_BLENDER:
        return build(args)
    out = Path(args.out).resolve() if args.out else ROOT / "assets" / "characters" / args.id
    if not (ROOT / "assets" / "characters" / args.id / "character.json").is_file():
        print(f"build_character: no library entry assets/characters/{args.id}/character.json", file=sys.stderr)
        return 2
    cmd = [args.blender, "--background", "--factory-startup", "--python-exit-code", "1", "--python", __file__,
           "--", *argv]
    rc = subprocess.run(cmd).returncode
    rep = out / "build_report.json"
    if rc == 0 and not args.no_renders and (out / "renders").is_dir():
        sheets = contact_sheets(out)
        data = json.loads(rep.read_text())
        data["sheets"] = sheets
        rep.write_text(json.dumps(data, indent=1) + "\n")
    if rep.is_file():
        data = json.loads(rep.read_text())
        print(f"status {data['status']}; warnings {len(data.get('warnings', []))}; report {rep}")
    return rc


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    code = main(argv)
    if IN_BLENDER:
        sys.exit(code)
    raise SystemExit(code)
