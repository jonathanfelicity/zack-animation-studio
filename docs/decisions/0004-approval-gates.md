# 0004 — Human approval gates

**Status:** accepted (2026-12-12)

**Decision.** Five gates, per the brief: **topic**, **script**, **storyboard**, **style** (only for a new style or a major change to the house style; otherwise recorded as not required) and **final**. Approvals are stored with the sha256 of the gated artifact. Editing the artifact afterwards voids the approval automatically. Gates also have preconditions: the script gate needs a passing automated script QC and first-listen review, and the final gate needs a passing QC verdict. Only `studio.py approve` writes approvals, and only after explicit approval in chat. Publishing is never automated.

**Consequences.** No approvals are needed for routine technical work after the relevant gate. Changes requested at a gate are recorded with the user's words and drive the revision.
