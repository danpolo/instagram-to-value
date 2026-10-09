# Project — `instagram-to-value`

The **human-facing** companion to `docs/ROADMAP.md`. Where the roadmap is a machine-
parsed task queue, this file is prose: what this project is, what good looks like,
and the vocabulary maestro's reporting uses when it talks about upcoming work. It is
not parsed by `maestro.docs.roadmap` — write most of it however reads best. The one
exception is the "## Glossary" section below: `maestro.docs.upcoming` reads its bullets
to detect jargon in task descriptions and render `docs/UPCOMING.md`'s glossary, so keep
each entry to that section's one-line-per-term format.

## Source documents — read these before starting any task

1. `CONTEXT.md` — canonical vocabulary. Use these exact terms in code, commits and comments;
   the `Avoid:` lists are banned synonyms, not stylistic preferences.
2. `docs/adr/` — the decisions and why they were made (0001 live-mutation approval
   boundary, 0002 project-owned profiles, 0003 credentialless acquisition, 0004 delegated
   integration). An ADR outranks every other document here, including this one.
3. `PROJECT-BRIEF.md` — the product outcome and immutable constraints.
4. `docs/PLAN.md` — what to build: invariants I1–I12, module map, phases `01`–`16`, and §6
   (what the prior attempt in `scripts/` already does and which of it may be reused).
   Stale wherever an ADR disagrees with it.
5. `AGENT-DATA-REQUEST.md` — the DATA-001/002/003 evidence requests phases `01` and `02`
   answer.
6. `README.md` and `docs/archive/2026-08-25-PLAN-prior-attempt.md` — the prior attempt.
   Background only; not architecture.

## What this project is

Instagram to Value (ITV) turns ideas from Instagram Reels into useful, verified changes to
Dan's real technical setup. Dan sends a Reel URL to a Telegram bot (a *selected reel*); ITV
acquires it without any Instagram account or cookie (*credentialless acquisition*), evaluates
it against his actual tools, projects and agent workflows (*setup-aware evaluation*), and
proposes a bounded integration plan that Dan approves in Telegram. Approved work is
delegated to the agents of the affected project (ADR 0004). The creator then becomes a
*watched creator*, whose new Reels are screened cheaply and ingested daily — but only after
one selected Reel has produced value end to end (phase `10`).

This repository also holds the prior attempt (`scripts/`, cookie-based). It is kept as
reference and as the current test suite; `docs/PLAN.md` §6 says what may be reused.

## What good looks like here

The invariants in `docs/PLAN.md` §1 are the definition of good. Today the gate is
`gate.chain: [test]` — `pytest -q` from the repo root (374 tests of the prior attempt,
~1–2 s, no network) — so a passing gate certifies only that **the prior attempt's behaviour
did not regress**. None of I1–I12 has a test yet; each phase's task notes name the
invariants its tests must assert, and an invariant counts as enforced only once a test
fails when it is broken. There is no eval harness (`primary_metric: null`).

## What's risky

`project.yaml` `risky_set` lists the prior-attempt modules the grill constrains:

- `scripts/fetch.py`, `scripts/discover_account.py` — the cookie-based fetch path. I1 /
  ADR 0003 forbid it; it is to be retired, never extended or called by new code.
- `scripts/telegram_bot.py`, `scripts/worker.py`, `scripts/jobs_lib.py` — the prior live
  intake and job runner (`bot_files` too: a change escalates to Dan).
- `scripts/agents_lib.py`, `scripts/quota_router.py` — agent invocation and QuotaPulse
  routing. A wrong change spends Dan's subscription quota (I8).
- `scripts/install_artifact.py`, `scripts/actions/`, `scripts/secrets_lib.py` — direct
  live installs and secret reading; ADR 0001/0004 put live mutation behind approval and
  delegation.

Absolute: no Instagram cookie, session or account in any diff (`deny_list_extra`), and no
write to the live data directories `jobs/ staging/ media/ out/ logs/ config/ state/
extracted/` (`confinement.deny`). Never start `itv-bot` / `itv-worker`.

## Glossary

`CONTEXT.md` is authoritative and holds the full definitions and the banned synonyms;
these one-line forms exist for maestro's reports.

- **Credentialless acquisition** — retrieving Instagram content with no Instagram account, login, credentials, cookies or session.
- **Selected reel** — a Reel URL Dan intentionally sends to the Telegram bot for ingestion.
- **Watched creator** — the creator of a selected reel, whose eligible reels are then discovered and ingested.
- **Acquisition validation gate** — the chosen credentialless chain must acquire every reel of the representative corpus before it is accepted.
- **Actionable outcome** — a concrete next step derived from a reel; every selected reel needs at least one.
- **Measured evaluation** — a comparison against Dan's current baseline for an objectively measurable claim.
- **Setup-aware evaluation** — evaluating a reel's idea against Dan's actual tools, projects, workflows and configuration.
- **Discovery roots** — configured locations where projects, tools, skills and configuration are discovered automatically.
- **Project profile** — a project's own root `PROJECT-PROFILE.md`, maintained by its agents and read by ITV.
- **ITV (Instagram to Value)** — this project.

## Repo pointers

- Roadmap: `docs/ROADMAP.md`
- Dependency map: `docs/dependency_map.md` (generated; not hand-edited)
- Adapters: `adapters/` (`test` required, `eval`/`smoke`/`deploy`/`healthcheck`/`latency`
  optional — see `DESIGN.md` §4 in the maestro repo for the full contract)
- Design docs: `CONTEXT.md`, `docs/adr/`, `docs/PLAN.md`, `PROJECT-BRIEF.md`

## Graduated-task markers (auto-maintained)

_Appended by `scripts/mark_task_complete.py` on graduation. The marker comment is what `scripts/check_roadmap_consistency.py` looks for; feel free to enrich the prose or move the entry into the relevant section above — just keep the marker._

- **01-runtime-evidence** — Runtime evidence: answer DATA-001 (QuotaPulse) and DATA-002 (runtime, sandbox, agents) (graduated 2026-10-08) <!-- graduated: 01-runtime-evidence -->
- **01-runtime-evidence-followups** — Review follow-ups of 01-runtime-evidence (graduated 2026-10-08) <!-- graduated: 01-runtime-evidence-followups -->
- **04-quota-adapter** — QuotaPulse adapter with protected-reserve scheduling; manual Reels outrank watches (graduated 2026-10-09) <!-- graduated: 04-quota-adapter -->
- **04-quota-adapter-followups** — Review follow-ups of 04-quota-adapter (graduated 2026-10-09) <!-- graduated: 04-quota-adapter-followups -->
