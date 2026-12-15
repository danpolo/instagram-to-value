# Implementation decisions

[PLAN revision 7](PLAN.md) and charter §§1.3a and 10.6–10.8 govern dispatch. Dan approved revision 7 as authoritative, to be implemented (2026-12-15). Dan's transport decision (`d-20261214T074239Z-aa92`) and audit answer (`d-20261214T121146Z-4677`) settle the following:

| Decision | Recorded answer |
| --- | --- |
| Saved and creator supply | Meta.ai produces Google Docs in private Drive with separate first-seen creator/backfill output. ITV reads the inbox. |
| Analysis | **C**. Start with minimal local zero-spend text analysis and SearXNG/Tavily research (Jina Reader and one free failover as fallbacks). Leave the optional daily Gemini batch disabled until its handoff is proven. |
| Pilot data | **Bundle**. Use an explicitly curated, secret-free summary of harnesses, coarse OS/server capabilities, installed global tools/skills and related constraints. Keep private repo contents, raw logs and secrets local. |
| Read-only planner | **Revision 7 replaces the agy-first answer.** Qualify both agy and Claude Code with verified write/command denial, then pick per launch by QuotaPulse weekly pace and headroom. No Codex or paid API without per-run authorization. The scoped diff/recipe path can still deliver first value. |
| Trial and qualification | Passive natural-work trials bounded only by a session count N (3–5 low-risk, 10–15 quantitative), never by calendar time. Telegram Keep/Revert, the 15 real-post set, strict isolation for untrusted execution and risky changes. |
| Scope | One global workflow profile, deterministic checks and exact-key entity dedupe. At most five deep audits per post. Dan maintains the creator roster under `ITV/control/`. Defer repo profiles. Use YouTube only for explicitly submitted links. |
| Gate 0 | OP-4a, the live Meta.ai scheduled smoke test, runs before the Drive poller and parser are written. |

## Pending authorization and evidence

- **Gate 0 (OP-4a)** is Dan's live run in Meta.ai and Drive. It blocks only lanes ITV-IMPL-11 to 14.
- **Planner launch cap** is open until lane ITV-IMPL-10 verifies read-only for each harness. Choices: cap 5 (protects quota), cap 10 (covers more cases), or disabled (complex cases defer). Recommendation: 5. Reply `planner pilot: agy=<model>/<effort>, claude=<model>/<effort>, cap=5` (or `cap=10`, or a single qualified harness if only one passes), or `planner pilot: disabled`. No tuple is qualified yet.
- **Canary launches before the cap exists.** Verifying read-only needs a few real launches. Choices: A, allow at most three per harness on included quota; B, none until Dan sets the cap, which leaves release gate 2 open. Recommendation: A. Reply `canary A` or `canary B`.
- **Read-only Drive boundary.** `drive.readonly` on Dan's own account can read the whole Drive. Choices: A, Dan's account with the remote rooted at `ITV/` (a client-side limit only, two minutes); B, a service account that is given Viewer on the `ITV/` folder alone (a real Google-side limit, about ten minutes in Google Cloud). Recommendation: B. Needed for OP-4b, not for Gate 0. Reply `drive A` or `drive B`.
- **Per-change approvals** remain in Telegram and bind the plan version, scope and expiry. Privileged evaluation and Keep/Revert decisions are handled when a live proposal exists.
- **Listicle cap fixture (#58 vs swapping one of the 15).** PLAN rev 7 cites #3, #18, #21, and #47 to prove the 5-entity cap, but none has more than five new tools. Choices: A, keep the frozen 15-post set and add a separate test using audit post #58 (20-item carousel); B, swap one of the 15 for #58. Recommendation: A (already written into lane ITV-IMPL-5). Reply `cap A` or `cap B`.
- **Session-only trial early check-in.** Strictly session-counted trials have no timeout if comparable sessions are infrequent. Choices: A, show current session count and let Dan manually trigger Keep/Revert early (still no timer); B, wait strictly for session count N as written. Recommendation: A (lane ITV-IMPL-9 builds B unless told otherwise). Reply `trial A` or `trial B`.
