# Metrics glossary

Fields refer to `schemas/analytics.schema.json → snapshots[]`. "Studio only" means the number exists only inside the creator's YouTube Studio (or its export). It cannot be seen on the public page, inferred from public counts, or estimated.

| Field | Meaning | Source | Can tell you | Cannot tell you |
|---|---|---|---|---|
| `views` | Counted views | Studio export, manual from Studio, or public page | Reach | Whether people watched, liked or understood it |
| `likes`, `comments`, `shares` | Engagement counts | Studio export, or public page (likes and comments; shares are Studio only) | Rough reaction | Sentiment (read the comments), reach |
| `subscribers_gained` | Subscribers attributed to this video | **Studio only** | Whether the video converts viewers | Why. Note: Studio's plain "Subscribers" column is a net change (gained minus lost) and is not mapped by default |
| `viewed_vs_swiped_pct` | Share of feed impressions where viewers kept watching instead of swiping away | **Studio only** (Shorts) | How well the opening (first frame + first line) holds attention | Anything after the first seconds |
| `avg_view_duration_s` | Average seconds watched per view | **Studio only** | Overall holding power | Where people left (use the curve) |
| `avg_pct_viewed` | Average percentage of the video watched; can exceed 100 with rewatches/loops | **Studio only** | Holding power relative to length | Compare only between similar lengths |
| `retention_curve` | Audience remaining at each point of the video | **Studio only** | Moments where viewers leave or rewatch | The reason they left |

## Rules

1. **Never invent** a Studio-only number, never fill one from a public count, and never "estimate" one from views and likes. If it is not in the export or the user didn't give it, it stays empty.
2. **Public counts ≠ retention.** A high view count does not mean people watched to the end, and the schema rejects private fields on `public_counts` snapshots.
3. **Always date it.** Numbers change for weeks. Compare snapshots at the same `days_since_publish`.
4. **Same platform.** Shorts feed metrics are not comparable with long-form browse metrics.
5. **Totals rows are skipped.** The export's "Total" row aggregates many videos; the importer ignores it.
6. **Mapping drop-offs to moments:** convert `t_s` to a scene with `plans/timeline.json` (scene `k` spans `(frame_start − 1)/fps` to `frame_end/fps` in global seconds). Then find the sentence from the timeline's per-scene sentence times plus the scene offset.

## Reading a retention curve

- The first 1–3 s drop reflects the opening, which is also what viewed-vs-swiped measures.
- A steady gentle slope is normal; look for **steeper-than-average segments** and **bumps** (rewatches).
- A sharp drop at the very end is normal (the video ended). A drop right after the payoff may mean the video ran on too long.
- Loops on Shorts can push values above 100%; don't "fix" them.

## Where numbers come from in this studio

| Source value | Use when |
|---|---|
| `youtube_studio_export` | Imported from a CSV with `scripts/research/import_analytics.py` (file copied to `analytics/imports/`) |
| `youtube_studio_manual` | The user read the numbers from Studio and told you; record exactly what they said |
| `public_counts` | Read from the public video page; views, likes and comments only |
