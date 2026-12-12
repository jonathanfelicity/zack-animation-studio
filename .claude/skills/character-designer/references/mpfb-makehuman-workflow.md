# MakeHuman via MPFB: Workflow

**Status:** neither MakeHuman nor MPFB is installed on this machine (inspected 2026-12-12). Everything below is the planned Phase 4 workflow. Steps marked **(verify)** must be confirmed against the installed version before they are relied on.

## 1. Which MakeHuman?

| Option | What it is | Verdict for this studio |
|---|---|---|
| **MPFB** (MakeHuman Plugin For Blender, v2+) | MakeHuman's character creator running *inside* Blender as an extension | **Preferred.** No separate app, no export/import round-trip, scriptable from Python, works on Apple Silicon wherever Blender does |
| MakeHuman 1.x standalone | Separate desktop application, exports FBX/OBJ/MHX2 | Fallback only. macOS builds have historically been awkward to install. Adds an export step |

Reasons for MPFB: the character is created where it is rigged, stylised and animated; settings can be scripted for reproducibility; and it uses the same MakeHuman asset ecosystem.

## 2. Install (Phase 4, ask the user first: it's a Blender extension install)

1. Blender → Edit → Preferences → Get Extensions → search "MPFB" → Install. MPFB has been distributed through the Blender Extensions platform since Blender 4.2. **(verify the listing and that its declared compatibility includes 5.2)**
2. MPFB downloads or loads its **system asset pack** (base mesh, skins, eyes, eyebrows) separately from the extension. Follow the extension's first-run instructions. **(verify)**
3. Record the installed MPFB version and asset-pack version in `config/studio.json → environment_facts` (main agent) and in the character's `character.json → meta.notes`.

Headless check after install (read-only):

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background \
  --python-expr "import addon_utils; print([m.__name__ for m in addon_utils.modules() if 'mpfb' in m.__name__.lower()])"
```

Do not use `--factory-startup` for this check. Factory startup ignores user extensions.

## 3. Creating a base human

In MPFB's "New human" panel (names approximate, **verify**):

1. **Macro sliders:** gender, age, muscle, weight, height, proportions, plus the phenotype blend sliders. Set them to match the character spec in `character.json → appearance`.
2. **Skin:** choose an MPFB skin material, then retint to the spec's `skin_tone` hex in the shader. Keep subsurface low (see `design-language.md` §5).
3. **Eyes, eyebrows, eyelashes:** from the system assets. Brows should be thick enough to read on a phone.
4. **Hair:** a mesh-proxy hairstyle or a custom sculpted hair mass. No particle hair: it's slow to render and fragile to retarget.
5. **Clothes:** MPFB clothes fit the body via proxies. For hero wardrobes we usually model simple garments ourselves (fewer polygons, no logos, palette-exact).
6. **Topology choice:** prefer the default base mesh with **no subdivision applied**. Keep subdivision as a modifier (render level 1) so Mixamo uploads stay light.

## 4. Stylise to house proportions

Before any rig is attached:

1. Apply MPFB's shape (bake the macro sliders to mesh) so you can edit it. **(verify the operator name)**
2. Proportional edit (connected only), falloff Smooth:
   - head and face: scale ~1.12× from the neck base
   - eyes: +10% (scale eyeballs and socket edge loops together)
   - hands: +10% from the wrist
3. Check 6.5 heads with an orthographic front view and a 6.5-segment height guide.
4. Run the silhouette test (`design-language.md` §2).

## 5. Rig choice

| Path | Body animation | Face | When |
|---|---|---|---|
| **A. MPFB mesh → FBX → Mixamo auto-rig** (default) | Every Mixamo clip works directly (shared `mixamorig:` skeleton across all characters) | Shape keys added in Blender afterwards | Hero and recurring characters |
| B. MPFB built-in rig (+ Rigify option) | Hand keyframing; Mixamo clips need retargeting | Bone-based or shape keys | Characters animated mostly by hand |

Path A keeps one skeleton for the whole library, so one Mixamo clip library serves every character. See `mixamo-workflow.md` for the upload, download and import details.

Export for Mixamo: FBX, mesh only, **no armature**, A- or T-pose, scale in metres, a single joined body mesh (hair and clothes may be separate objects but should be parented). **(verify the export options once installed)**

## 6. Facial shape keys

After rigging, add shape keys on the head mesh with the exact names from `expressions-and-poses.md` (`smile`, `surprise`, `blink_L`, …):

1. `Basis` = neutral.
2. Sculpt each key with symmetry on (asymmetric keys: `_L` and `_R` variants).
3. Test every key at 0.0, 0.5 and 1.0 in a close-up EEVEE preview render. No intersections between eyelids and eyes, and no teeth through the lips.
4. List the keys in `character.json → rig.shape_keys` and the supported expressions in `expressions`.

## 7. Files produced (per character)

```
assets/characters/<id>/
├── character.json          # status → modeled / rigged / production_ready
├── reference_sheet.md
├── <id>.blend              # MPFB-built, stylised mesh + rig + shape keys + materials
├── <id>_mixamo_upload.fbx  # mesh sent to Mixamo (kept for re-rigging)
├── <id>_rigged.fbx         # Mixamo download "With Skin" (source of the rig)
└── renders/                # turnaround_front/side/back/3q.png, expressions.png, silhouette.png
```

## 8. Licences (verify before publishing)

- MakeHuman states that models exported from MakeHuman 1.1+ (base mesh and official assets) are released under **CC0**, so the output can be used commercially without attribution. Confirm the statement on the MakeHuman site and in the MPFB documentation at install time, and record the URL and date in the registry entry.
- **Community assets** (user-contributed hair, clothes, skins) carry their own licences, often CC-BY or other. Each one used must be registered separately with its exact licence.
- MPFB code licence (GPL) covers the plugin, not your output models.
- Registry entry: `assets/registry.json`, type `character`, source `MPFB/MakeHuman`, licence `CC0-1.0` with `verified_at` set, plus separate entries for any community assets.

## 9. Known risks

| Risk | Mitigation |
|---|---|
| MPFB not yet compatible with Blender 5.2 | Check before install. Fallback: MakeHuman standalone export, or a `procedural_bpy` mannequin for the first end-to-end test (Phase 8) |
| Mixamo auto-rig fails on stylised proportions | Keep the arms clear of the torso (A-pose), avoid extreme head scale (>1.2×), fill the mesh holes |
| Clothes clip through the body in animation | Delete hidden body faces under clothes, or use slightly inflated clothing |
| Phenotype sliders produce stereotypes | Design from the spec, not from slider presets. Review the face against `design-language.md` §3 |
