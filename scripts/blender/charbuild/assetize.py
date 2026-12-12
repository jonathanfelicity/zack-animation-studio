"""Package the built character as a reusable Blender asset: one collection CHAR_<id> (marked as an asset,
wardrobes as child collections), studio names, textures copied next to the .blend with relative paths,
nothing else in the file."""
from __future__ import annotations

import shutil
from pathlib import Path

import bpy


def organise(char_id: str, rig, named: dict, wardrobes: dict, default_wardrobe: str, scene) -> bpy.types.Collection:
    """named: {part: object}; wardrobes: {wardrobe_id: [objects]}."""
    coll = bpy.data.collections.new(f"CHAR_{char_id}")
    scene.collection.children.link(coll)

    def move(obj, target):
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        target.objects.link(obj)

    rig.name = rig.data.name = f"{char_id}__rig"
    move(rig, coll)
    for part, obj in named.items():
        obj.name = f"{char_id}__{part}"
        obj.data.name = obj.name
        move(obj, coll)
    for wid, objs in wardrobes.items():
        sub = bpy.data.collections.new(f"CHAR_{char_id}__wardrobe_{wid}")
        coll.children.link(sub)
        for obj in objs:
            obj.name = obj.data.name = f"{char_id}__{wid}__{obj.get('studio_asset', obj.name)}"
            move(obj, sub)
        active = wid == default_wardrobe
        sub.hide_render = not active
        sub.hide_viewport = not active
    for obj in list(scene.objects):
        if obj.name not in coll.all_objects:
            bpy.data.objects.remove(obj)
    return coll


def set_wardrobe_masks(body, wardrobes: dict, default_wardrobe: str) -> None:
    """MPFB hides skin under clothes with one MASK modifier per asset (vertex group Delete.<asset>)."""
    for wid, objs in wardrobes.items():
        for obj in objs:
            asset = obj.get("studio_asset")
            for m in body.modifiers:
                if m.type == "MASK" and asset and m.vertex_group == f"Delete.{asset}":
                    m.show_viewport = m.show_render = wid == default_wardrobe


def mark_asset(coll, char_id: str, description: str, tags: list[str]) -> None:
    coll.asset_mark()
    coll.asset_data.description = description
    for t in tags:
        coll.asset_data.tags.new(t, skip_if_exists=True)


def localise_textures(out_dir: Path) -> list[str]:
    """Copy every external image into out_dir/textures and point the image at the copy."""
    tex = out_dir / "textures"
    tex.mkdir(parents=True, exist_ok=True)
    copied = []
    for img in bpy.data.images:
        if img.source != "FILE" or img.packed_file is not None or not img.filepath:
            continue
        src = Path(bpy.path.abspath(img.filepath))
        if not src.is_file():
            continue
        dst = tex / src.name
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        img.filepath = str(dst)
        copied.append(dst.name)
    for old in tex.iterdir():  # images from an earlier build of this character that this one no longer uses
        if old.is_file() and old.name not in copied:
            old.unlink()
    return sorted(set(copied))


def save(path: Path) -> None:
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0  # no <id>.blend1 backup next to the asset
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, relative_remap=True)
