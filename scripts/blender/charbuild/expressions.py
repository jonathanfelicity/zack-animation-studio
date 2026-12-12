"""Studio face shape keys (exact names from expressions-and-poses.md), baked from the 52 ARKit face units.

Each studio key = strength x sum(unit weight x unit delta), recipes in config/face_expressions.json.
The body mesh carries the keys that animation drives. Child meshes (brows, lashes, teeth, tongue) get
the same keys, built from their own interpolated ARKit units, plus a driver that copies the body key's
value, so one keyframe on the body moves every part of the face together.
"""
from __future__ import annotations

import numpy as np

MIN_DELTA_M = 1e-5  # a child key whose largest offset is below this is skipped (it would not move the part)


def _co(key_block, n: int) -> np.ndarray:
    a = np.empty(n * 3, np.float32)
    key_block.data.foreach_get("co", a)
    return a.reshape(-1, 3)


def bake(obj, recipes: dict, require_units: bool) -> dict:
    """Add one shape key per recipe on obj (which already has ARKit unit keys). Returns {name: max offset m}."""
    sk = obj.data.shape_keys
    if sk is None:
        return {}
    kb = sk.key_blocks
    n = len(obj.data.vertices)
    basis = _co(sk.reference_key, n)
    deltas: dict[str, np.ndarray] = {}
    made = {}
    for name, rec in recipes.items():
        acc = np.zeros_like(basis)
        for unit, w in rec["units"].items():
            if unit not in kb:
                if require_units:
                    raise KeyError(f"{obj.name}: face unit {unit!r} (recipe {name!r}) not loaded")
                continue
            if unit not in deltas:
                deltas[unit] = _co(kb[unit], n) - basis
            acc += deltas[unit] * float(w)
        acc *= float(rec.get("strength", 1.0))
        peak = float(np.linalg.norm(acc, axis=1).max()) if len(acc) else 0.0
        if not require_units and peak < MIN_DELTA_M:
            continue
        if name in kb:
            obj.shape_key_remove(kb[name])
        key = obj.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", (basis + acc).ravel())
        key.slider_min, key.slider_max, key.value = 0.0, 1.0, 0.0
        made[name] = round(peak, 4)
    return made


def drive_from(child, body, names) -> int:
    """Driver on each child key: value = body key value (AVERAGE driver, no Python expression)."""
    n = 0
    for name in names:
        kb = child.data.shape_keys.key_blocks.get(name) if child.data.shape_keys else None
        if kb is None:
            continue
        kb.driver_remove("value")
        fc = kb.driver_add("value")
        d = fc.driver
        d.type = "AVERAGE"
        var = d.variables.new()
        var.name = "v"
        var.type = "SINGLE_PROP"
        t = var.targets[0]
        t.id_type = "KEY"
        t.id = body.data.shape_keys
        t.data_path = f'key_blocks["{name}"].value'
        n += 1
    return n


def drop_units(obj, unit_names) -> int:
    sk = obj.data.shape_keys
    if sk is None:
        return 0
    removed = 0
    for name in unit_names:
        kb = sk.key_blocks.get(name)
        if kb is not None:
            obj.shape_key_remove(kb)
            removed += 1
    return removed
