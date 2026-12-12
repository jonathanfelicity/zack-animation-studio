# Source hierarchy

Use the highest tier that covers the claim. The `type` field of a source uses the enum in `schemas/common.schema.json → source_ref`.

| Tier | `type` | Examples | Use for |
|---|---|---|---|
| 1 | `peer_reviewed` | Journal articles, systematic reviews, meta-analyses | Measurements, mechanisms, anything contested. Prefer reviews over single studies |
| 2 | `government_agency`, `university`, `research_institution`, `medical_institution` | Space agencies' fact sheets and mission archives, national labs, university department pages, national health services | Established facts, standard figures, explainers |
| 3 | `textbook`, `official_documentation` | University-level textbooks, standards documents, manufacturers' technical documentation (not marketing) | Settled physics, chemistry, biology and engineering principles |
| 4 | `specialist_publication` | Science magazines with named expert sources, professional society publications | Context, and leads to tier 1–2 sources. Rarely the only source for a number |
| 5 | `news` | Reputable news outlets | Events and dates. Follow to the primary source for any science |
| — | `other` | Anything else | Only with a note explaining why it is acceptable |

## Never counts as evidence

- An AI-generated answer, including Claude's own knowledge, a chatbot transcript or an AI summary. It may suggest where to look; it is never cited.
- Videos, including the reference videos we analyse and documentaries. Follow them to their sources.
- Content farms, listicles, uncited blogs, forums, Q&A sites and social media posts.
- Wikipedia as a citation. Use it to find the references at the bottom, then cite those.
- Press releases about a single new study, until the study itself has been read (and treat one study as `medium` at best).

## Rules for numbers

1. A load-bearing number (the payoff, a scale comparison, a timing) needs two independent sources, or one primary source (the measurement itself or an agency fact sheet).
2. Record units and conditions ("at 1 bar", "at the cloud tops", "for an average adult").
3. If sources give a range, the script uses the range or "about" plus a rounded value inside the range, never the most dramatic end.
4. Model outputs (interior temperatures of planets, survival times) are `model_estimate`, hedged in narration.
5. Conversions and comparisons we compute ourselves ("as tall as 3 buses") are written in the ledger with the arithmetic in `simplification_note`.

## Recording a source

```json
{
  "title": "Moon Fact Sheet",
  "publisher": "NASA Space Science Data Coordinated Archive",
  "url": "https://…",
  "type": "government_agency",
  "accessed": "2026-12-12",
  "excerpt": "The relevant sentence or figure, quoted or closely paraphrased."
}
```

Fill `url`, `accessed` and `excerpt` only after opening the page. A source named from memory has none of these and leaves the claim `needs_verification: true`.
