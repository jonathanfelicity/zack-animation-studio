# Licensing

- Every third-party file (Mixamo animations, MPFB/MakeHuman models, sounds, music, fonts, textures, HDRIs, reference images) is registered in `assets/registry.json` with source, author, licence name, `commercial_use` and attribution text **before** it is used in any plan.
- Never assume a track, sound, font or model is free for commercial use. Verify the licence at the source and record where and when you checked. If you cannot verify, set `commercial_use: "unknown"`, which blocks monetized delivery.
- Never use copyrighted music, sounds or footage without permission. "Royalty-free" is not a licence. Read the actual terms.
- Monetized projects (`brief.monetized: true`) need `commercial_use: "allowed"` on every used asset **and** on the ElevenLabs plan and voice. Check the active subscription and voice usage rights before generating narration for monetized content.
- Respect attribution requirements: they go into `CREDITS.md` and the user's video description.
- Procedural assets the studio generates itself (Blender recipes, Theo) need no registry entry, but must not reproduce someone else's design.
