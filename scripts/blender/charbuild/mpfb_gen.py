"""MPFB 2 adapter. Every call into MPFB's Python services lives here, so a future MPFB change (or the
CharMorph alternative) touches one file. Written against MPFB 2.0.18 on Blender 5.2.2.

MPFB facts this relies on (read from its source, 2026-12-12):
- add_mhclo_asset(set_up_rigging=True) parents an asset to the nearest skeleton of the basemesh and
  interpolates its weights; with no skeleton it only parents to the basemesh. So the metarig is added
  first and body parts / clothes after it.
- generate_rigify_rig() re-targets every child mesh of the metarig to the generated rig (DEF- groups).
- FaceService.interpolate_targets() copies only ARKit / viseme-named keys to child meshes.
"""
from __future__ import annotations

import importlib
import sys

import addon_utils

MODULE = "bl_ext.user_default.mpfb"
TESTED = ("2.0.18",)

BODYPART_KINDS = {  # build.face key -> (MPFB asset folder, asset_type, material_type)
    "eyes": ("eyes", "Eyes", "MAKESKIN"),  # textured; the procedural eye group rendered blank white in EEVEE
    "eyebrows": ("eyebrows", "Eyebrows", "MAKESKIN"),
    "eyelashes": ("eyelashes", "Eyelashes", "MAKESKIN"),
    "teeth": ("teeth", "Teeth", "MAKESKIN"),
    "tongue": ("tongue", "Tongue", "MAKESKIN"),
}


class GeneratorMissing(RuntimeError):
    pass


def enable() -> str:
    """Enable MPFB and Rigify; return the MPFB version string."""
    mod = addon_utils.enable(MODULE, default_set=True)
    if mod is None or MODULE not in sys.modules:
        raise GeneratorMissing("MPFB 2 is not installed (Blender extension repo user_default). Install it from "
                               "extensions.blender.org, see docs/decisions/0008-character-generator.md")
    addon_utils.enable("rigify", default_set=True)
    return ".".join(str(v) for v in addon_utils.module_bl_info(sys.modules[MODULE])["version"])


def _svc():
    return importlib.import_module(MODULE + ".services")


def base_human(body: dict, age_macro: float):
    s = _svc()
    macro = s.TargetService.get_default_macro_info_dict()
    macro.update({"gender": body["gender"], "age": age_macro, "muscle": body["muscle"], "weight": body["weight"],
                  "proportions": body["proportions"], "height": 0.5})
    bm = s.HumanService.create_human(scale=0.1, macro_detail_dict=macro)
    s.TargetService.bake_targets(bm)
    return bm


def add_rig(bm, kind: str):
    """kind: 'default' (MPFB's own skeleton, used as a temporary stylising rig) or 'rigify.human' (metarig)."""
    return _svc().HumanService.add_builtin_rig(bm, kind)


def asset_path(folder: str, name: str) -> str:
    path = _svc().AssetService.find_asset_absolute_path(f"{name}/{name}.mhclo", folder)
    if not path:
        raise FileNotFoundError(f"MPFB asset not installed: {folder}/{name} (install the CC0 system asset pack)")
    return path


def add_asset(bm, folder: str, name: str, asset_type: str, material_type: str = "MAKESKIN"):
    obj = _svc().HumanService.add_mhclo_asset(asset_path(folder, name), bm, asset_type=asset_type, subdiv_levels=0,
                                              material_type=material_type, set_up_rigging=True)
    if obj is None:
        raise RuntimeError(f"MPFB returned no object for {folder}/{name}")
    return obj


def load_face_units(bm) -> list[str]:
    s = _svc()
    s.FaceService.load_targets(bm, load_microsoft_visemes=False, load_arkit_faceunits=True)
    keys = bm.data.shape_keys.key_blocks if bm.data.shape_keys else []
    return [k.name for k in keys][1:]


def copy_face_units_to_children(bm) -> None:
    _svc().FaceService.interpolate_targets(bm)


def generate_rigify(meta, name: str):
    rig = _svc().RigService.generate_rigify_rig(meta, name=name, meta_rig_action="delete")
    if rig is None:
        raise RuntimeError("Rigify generation returned no rig")
    return rig
