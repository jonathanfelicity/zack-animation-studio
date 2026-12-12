<!--
Topic gate message. Fill it from projects/<slug>/research/topic.json and send it in chat.
The user should be able to decide in about a minute. Plain language, no schema field names.
Then STOP and wait. Run `studio.py approve <slug> topic` only after an explicit yes.
-->

## Topic for approval: {project title}

I looked at {number of raw ideas} ideas and shortlisted {N}. My recommendation is **{selected working_title}**.

### Recommended: {working_title}

- **The question:** {curiosity_question}
- **Opening line:** "{hook}"
- **What the viewer learns:** {central_explanation}
- **Payoff:** {payoff}
- **The 3D world:** {visual_concept}
- **Facts to verify next:** {fact_check_needs, comma-separated}
- **Similar videos:** {similar_videos summary, or "none found (searched: …)" or "not searched"}
- **Why ours is different:** {originality_assessment}
- **Build difficulty:** {difficulty}

### The others

| # | Idea | Question | Total /50 | Main weakness |
|---|---|---|---|---|
| 1 | {selected working_title} ✓ | {curiosity_question} | {total} | {lowest-scoring criterion, plain words} |
| 2 | {working_title} | {curiosity_question} | {total} | {weakness} |
| 3 | {working_title} | {curiosity_question} | {total} | {weakness} |

<details><summary>Scores by criterion</summary>

| Criterion | {id 1} | {id 2} | {id 3} |
|---|---|---|---|
| Curiosity | | | |
| Visual potential | | | |
| Originality | | | |
| Story potential | | | |
| Simplicity | | | |
| Factual reliability | | | |
| Payoff surprise | | | |
| Source availability | | | |
| Different from existing videos | | | |
| Easy to build | | | |

</details>

*Scores rank these ideas against each other. They do not predict views.*

### Your decision

- **"Approve {working_title}"**: I start the fact research.
- **"Go with #2 / #3"**: I switch the selection and ask you to confirm.
- **"Change …"**: tell me what to change (angle, category, tone, scale).
- **"New ideas"**: I'll generate a fresh shortlist along the direction you give.
