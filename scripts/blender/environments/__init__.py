"""Procedural environment recipes: name -> build(ctx, definition, params, seed, result).

Recipe names match environment.json `build.recipe` and
.claude/skills/environment-designer/references/procedural-recipes.md.
"""
from __future__ import annotations

from . import backyard_lawn, lunar_surface, space_recipes

REGISTRY = {
    "backyard_lawn": backyard_lawn.build,
    "lunar_surface": lunar_surface.build,
    "studio_void": space_recipes.build_studio_void,
    "gas_giant_bands": space_recipes.build_gas_giant_bands,
    "cloud_deck": space_recipes.build_cloud_deck,
}
