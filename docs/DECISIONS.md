# Implementation decisions

[PLAN revision 6](PLAN.md) and charter §§1.3a, 10.6 and 10.7 govern dispatch. Dan's transport decision (`d-20261214T074239Z-aa92`) and audit answer (`d-20261214T121146Z-4677`) settle the following:

| Decision | Recorded answer |
| --- | --- |
| Saved and creator supply | Meta.ai produces Google Docs in private Drive with separate first-seen creator/backfill output. ITV reads the inbox. |
| Analysis | **C**. Start with minimal local zero-spend text analysis and SearXNG/Tavily research. Leave the optional daily Gemini batch disabled until its handoff is proven. |
| Pilot data | **Bundle**. Use an explicitly curated, secret-free summary of harnesses, coarse OS/server capabilities, installed global tools/skills and related constraints. Keep private repo contents, raw logs and secrets local. |
| Read-only planner | **agy, optional for v1**. Verify effective read-only first. Use Claude Code only if agy cannot reliably block writes or arbitrary commands. The standard scoped diff/recipe path can deliver first value. |
| Trial and qualification | Use passive natural-work trials, Telegram Keep/Revert and the 15 real-post qualification set. Strict isolation applies to untrusted execution and risky system changes. |
| Scope | One global workflow profile, deterministic checks and entity-level dedupe. Defer repo profiles. Use YouTube only for explicitly submitted links. |

## Pending authorization and evidence

- **Implementation approval** is already required by charter §1.3a. The [roadmap](ROADMAP.md) and draft brief set stay held until Dan approves revision 6. Plan approval does not authorize an individual live change.
- **Optional planner launch settings** are the existing deferred decision from Dan's audit answer. If a real case needs an agent planner, first prove agy or the permitted Claude fallback enforces read-only and has eligible included quota. Present the proven exact harness, model and effort with a cap of 5 or 10 launches, or leave the planner disabled. A five-launch cap favors quota headroom, ten supports more cases, and staying disabled leaves complex cases deferred. Recommend five once evidence is available. Reply `planner pilot: <harness> / <model> / <effort> / 5`, `... / 10`, or `planner pilot: disabled`. No runtime tuple has been qualified by this planning work.
- **Per-change approvals** remain in Telegram and bind the plan version, scope and expiry. Exact agent tuples, separate privileged-evaluation requests, and Keep/Revert decisions are handled when concrete evidence and a live proposal exist.

No new product choice is needed to review this revision or prepare the held offline lanes.
