"""Procedural character rig shared by every studio figure (Theo, the generic astronaut, ...).

Armature `sNN__char__<ref>` (bones listed in SKELETON, metres for a 1.78 m figure facing -Y,
scaled to the character's height). Character left = +X. Body parts are rigid meshes, one
object per bone, parented to that bone (no skinning), so posing never tears geometry.

Controls the animation pass drives:
- `<arm>_ik_hand_l_ctrl` / `_r_ctrl`: empties (children of the armature object) that the
  forearm IK chains (2 bones) reach for. Plan keys `<ref>.ik_hand_L/R` key their location in
  character space.
- `fingers.L/R`: curl (0 open .. 1 fist) is a rotation about the knuckle axis.
- `head`, `neck`, `chest`, `spine`: look-at, nods and breathing.
- `<arm>_aim`: an empty on the head bone that cameras aim at (`look_at: "<ref>"`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import bmesh
import bpy
from mathutils import Matrix, Vector

from ..lib.common import BuildError, mesh_object, new_empty, new_object, parent_to_bone, slug, tag_faces

BASE_HEIGHT = 1.78
# name, head, tail, parent, connected  (left side; right side is mirrored in X)
_CENTRE = [
    ("root", (0, 0, 0), (0, 0.25, 0), None, False),
    ("hips", (0, 0, 0.93), (0, 0, 1.04), "root", False),
    ("spine", (0, 0, 1.04), (0, 0, 1.22), "hips", True),
    ("chest", (0, 0, 1.22), (0, 0, 1.42), "spine", True),
    ("neck", (0, 0, 1.42), (0, -0.005, 1.52), "chest", True),
    ("head", (0, -0.005, 1.52), (0, -0.005, 1.78), "neck", True),
]
_LEFT = [
    ("upper_arm.L", (0.19, 0.0, 1.40), (0.215, 0.035, 1.12), "chest", False),
    ("forearm.L", (0.215, 0.035, 1.12), (0.23, 0.0, 0.87), "upper_arm.L", True),
    ("hand.L", (0.23, 0.0, 0.87), (0.235, -0.008, 0.68), "forearm.L", True),
    ("fingers.L", (0.235, -0.006, 0.775), (0.236, -0.008, 0.685), "hand.L", False),
    ("thigh.L", (0.095, 0.0, 0.93), (0.1, -0.012, 0.5), "hips", False),
    ("shin.L", (0.1, -0.012, 0.5), (0.1, 0.012, 0.09), "thigh.L", True),
    ("foot.L", (0.1, 0.012, 0.09), (0.1, -0.13, 0.03), "shin.L", True),
]
GRIP_ALONG_HAND = 0.55       # fraction of the hand bone where a held prop's grip sits
FINGER_CURL_RAD = math.radians(85)


def _mirror(entry):
    name, h, t, parent, conn = entry
    mirror = lambda n: n[:-2] + ".R" if n and n.endswith(".L") else n  # noqa: E731
    return (mirror(name), (-h[0], h[1], h[2]), (-t[0], t[1], t[2]), mirror(parent), conn)


SKELETON = _CENTRE + _LEFT + [_mirror(e) for e in _LEFT]


def part_key(bone: str) -> str:
    return slug(bone.replace(".", "_"))


@dataclass
class CharacterRig:
    ref: str
    armature: bpy.types.Object
    height: float
    scale: float
    ik: dict[str, bpy.types.Object] = field(default_factory=dict)
    aim: bpy.types.Object | None = None
    face: bpy.types.Object | None = None
    parts: list[bpy.types.Object] = field(default_factory=list)
    curl_axis: dict[str, tuple[int, float]] = field(default_factory=dict)
    shape_keys: list[str] = field(default_factory=list)
    kind: str = "human"

    def pose_bone(self, name: str) -> bpy.types.PoseBone:
        pb = self.armature.pose.bones.get(name)
        if pb is None:
            raise BuildError(f"{self.ref} has no bone '{name}'")
        return pb

    def grip_world(self, side: str) -> Vector:
        """World position of the grip point of hand `side` ('L'/'R') at the current frame."""
        pb = self.armature.pose.bones[f"hand.{side}"]
        local = pb.matrix @ Vector((0.0, pb.bone.length * GRIP_ALONG_HAND, 0.0))
        return self.armature.matrix_world @ local

    def yaw(self) -> float:
        return self.armature.matrix_world.to_euler().z

    def shape_key_block(self, name: str):
        if self.face is None or self.face.data.shape_keys is None:
            return None
        return self.face.data.shape_keys.key_blocks.get(name)

    def set_curl(self, side: str, value: float, frame: float | None = None) -> None:
        pb = self.armature.pose.bones[f"fingers.{side}"]
        axis, sign = self.curl_axis[side]
        pb.rotation_euler[axis] = sign * FINGER_CURL_RAD * value
        if frame is not None:
            pb.keyframe_insert("rotation_euler", index=axis, frame=frame)

    # ---- rig-specific hooks used by animation/character.py (a library asset rig overrides them)
    supports_poses = True

    def ik_chain_bone(self, side: str) -> str:
        """The bone carrying the 2-bone arm IK constraint (its tail is the wrist)."""
        return f"forearm.{side}"

    def ik_constraint(self, side: str):
        return self.armature.pose.bones[self.ik_chain_bone(side)].constraints["IK"]

    def curl_channels(self, side: str) -> list[tuple[str, str]]:
        """(bone, property) pairs that set_curl keys, for easing."""
        return [(f"fingers.{side}", "rotation_euler")]

    def curl_animated(self, side: str) -> bool:
        from ..lib.common import find_fcurve
        bone, prop = self.curl_channels(side)[0]
        idx = self.curl_axis[side][0] if side in self.curl_axis else 0
        return find_fcurve(self.armature, f'pose.bones["{bone}"].{prop}', idx) is not None

    def breathe(self, frame: int, w: float, amount: float) -> None:
        """One breathing key: w in -1..1 (phase), amount = chest scale amplitude."""
        chest = self.armature.pose.bones["chest"]
        spine = self.armature.pose.bones["spine"]
        chest.scale = (1 + 0.8 * amount * w, 1 + amount * w, 1 + 1.2 * amount * w)
        chest.keyframe_insert("scale", frame=frame)
        spine.rotation_euler.x = math.radians(0.6) * w
        spine.keyframe_insert("rotation_euler", index=0, frame=frame)

    def eye_point(self) -> Vector:
        """Look-from point in armature space (between the eyes)."""
        return Vector((0.0, -0.08, 1.645)) * self.scale


def build_armature(ctx, ref: str, height: float) -> CharacterRig:
    s = height / BASE_HEIGHT
    coll = ctx.colls["CHAR"]
    name = ctx.name("char", ref)
    arm_data = bpy.data.armatures.new(f"{name}_rig")
    arm_data.display_type = "STICK"
    arm = new_object(name, arm_data, coll)
    arm.show_in_front = True
    view_layer = bpy.context.view_layer
    for o in view_layer.objects:
        o.select_set(False)
    view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = arm_data.edit_bones
    for bname, h, t, parent, conn in SKELETON:
        eb = ebs.new(bname)
        eb.head = Vector(h) * s
        eb.tail = Vector(t) * s
        eb.roll = 0.0
        if parent:
            eb.parent = ebs[parent]
            eb.use_connect = conn
        if bname in ("neck", "upper_arm.L", "upper_arm.R"):
            eb.inherit_scale = "NONE"   # chest breathing must not scale the head or arms
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    rig = CharacterRig(ref=ref, armature=arm, height=height, scale=s)
    rig.armature["studio_character"] = ref
    rig.armature["studio_height_m"] = height
    _finger_axes(rig)
    return rig


def _finger_axes(rig: CharacterRig) -> None:
    """Pick the fingers bones' local Euler axis (and sign) that curls toward the palm.

    Palms face the body (L hand palm toward -X). Curling the left fingers is a +rotation about
    world +Y; we find which local axis of the bone maps onto world Y.
    """
    for side, sign_world in (("L", 1.0), ("R", -1.0)):
        bone = rig.armature.data.bones[f"fingers.{side}"]
        m = bone.matrix_local.to_3x3()
        best = max(range(3), key=lambda i: abs(m.col[i].y))
        sign = sign_world * (1.0 if m.col[best].y > 0 else -1.0)
        rig.curl_axis[side] = (best, sign)


def add_ik(ctx, rig: CharacterRig) -> None:
    """Forearm IK (chain 2) to control empties, with pole targets placed behind the elbows.

    The pole angle depends on bone roll; instead of hard-coding it, each candidate angle is
    evaluated with the control at the rest wrist and the one that keeps the elbow where the
    rest pose has it wins.
    """
    arm = rig.armature
    coll = ctx.colls["CHAR"]
    s = rig.scale
    for side, sx in (("L", 1.0), ("R", -1.0)):
        fore = arm.pose.bones[rig.ik_chain_bone(side)]
        wrist_rest = fore.bone.tail_local.copy()
        elbow_rest = fore.bone.head_local.copy()
        ctrl = new_empty(f"{arm.name}_ik_hand_{side.lower()}_ctrl", coll, size=0.05 * s, display="SPHERE")
        ctrl.parent = arm
        ctrl.location = wrist_rest
        pole = new_empty(f"{arm.name}_ik_pole_{side.lower()}", coll, size=0.04 * s, display="CONE")
        pole.parent = arm
        pole.location = Vector((sx * 0.42, 0.45, 1.0)) * s
        ctrl.hide_render = pole.hide_render = True
        ik = fore.constraints.new("IK")
        ik.target = ctrl
        ik.pole_target = pole
        ik.chain_count = 2
        ik.use_tail = True
        ik.use_stretch = False
        best = None
        for deg in (-90.0, 0.0, 90.0, 180.0):
            ik.pole_angle = math.radians(deg)
            bpy.context.view_layer.update()
            elbow = fore.head  # pose-space head of the forearm (= elbow)
            err = (elbow - elbow_rest).length
            if best is None or err < best[0]:
                best = (err, deg)
        ik.pole_angle = math.radians(best[1])
        rig.ik[side] = ctrl
    bpy.context.view_layer.update()


def add_aim(ctx, rig: CharacterRig, frac: float = 0.88, bone: str = "head") -> None:
    aim = new_empty(f"{rig.armature.name}_aim", ctx.colls["CHAR"], size=0.06, display="SINGLE_ARROW")
    aim.location = (0.0, -0.02 * rig.scale, rig.height * frac)
    parent_to_bone(aim, rig.armature, bone)
    aim.hide_render = True
    rig.aim = aim


class PartSet:
    """Collects rest-pose geometry per bone; finish() makes one rigid object per bone."""

    def __init__(self) -> None:
        self.bms: dict[str, bmesh.types.BMesh] = {}
        self.mats: dict[str, list[bpy.types.Material]] = {}

    def bm(self, bone: str) -> bmesh.types.BMesh:
        if bone not in self.bms:
            self.bms[bone] = bmesh.new()
            self.mats[bone] = []
        return self.bms[bone]

    def add(self, bone: str, faces, mat: bpy.types.Material, smooth: bool = True) -> None:
        mats = self.mats[bone]
        if mat not in mats:
            mats.append(mat)
        tag_faces(faces, mats.index(mat))
        for f in faces:
            f.smooth = smooth

    def finish(self, ctx, rig: CharacterRig) -> list[bpy.types.Object]:
        objs = []
        for bone, bm in self.bms.items():
            obj = mesh_object(f"{rig.armature.name}_{part_key(bone)}", bm, ctx.colls["CHAR"])
            for m in self.mats[bone]:
                obj.data.materials.append(m)
            parent_to_bone(obj, rig.armature, bone)
            objs.append(obj)
        rig.parts.extend(objs)
        return objs


def bone_pos(rig_or_scale, xyz) -> Vector:
    s = rig_or_scale.scale if isinstance(rig_or_scale, CharacterRig) else float(rig_or_scale)
    return Vector(xyz) * s


def place(rig: CharacterRig, location=(0, 0, 0), rotation_deg=(0, 0, 0)) -> None:
    rig.armature.location = location
    rig.armature.rotation_euler = [math.radians(a) for a in rotation_deg]
    bpy.context.view_layer.update()


# --------------------------------------------------------------------------- poses
# Bone rotations in degrees (local Euler XYZ). IK chains are switched off by influence keys
# for poses that drive the arms by FK (point, fall, float).
POSES: dict[str, dict[str, tuple[float, float, float]]] = {
    "stand_neutral": {},
    "point_forward": {"upper_arm.R": (-75, 0, -10), "forearm.R": (-5, 0, 0), "head": (0, 0, 0)},
    "look_up_awe": {"head": (-28, 0, 0), "neck": (-10, 0, 0), "chest": (-4, 0, 0)},
    "fall_flail": {"upper_arm.L": (-40, 0, 70), "upper_arm.R": (-40, 0, -70), "forearm.L": (-50, 0, 0),
                   "forearm.R": (-50, 0, 0), "thigh.L": (-35, 0, 10), "thigh.R": (20, 0, -10),
                   "shin.L": (45, 0, 0), "shin.R": (30, 0, 0), "head": (-15, 0, 0)},
    "float_spread": {"upper_arm.L": (-10, 0, 60), "upper_arm.R": (-10, 0, -60), "forearm.L": (-25, 0, 0),
                     "forearm.R": (-25, 0, 0), "thigh.L": (-20, 0, 12), "thigh.R": (-10, 0, -12),
                     "shin.L": (35, 0, 0), "shin.R": (25, 0, 0), "head": (-8, 0, 0)},
    "recoil": {"chest": (8, 0, 0), "head": (12, 0, 0), "upper_arm.L": (-30, 0, 25),
               "upper_arm.R": (-30, 0, -25), "forearm.L": (-90, 0, 0), "forearm.R": (-90, 0, 0)},
}
FK_ARM_POSES = {"point_forward", "fall_flail", "float_spread", "recoil"}
