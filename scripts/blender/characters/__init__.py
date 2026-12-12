"""Procedural characters: builder name -> build(ctx, ref, entry, result) -> CharacterRig.

Lookup order in the characters pass: cast library_id, then the ref itself (cast `requests`
with plan procedural_bpy). Anything else fails the build with the list of builders.
"""
from __future__ import annotations

from . import astronaut, theo

REGISTRY = {
    "theo": theo.build,
    "astronaut": astronaut.build,
}
