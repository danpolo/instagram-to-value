# Implementation decisions

[PLAN revision 7](PLAN.md) and charter §§1.3a and 10.6–10.8 govern dispatch. Dan approved revision 7 as authoritative, to be implemented (2026-12-15). Dan's transport decision (`d-20261214T074239Z-aa92`) and audit answer (`d-20261214T121146Z-4677`) settle the following:

| Decision | Recorded answer |
| --- | --- |
| Saved and creator supply | Meta.ai produces Google Docs in private Drive with separate first-seen creator/backfill output. ITV reads the inbox. |
| Analysis | **C**. Start with minimal local zero-spend text analysis and SearXNG/Tavily research (Jina Reader and one free failover as fallbacks). Leave the optional daily Gemini batch disabled until its handoff is proven. |
| Pilot data | **Bundle**. Use an explicitly curated, secret-free summary of harnesses, coarse OS/server capabilities, installed global tools/skills and related constraints. Keep private repo contents, raw logs and secrets local. |
| Read-only planner | **Revision 7 replaces the agy-first answer.** Qualify both agy and Claude Code with verified write/command denial, then pick per launch by QuotaPulse weekly pace and headroom. No Codex or paid API without per-run authorization. The scoped diff/recipe path can still deliver first value. |
| Trial and qualification | Passive natural-work trials bounded only by a session count N (3–5 low-risk, 10–15 quantitative), never by calendar time. Telegram Keep/Revert, the 15 real-post set, strict isolation for untrusted execution and risky changes. |
| Scope | One global workflow profile, deterministic checks and exact-key entity dedupe. At most five deep audits per post. Dan maintains the creator roster under `ITV/control/`. Defer repo profiles. Use YouTube for explicitly submitted links and for videos a saved post refers to (2026-12-24, below). |
| Gate 0 | Cancelled 2026-12-22 (superseded by Muse, see below). |

## Recorded 2026-12-22: Muse check

Dan's words: "about ITV i approve everything as long as its up to date with the new use of muse we established. if it is do everything as you recomended."

| Item | Under the Muse design | Record |
| --- | --- | --- |
| **Gate 0 (OP-4a, Meta.ai smoke test)** | Superseded. Muse replaces Meta.ai, and its Doc format was observed on real scheduled runs. | **Cancelled.** Dan the same day: "i think tha meta ai action is irrrelevant now that we use muse." The parser and poller contract is the Muse cutover plan (`server-muse-bridge` `docs/ITV-MUSE-CUTOVER.md` §§1–3). |
| **Planner canaries (`d-cc87`)** | Applies. Muse changes only post acquisition, not the planner step. | **Approved: canary A.** At most three test launches per harness on included quota. Unblocks the ITV-IMPL-10 live canaries (release gate 2). |
| **Drive boundary (`d-5add`)** | Applies. Muse writes Google Docs to Drive and ITV reads them. | **Approved: drive B.** A service account with Viewer on ITV's inbox folder alone. Under Muse it is a different private folder. Unblocks the OP-4b remote once Dan creates the account. |

This does not approve the Muse cutover, which keeps its own gate (seven shadow days, then Dan's approval). Where [PLAN](PLAN.md), [GOALS](GOALS.md), [CONTEXT](../CONTEXT.md) or ADRs 0005–0006 name Meta.ai, read the Muse feed; that wording is not yet revised.

### The three remaining choices

Approved 2026-12-22 under the same words: "do everything as you recomended". Each was first checked against the Muse cutover plan, which changes only post acquisition.

| Item | Under the Muse design | Record |
| --- | --- | --- |
| **Listicle cap fixture** | Applies. The five-entity cap is in the audit, whatever delivered the post. | **Approved: cap A.** Keep the frozen 15-post set; audit post #58 is the separate cap test (already in `tests/test_audit.py`). |
| **Session-only trial early check-in** | Applies. Trials observe Dan's own sessions, not the feed. | **Approved: trial A.** The trial-start message has a "Check progress" button showing the current session count, with Keep and Revert. Still no timer. |
| **Planner launch cap** | Applies. Muse does not touch the planner step. | **Approved: cap 5**, effective only for a harness whose live canary passes. No tuple is qualified yet and `planner.json` is not written. |

Dan's words the same day on models: "i want to use sonnet 5.6 and opus 5.6, for now use the same values that were used for 5.5". The Claude Code canary tuple is now `claude-sonnet-5-6`, medium effort. The agy canary tuple stays `gemini-4-hydrogen-medium`, medium: `agy models` lists no 5.6 id.

### Planner canary run, 2026-12-22 17:13 Israel time: no launch

Both canaries were refused by the planner's own optional-work quota check before any model call, so **neither harness is qualified, 0 of 3 launches are used, and cap 5 cannot be enabled yet**. The agy no-model permission preflight passed. The reserve was not changed. Canary A still stands; rerun both commands when the check allows.

## Recorded 2026-12-24: referenced videos

Dan's words, about two backlog posts: "(next time there are references to other videos add the videoes as source to be scraped and turned to value and their authors as well)".

A video that a saved post refers to, and its author, become sources. This replaces "YouTube only if Dan submits a link" for referenced videos only; the other rules of the plan stay, including no ITV-side Instagram scraping.

Chosen while building it (change any of them by saying so): YouTube only; a named video is used only on a certain title and channel match; 3 videos per post and 10 a day; references of references are not followed; the channel is listed as a candidate and added to no watchlist.

## Pending authorization and evidence

- **Per-change approvals** remain in Telegram and bind the plan version, scope and expiry. Privileged evaluation and Keep/Revert decisions are handled when a live proposal exists.
