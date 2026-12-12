"""Character asset pipeline: assets/characters/<id>/character.json -> assets/characters/<id>/<id>.blend.

The generator (MPFB 2, primary; CharMorph is the evaluated alternative, see docs/decisions/0008) only
supplies a base human with clean topology, skin weights, a Rigify metarig and the 52 ARKit face units.
Everything that makes a character look like this studio is applied afterwards by studio code, so every
character gets the same treatment:

    spec.py         read and check the character's `build` block (pure Python)
    mpfb_gen.py     MPFB adapter: base human, body parts, clothes, face units, metarig, Rigify
    stylise.py      house proportions (head, hands, eyes, shoulders) and spec height
    expressions.py  studio shape keys (exact names) baked from ARKit units via config/face_expressions.json
    materials.py    house materials: skin, eyes, brows, palette-exact clothes
    hair.py         sculpted-looking hair mass grown from the scalp (no strands, no cards)
    retarget.py     clip retargeting onto the Rigify FK controls (config/retarget/*.json)
    assetize.py     collection, asset metadata, save, build report
    renders.py      turnaround, expression sheet, silhouette test, clip frames

Entry point: scripts/blender/build_character.py.
"""
