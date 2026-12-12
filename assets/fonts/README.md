# assets/fonts

Register every file in `assets/registry.json` (source, author, licence) before using it in a production.

| Folder | Registry id | Font | Licence | Used by |
|---|---|---|---|---|
| `inter/` | `font-caption-primary` | Inter (variable font; Blender renders the default Regular instance) | SIL Open Font License 1.1, text in `inter/LICENSE.txt` (checked upstream 2026-12-12) | `scripts/captions/render_overlay.py` (burned-in captions) |

The Inter file was copied byte for byte from Blender 5.2.2's bundled datafiles (sha256 in the registry). Blender loads the `.woff2` directly, so it was not converted. Keep `LICENSE.txt` next to the font whenever the folder is copied or shared.
