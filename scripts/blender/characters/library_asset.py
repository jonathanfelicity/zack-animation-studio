"""Library character assets in scene builds: assets/characters/<id>/<id>.blend made by build_character.py.

A library entry whose `source.tool` is `mpfb_makehuman` and that names `source.files.blend` is loaded
from that file instead of a procedural builder. The asset's CHAR_<id> collection and the cast wardrobe are
appended, renamed to the scene's naming (`sNN__char__<ref>`, parts `sNN__char__<ref>_<part>`) and linked
into the CHAR collection. Other wardrobes are dropped, and the body's clothing masks follow the wardrobe.

LibraryRig gives the animation pass the same handles as the procedural rig:
- ik[side]: empties that a Blender IK constraint on the Rigify FK forearm (chain 2) reaches for. The arms
  are switched to FK (IK_FK = 1) so the deform bones follow those controls, and the hand follows the forearm.
- set_curl: curls the Rigify finger FK controls. +X rotation curls toward the palm on both hands
  (checked in close-up renders on 2026-12-12).
- breathe: a small counter-rotation of two spine FK controls. Rigify's chest control would scale the
  whole upper body, head included.
- grip_world: inside the curled hand (ORG-hand bone, GRIP_ALONG of its length, toward the palm).
- face: the body mesh carries the house expression keys; brows, lashes, teeth and eyes follow by drivers.
Pose recipes have no mapping for this rig yet and fail loudly.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import bpy
from mathutils import Vector

from ..lib.common import BuildError, find_fcurve, slug
from ..lib.context import ROOT, load_json
from .rig import BASE_HEIGHT, CharacterRig, add_aim, add_ik

FINGERS = ("f_index", "f_middle", "f_ring", "f_pinky")
CURL_RAD = (1.0, 1.1, 0.9)      # per phalanx at curl 1.0
THUMB_RAD = (0.0, 0.5, 0.45)    # thumb.01 stays (it opposes rather than curls)
GRIP_ALONG = 0.8
PALM_OFFSET = 0.022             # metres from the hand bone axis toward the palm
HEAD_BONE = "DEF-spine.006"


def asset_spec(library_id: str) -> dict | None:
    """The library entry when it is backed by a built .blend asset, else None (procedural)."""
    path = ROOT / "assets" / "characters" / library_id / "character.json"
    if not path.exists():
        return None
    spec = load_json(path)
    src = spec.get("source") or {}
    if src.get("tool") == "mpfb_makehuman" and (src.get("files") or {}).get("blend"):
        return spec
    return None


@dataclass
class LibraryRig(CharacterRig):
    palm_dir: dict = field(default_factory=dict)   # side -> unit Vector in ORG-hand local space
    eye_local: Vector | None = None
    supports_poses = False

    def ik_chain_bone(self, side: str) -> str:
        return f"forearm_fk.{side}"

    def _finger_bones(self, side: str) -> list[tuple[str, float]]:
        out = [(f"{f}.{i:02d}.{side}", rad) for f in FINGERS for i, rad in enumerate(CURL_RAD, 1)]
        out += [(f"thumb.{i:02d}.{side}", rad) for i, rad in enumerate(THUMB_RAD, 1) if rad]
        return out

    def set_curl(self, side: str, value: float, frame: float | None = None) -> None:
        for name, rad in self._finger_bones(side):
            pb = self.armature.pose.bones[name]
            pb.rotation_euler[0] = rad * value
            if frame is not None:
                pb.keyframe_insert("rotation_euler", index=0, frame=frame)

    def curl_channels(self, side: str) -> list[tuple[str, str]]:
        return [(name, "rotation_euler") for name, _ in self._finger_bones(side)]

    def curl_animated(self, side: str) -> bool:
        name = self._finger_bones(side)[0][0]
        return find_fcurve(self.armature, f'pose.bones["{name}"].rotation_euler', 0) is not None

    def breathe(self, frame: int, w: float, amount: float) -> None:
        a = math.radians(60.0 * amount) * w   # amount 0.012 -> 0.72 deg
        for name, k in (("spine_fk.003", 1.0), ("spine_fk.004", -0.7)):
            pb = self.armature.pose.bones[name]
            pb.rotation_euler.x = a * k
            pb.keyframe_insert("rotation_euler", index=0, frame=frame)

    def eye_point(self) -> Vector:
        return self.eye_local.copy()

    def grip_world(self, side: str) -> Vector:
        pb = self.armature.pose.bones[f"ORG-hand.{side}"]
        local = Vector((0.0, pb.bone.length * GRIP_ALONG, 0.0)) + self.palm_dir[side] * PALM_OFFSET
        return self.armature.matrix_world @ (pb.matrix @ local)


def _bounds_centre(obj) -> Vector:
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return sum(pts, Vector()) / len(pts)


def _palm_dirs(rig: LibraryRig) -> None:
    """Direction the middle fingertip moves when the hand closes, in hand-bone space (the palm side)."""
    arm = rig.armature
    view = bpy.context.view_layer
    for side in "LR":
        hand = arm.pose.bones[f"ORG-hand.{side}"]
        tip = arm.pose.bones[f"ORG-f_middle.03.{side}"]
        view.update()
        inv = hand.matrix.inverted()
        open_tip = inv @ tip.tail
        rig.set_curl(side, 0.7)
        view.update()
        shut_tip = inv @ tip.tail
        rig.set_curl(side, 0.0)
        d = shut_tip - open_tip
        d.y = 0.0
        if d.length < 1e-4:
            raise BuildError(f"{rig.ref}: finger curl does not move the {side} fingertip; cannot find the palm side")
        rig.palm_dir[side] = d.normalized()
    view.update()


def build(ctx, ref: str, entry: dict, res, spec: dict) -> LibraryRig:
    lib_id = spec["id"]
    rel = spec["source"]["files"]["blend"]
    path = ROOT / rel
    if not path.is_file():
        raise BuildError(f"{ref}: library asset {rel} is missing; build it with "
                         f"`uv run scripts/blender/build_character.py --id {lib_id}`")
    wardrobe = entry.get("wardrobe") or spec["appearance"]["default_wardrobe"]
    base_name, ward_name = f"CHAR_{lib_id}", f"CHAR_{lib_id}__wardrobe_{wardrobe}"
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        if base_name not in src.collections:
            raise BuildError(f"{ref}: {rel} has no collection {base_name}")
        if ward_name not in src.collections:
            built = sorted(c.split("__wardrobe_", 1)[1] for c in src.collections if "__wardrobe_" in c)
            raise BuildError(f"{ref}: wardrobe '{wardrobe}' is not built in {rel} (built: {built})")
        dst.collections = [base_name]
    base = dst.collections[0]
    keep, ward_objs, drop = list(base.objects), [], []
    for child in base.children_recursive:
        if child.name == ward_name:
            ward_objs = list(child.objects)
            keep += ward_objs
        else:
            drop += list(child.objects)
    arms = [o for o in keep if o.type == "ARMATURE"]
    body = next((o for o in keep if o.name == f"{lib_id}__body"), None)
    if len(arms) != 1 or body is None:
        raise BuildError(f"{ref}: {rel} must hold one armature and {lib_id}__body in {base_name}")
    arm = arms[0]
    coll = ctx.colls["CHAR"]
    for o in keep:
        coll.objects.link(o)
    for c in [*base.children_recursive, base]:
        bpy.data.collections.remove(c)
    for o in drop:
        bpy.data.objects.remove(o)

    ward_assets = {o.get("studio_asset") for o in ward_objs}
    for m in body.modifiers:
        if m.type == "MASK" and m.vertex_group.startswith("Delete."):
            m.show_viewport = m.show_render = m.vertex_group[len("Delete."):] in ward_assets

    name = ctx.name("char", ref)
    for o in keep:
        if o is arm:
            continue
        part = o.name[len(lib_id) + 2:] if o.name.startswith(f"{lib_id}__") else o.name
        o.name = f"{name}_{slug(part.replace('__', '_'))}"
    arm.name, arm.data.name = name, f"{name}_rig"

    height = float(spec["appearance"]["height_m"])
    rig = LibraryRig(ref=ref, armature=arm, height=height, scale=height / BASE_HEIGHT)
    arm["studio_character"] = ref
    arm["studio_library_asset"] = rel
    rig.face = body
    rig.shape_keys = [k.name for k in body.data.shape_keys.key_blocks[1:]] if body.data.shape_keys else []
    rig.parts = [o for o in keep if o is not arm]
    for side in "LR":
        arm.pose.bones[f"upper_arm_parent.{side}"]["IK_FK"] = 1.0
    arm.update_tag()
    bpy.context.view_layer.update()
    eyes = next((o for o in keep if o.name == f"{name}_eyes"), None)
    rig.eye_local = (arm.matrix_world.inverted() @ _bounds_centre(eyes)) if eyes else Vector((0, -0.08, 1.645)) * rig.scale
    _palm_dirs(rig)
    add_ik(ctx, rig)
    add_aim(ctx, rig, frac=rig.eye_local.z / height, bone=HEAD_BONE)
    res.info(f"{ref}: library asset {rel} (wardrobe {wardrobe}), {height} m, Rigify {len(arm.data.bones)} bones, "
             f"{len(rig.shape_keys)} shape keys, {len(rig.parts)} meshes")
    return rig
