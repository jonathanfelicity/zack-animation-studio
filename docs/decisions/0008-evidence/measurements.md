# Generator comparison: measured 2026-12-12 on Apple M5 / 24 GB, Blender 5.2.2, headless --factory-startup

Same sample spec (Theo: male, late 20s, slightly lanky, narrow shoulders, 1.78 m), each generator's own controls.

| | MPFB 2.0.18 | CharMorph 0.4.0 (downloader 1df2cc5) + Vitruvian 1.6.1 |
|---|---|---|
| Build time (base+parts+face+rig) | 8.85 s total | 13.2 s total (import 4.3, morph 0.06, hair 1.2, finalize 7.4) |
| Peak RSS (build) | 360 MB | 3,076 MB |
| Body mesh | 19,158 v / 18,486 f, all quads | 39,168 v / 39,108 f, all quads |
| Scene verts | 33,991 | 79,338 |
| Rig | Rigify generated, 930 bones, 181 deform, 72 face ctrls | Rigify generated (modified), 1,075 bones, 192 deform, 86 face ctrls |
| FK/IK/switch test | FK upper arm moves 2,209 v; IK hand 2,130 v; FK mode ignores IK hand (0 v) | FK 5,119 v; IK 5,062 v; switch works (0 v) |
| Driver import | n/a | 199 "ERROR: Error adding driver ... is not an array" lines from drivers.json on 5.2 (core switch still works) |
| Face controls | 52 ARKit units (CC0 faceunits01), standard names | 148 Exp_* FACS-style keys + visemes, custom names; "Exp_Happy" 1.0 barely visible |
| Expression transfer to assets | ARKit/viseme names only (MPFB interpolate_targets) | fin_expressions=CA + driver copy |
| Hair | mesh cards (MPFB hair assets) | particle hair; SlickedBack style hangs strands across the face on this morph |
| Clothes | CC0 suits/shoes, loose parts per garment, set_up_rigging | Shirt, Pants assets; default non-adult "censor" underwear adds a bra even on Gender_Male 1.0 |
| Render (EEVEE 720x1280) | 0.7 s / frame (2.9 s first incl. shaders) | 22-65 s / frame as built; 15.2 s without particle hair; 1.9 s without hair + subdiv |
| Textures | 1-2K PNG | 4K UDIM (tex_downscale=2K did not apply headless) |
| Stylisation | macro sliders + studio stylise (temp rig pose-scale, eye field) works before rigging | morph sliders (Hands_Size, Eyes_Size, Shoulders_ShoulderWidth); no head-scale morph; studio stylise would need porting |
| Python automation | public services API (HumanService, TargetService, FaceService, RigService) | operators + window_manager props; works headless once Rigify is enabled |
| Maintenance | 2.0.18 released 2026-10-10, active | last release v0.4.0-3 2025-03-27; 5.x fixes only on unreleased downloader branch; issue #59 "doesn't really have a maintainer" |
| Licence | code GPL-3+, assets CC0, output unclaimed | code GPL-3; Vitruvian CC0; Antonia/Reom CC-BY; MB-Lab AGPL (avoid) |
| Install size | 46 MB ext + 281 MB assets | 233 KB add-on + 1.2 GB Vitruvian |
