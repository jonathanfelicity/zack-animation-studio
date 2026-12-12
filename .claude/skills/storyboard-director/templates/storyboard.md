<!--
Storyboard approval board. Copy to projects/<slug>/storyboard/storyboard.md and fill it from storyboard/storyboard.json.
The user approves this at the storyboard gate, before narration credits and render time are spent.
One card per scene. Plain language. Keep each card scannable.
Until visual contact sheets exist (Phase 4), this board is the contact sheet. Never describe a rendered image that doesn't exist.
-->

# Storyboard: {title}

**For approval** · {aspect} {width}×{height} · {fps} fps · {scene_count} scenes · est. {estimated_duration_s} s · revision {revision}

{style_notes}

**Places:** {environment refs with scene ranges, e.g. "backyard-lawn (s01–s02), moon-surface (s03–s04)"}
**Characters:** {refs; mark new builds with ✱}
**Signature visuals:** {devices used and where}
**Build risk:** {count of tiers: A n · B n · C n}. {any tier C items}
**Assets to make or source:** {to_build list} · {to_source list (each needs a verified licence)}

---

## s01 · {scene title} · ~{estimated_duration_s} s

> **Narration:** "{narration}"

| | |
|---|---|
| **Where** | {environment.description} ({time_of_day}) |
| **Who** | {character ref}: {role}, {wardrobe}; starts {start_state} |
| **Camera** | {shot_size} · {angle} · {movement} · ~{lens_mm_hint} mm, {position} |
| **Light & colour** | {lighting.mood} ({preset}); palette: {palette: name (role), …} |
| **Effects** | {vfx list, or "none"} |
| **Sound** | {sfx cues} |
| **Out** | {transition_out.type} {duration_s} s |
| **Build** | Tier {A/B/C}. {risks} |
| **Assets** | {required_assets: id (kind, status), …} |

**Beats**
1. **{s01.b1}** ({sentence ids}): {action}. *Moves: {motion list}.* Focus: {visual_focus}
2. **{s01.b2}** ({sentence ids}): {action}. *Moves: {motion list}.*

<!-- Optional: a tiny ASCII frame for unusual compositions (vertical 9:16)
┌─────────┐
│  ⚒   ✎  │  subject zone
│   \o/   │
│         │
│ ▭ caption│
└─────────┘
-->

---

## s02 · {scene title} · ~{n} s

{same card}

---

### Your decision

Reply with one of:
- **"Approve the storyboard"**: we fix the project's visual style (you'll see it only if it changes the house look), generate narration, and start building scenes.
- **"Change sNN: …"**: tell us what to change in a scene (camera, action, mood, effect). We'll revise and show revision {revision + 1}.
- **"Simplify"**: we reduce build risk (fewer places, fewer new assets).
