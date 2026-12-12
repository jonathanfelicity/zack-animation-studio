"""The character's `build` block, with studio defaults filled in and checked (no bpy)."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

DEFAULTS = {
    "generator": "mpfb",
    "body": {"gender": 0.5, "age_years": 30, "muscle": 0.5, "weight": 0.5, "proportions": 0.5},
    "stylise": {"head_scale": 1.12, "hand_scale": 1.10, "eye_scale": 1.10, "shoulder_scale": 1.0, "leg_scale": 1.0},
    "face": {"eyebrows": "eyebrow001", "eyelashes": "eyelashes01", "teeth": "teeth_base", "tongue": "tongue01",
             "eyes": "high-poly", "keep_arkit_units": False},
    "hair": {"style": "mass", "thickness_m": 0.012, "top_extra_m": 0.014, "sweep": "none", "sweep_m": 0.0},
    "wardrobes": {},
    "clips": [],
}

CLIP_SOURCES = {
    # registry id -> (file under the studio root, bone map under config/retarget/, source fps)
    "quaternius-ual1-standard": ("assets/animations/quaternius_ual/UAL1_Standard.glb",
                                 "config/retarget/ue_mannequin__rigify_human.json", 24),
}


class SpecError(ValueError):
    pass


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def age_to_macro(age_years: float) -> float:
    """MakeHuman's age slider: 0 = 1 y, 0.1875 = 11 y, 0.5 = 25 y, 1 = 90 y (piecewise linear)."""
    a = float(age_years)
    if a < 1 or a > 90:
        raise SpecError(f"age_years {a} outside 1-90")
    if a <= 11:
        return (a - 1) / 10 * 0.1875
    if a <= 25:
        return 0.1875 + (a - 11) / 14 * (0.5 - 0.1875)
    return 0.5 + (a - 25) / 65 * 0.5


def load(char_id: str) -> tuple[dict, dict, str]:
    """Return (character.json, resolved build block, sha256 of the character file)."""
    path = ROOT / "assets" / "characters" / char_id / "character.json"
    if not path.exists():
        raise SpecError(f"no library entry: assets/characters/{char_id}/character.json")
    raw = path.read_bytes()
    doc = json.loads(raw)
    if "build" not in doc:
        raise SpecError(f"{char_id}: character.json has no `build` block, so there is nothing to build")
    build = _merge(DEFAULTS, doc["build"])
    check(doc, build)
    return doc, build, hashlib.sha256(raw).hexdigest()


def check(doc: dict, build: dict) -> None:
    if build["generator"] not in ("mpfb", "charmorph"):
        raise SpecError(f"unknown generator {build['generator']!r}")
    if build["generator"] == "charmorph":
        raise SpecError("the CharMorph adapter is not built: CharMorph is the evaluated alternative "
                        "(docs/decisions/0008); use generator 'mpfb'")
    for k, (lo, hi) in {"head_scale": (0.9, 1.4), "hand_scale": (0.9, 1.3), "eye_scale": (0.9, 1.3),
                        "shoulder_scale": (0.8, 1.1), "leg_scale": (0.85, 1.05)}.items():
        v = build["stylise"][k]
        if not lo <= v <= hi:
            raise SpecError(f"stylise.{k} = {v} outside {lo}-{hi}")
    for k in ("gender", "muscle", "weight", "proportions"):
        if not 0.0 <= build["body"][k] <= 1.0:
            raise SpecError(f"body.{k} must be 0-1")
    age_to_macro(build["body"]["age_years"])
    wardrobe_ids = {w["id"] for w in doc["appearance"]["wardrobes"]}
    for wid, w in build["wardrobes"].items():
        if wid not in wardrobe_ids:
            raise SpecError(f"build.wardrobes.{wid} is not a wardrobe in appearance.wardrobes ({sorted(wardrobe_ids)})")
        if not w.get("assets"):
            raise SpecError(f"build.wardrobes.{wid} has no assets")
        for a in w["assets"]:
            for rc in a.get("recolour", []):
                for k in ("to", "from"):
                    if k in rc and not (isinstance(rc[k], str) and len(rc[k]) == 7 and rc[k].startswith("#")):
                        raise SpecError(f"{wid}/{a['mpfb']}/{rc.get('name')}: {k} must be #RRGGBB")
                if "to" not in rc or not ({"parts", "from"} & rc.keys()):
                    raise SpecError(f"{wid}/{a['mpfb']}/{rc.get('name')}: a rule needs 'to' and 'parts' or 'from'")
    if doc["appearance"]["default_wardrobe"] not in build["wardrobes"]:
        raise SpecError(f"default wardrobe {doc['appearance']['default_wardrobe']!r} has no build.wardrobes entry")
    ids = set()
    for c in build["clips"]:
        if c["source"] not in CLIP_SOURCES:
            raise SpecError(f"clip {c['id']}: unknown source {c['source']!r} (known: {sorted(CLIP_SOURCES)})")
        if c["id"] in ids:
            raise SpecError(f"duplicate clip id {c['id']}")
        ids.add(c["id"])


def expression_recipes() -> dict:
    return json.loads((ROOT / "config" / "face_expressions.json").read_text())["keys"]


def retarget_map(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())
