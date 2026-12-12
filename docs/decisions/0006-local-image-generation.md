# 0006 — Local image generation (ComfyUI) is optional, not core

**Status:** accepted (2026-12-12), to revisit after Phase 9

**Evaluation.**
| Criterion | Finding |
|---|---|
| Need | Not needed for the core pipeline: everything on screen is Blender geometry. Possible uses: concept/reference boards, texture generation, matte paintings |
| Apple Silicon | ComfyUI runs on Metal (PyTorch MPS); SDXL-class models are usable but slow on a 10-core GPU; larger models compete with Blender for 24 GB |
| Download size | Multi-GB per model |
| Licensing | Varies per model (some non-commercial); each needs registry entries like any asset |
| Maintenance | Active, but a large dependency surface (PyTorch, custom nodes from many authors) |

**Decision.** Not installed. The pipeline never depends on it. If wanted later, install it in its own environment, never run it concurrently with renders, and register every generated texture with the model's licence.
