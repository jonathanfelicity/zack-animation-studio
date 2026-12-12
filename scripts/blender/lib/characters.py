"""characters pass: build every character the storyboard scene lists, then place it.

A storyboard character ref must resolve to a cast character (library_id -> the library's built .blend
asset when its entry names one, see characters/library_asset.py, else a procedural builder) or a cast
request whose plan is procedural_bpy (ref -> builder). Placement comes from the optional
plans/animation.json scene `placements` entry for the ref (default: origin, facing -Y).
"""
from __future__ import annotations

from ..characters import REGISTRY, library_asset
from ..characters.rig import place
from .common import BuildError
from .context import BuildContext, PassResult


def placements(ctx: BuildContext) -> dict[str, dict]:
    sc = ctx.scene_entry("animation") or {}
    return {p["target"]: p for p in sc.get("placements", [])}


def scene_refs(ctx: BuildContext) -> list[str]:
    refs = [c["ref"] for c in (ctx.storyboard_scene() or {}).get("characters", [])]
    for c in (ctx.docs.get("cast") or {}).get("characters", []):
        if ctx.scene_id in c.get("scenes", []) and c["ref"] not in refs:
            refs.append(c["ref"])
    return refs


def run(ctx: BuildContext, res: PassResult) -> None:
    cast = ctx.docs.get("cast") or {}
    chars = {c["ref"]: c for c in cast.get("characters", [])}
    requests = {r["ref"]: r for r in cast.get("requests", [])}
    places = placements(ctx)
    refs = scene_refs(ctx)
    if not refs:
        res.info("no characters in this scene")
    for ref in refs:
        if ref in chars:
            entry = chars[ref]
            spec = library_asset.asset_spec(entry["library_id"])
            builder = ((lambda c, r, e, rs, sp=spec: library_asset.build(c, r, e, rs, sp)) if spec else
                       REGISTRY.get(entry["library_id"]) or REGISTRY.get(ref))
            if builder is None:
                raise BuildError(f"character '{ref}' (library {entry['library_id']}) has no procedural builder "
                                 f"(available: {', '.join(sorted(REGISTRY))})")
        elif ref in requests:
            entry = requests[ref]
            if entry.get("plan") != "procedural_bpy":
                raise BuildError(f"character request '{ref}' plans '{entry.get('plan')}'; only procedural_bpy "
                                 f"requests can be built")
            builder = REGISTRY.get(ref)
            if builder is None:
                raise BuildError(f"no procedural builder for requested character '{ref}' "
                                 f"(available: {', '.join(sorted(REGISTRY))})")
        else:
            raise BuildError(f"storyboard character '{ref}' is neither in cast.characters nor cast.requests")
        rig = builder(ctx, ref, entry, res)
        p = places.get(ref, {})
        place(rig, p.get("location", (0, 0, 0)), p.get("rotation_deg", (0, 0, 0)))
        ctx.characters[ref] = rig
        ctx.register(ref, rig.armature)
        if p.get("visible") is False:
            for obj in [rig.armature, *rig.parts]:
                obj.hide_render = obj.hide_viewport = True
        res.info(f"{ref} placed at {tuple(round(v, 3) for v in rig.armature.location)} "
                 f"yaw {p.get('rotation_deg', [0, 0, 0])[2]} deg")
