# Mixamo Workflow: Rigging and Clips

Mixamo (Adobe) offers an auto-rigger and a library of **motion-capture clips**. It is free with an Adobe account and runs in the browser, and nothing is installed locally.

**Role in the studio (docs/decisions/0008):** Mixamo supplies **standard humanoid clips** only. Characters are rigged with Rigify by `scripts/blender/build_character.py`, not by the Mixamo auto-rigger, and clips are **retargeted** onto the Rigify FK controls with `config/retarget/mixamo__rigify_human.json`. **Status:** no Mixamo file has been downloaded yet, so that bone map is **untested**. The same retargeter is tested with the Quaternius clips (Unreal-style skeleton). Expect to fix bone names or `twist_refs` on the first real Mixamo clip, then set `meta.tested` in the map.

> **Licence (verify current terms before publishing):** Adobe's Mixamo FAQ has stated that characters and animations may be used royalty-free in personal, commercial and non-profit projects (films, games, videos), and that the raw files may not be redistributed or sold as stand-alone assets. Re-read the FAQ at mixamo.com when registering the first clip, and record the URL and date in `assets/registry.json` (`source.name: "Mixamo"`).

## 1. Account and access

- The user signs in with their own Adobe ID in a browser. Claude never handles Adobe credentials.
- Downloads are manual browser actions. Claude prepares the exact list (clip search terms and settings), the user downloads, and Claude imports and registers the files.

## 2. Auto-rig a character (not the studio default)

Use this only for a one-off mesh that the MPFB pipeline cannot build. Library characters get their Rigify rig from the build.

1. Export the mesh from Blender as FBX: body mesh, A- or T-pose, no armature, facing −Y (Blender front). File: `assets/characters/<id>/<id>_mixamo_upload.fbx`.
2. On mixamo.com → Upload Character → drop the FBX.
3. Place the markers: chin, wrists, elbows, knees, groin. Use symmetry on.
4. **Skeleton LOD:** choose the option with full finger chains unless the hands are always mittens or gloves. Fewer bones is fine for suits. **(verify the option labels on the site)**
5. Check the preview animation: no elbows collapsing, no skirt or jacket tearing at the hips. If it's bad, fix the mesh (A-pose arms, fill holes) and re-upload. Don't patch weights by hand until it's close.
6. Download the rigged character as **FBX Binary, With Skin**, pose T-pose. File: `<id>_rigged.fbx`.

All library humans rigged this way share the `mixamorig:` skeleton. That's what lets one clip drive any character.

## 3. Download settings for clips

| Setting | Value | Why |
|---|---|---|
| Format | **FBX Binary (.fbx)** | What Blender's FBX importer expects |
| Skin | **Without Skin** for clips (after the first rig download) | Clips are actions only; the character comes from `<id>_rigged.fbx` |
| Frames per second | **30** | Matches the studio fps; avoids resampling |
| Keyframe reduction | **none** | Reduction causes foot sliding and jitter |
| In Place | **On** for locomotion (walk, run, sneak, swim) | Travel comes from our own root keyframes timed to the shot |
| Overdrive / Character Arm-Space / Trim | adjust on the site, then note the values in the clip's registry `notes` | Reproducibility |

Name the downloaded file `<clip_id>.fbx` and place it in `assets/animations/` (see `assets/animations/README.md` and `animation-director/references/mixamo-clips.md` for the planned ids).

## 4. Importing into Blender 5.2

FBX importer properties verified on Blender 5.2.2 (`bpy.ops.import_scene.fbx`): `filepath`, `global_scale`, `use_anim`, `anim_offset`, `automatic_bone_orientation`, `ignore_leaf_bones`, `force_connect_children`, `primary_bone_axis`, `secondary_bone_axis`, `use_custom_normals`, `use_image_search`, `bake_space_transform`, `use_manual_orientation`, `axis_forward`, `axis_up`, `use_prepost_rot`.

Recommended for Mixamo files (Phase 4 confirms by test import):

```python
bpy.ops.import_scene.fbx(
    filepath=path,
    use_anim=True,
    automatic_bone_orientation=True,   # cleaner bone rolls for posing
    ignore_leaf_bones=True,            # drops the *_End leaf bones
    global_scale=1.0,
)
```

Rules after import:
- **Do not apply scale on an animated armature.** Mixamo FBX armatures often import with an object scale (e.g. 0.01) and keys authored for that scale. Applying scale breaks the location keys. Instead, parent the armature to a root empty `<scene>__char__<id>` and place or move the empty.
- Rename the imported action to the clip id (`walk_casual`). Enable `use_fake_user` in the clip library `.blend` so unused clips aren't purged.
- Root motion: Mixamo puts translation on `mixamorig:Hips`. For "In Place" clips, horizontal Hips motion is removed; vertical bob remains (keep it).
- Blender 5.x uses **slotted actions**. An action imported on one armature has a slot for that object. When reusing it on another armature, assign `animation_data.action` and then the slot (`animation_data.action_slot`), or use `bpy_extras.anim_utils.action_get_first_suitable_slot`. **(verify the reuse flow on 5.2 in Phase 4)**

## 5. Clips on studio characters: retarget, then NLA

Library characters share one Rigify layout (`rigify_human_mpfb`), not the `mixamorig:` skeleton. A Mixamo clip is retargeted once per character by the character build. That needs a `CLIP_SOURCES` entry in `charbuild/spec.py` for the downloaded file, plus a `build.clips` item. The result is an action `<id>__<clip>` keyed on the Rigify FK controls, with IK/FK switched to FK. From there:

1. The retargeted actions live in the character's `.blend` (one action per clip, with a slot for the rig).
2. Per character per scene, push clips onto NLA tracks (`animation_data.nla_tracks.new()`, `track.strips.new(name, start_frame, action)`).
3. Verified `NlaStrip` properties on 5.2: `frame_start`, `frame_end`, `action_frame_start`, `action_frame_end`, `blend_in`, `blend_out`, `use_auto_blend`, `blend_type` (`REPLACE`, `COMBINE`, `ADD`, `SUBTRACT`, `MULTIPLY`), `extrapolation` (`NOTHING`, `HOLD`, `HOLD_FORWARD`), `repeat`, `scale`, `use_reverse`, `influence`, `use_animated_influence`, `use_sync_length`.
4. Blend between clips with 6–10 frames of `blend_in`/`blend_out` on overlapping strips on separate tracks. Hand-key overrides (a head turn, a hand reaching) go on a top track with `blend_type = 'COMBINE'`.

## 6. Proportion caveats

Mixamo clips are captured on realistic proportions. On our 6.5-head characters:
- **Hands touching the face** (thinking, facepalm) can clip through the larger head. Fix with an additive layer that raises the arm 3–6°.
- **Arms crossing the torso** may intersect with thicker jackets. Same fix.
- **Foot contact** is fine as long as the armature scale is uniform.
- Check every clip on every character it is used with (the build's `clips_sheet.jpg` and `build_report.json → clips.*.feet`). Record the verified pairs in `character.json → animations`.

## 7. What Mixamo is *not* used for

- Faces: no facial animation. Use our shape keys.
- Non-humanoids: the auto-rigger is for bipeds. Animals and robots are rigged in Blender.
- Precise physical events (falls with a given gravity, objects in hands): these are procedural or keyframed (see `animation-director/references/procedural-actions.md`). Mixamo clips give believable body language around them.

## 8. Registry entry (example)

```json
{
  "id": "walk_casual",
  "type": "animation",
  "path": "assets/animations/walk_casual.fbx",
  "source": { "name": "Mixamo", "url": "https://www.mixamo.com", "original_filename": "Walking.fbx" },
  "license": { "name": "Mixamo / Adobe terms", "commercial_use": "allowed", "attribution_required": false,
               "verified_at": "YYYY-MM-DD", "notes": "Royalty-free use in projects; no redistribution of raw files. Re-check FAQ." },
  "added_at": "YYYY-MM-DD",
  "tags": ["locomotion", "in_place", "30fps"]
}
```

Only set `commercial_use: "allowed"` after reading the current terms on the date you record.
