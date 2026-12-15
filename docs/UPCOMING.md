# Upcoming Work — Plain-English Guide

**Auto-generated from `docs/ROADMAP.md` + `.orchestrator/state.json` by `scripts/gen_upcoming.py` — do not hand-edit.** This is the human-facing companion to the machine `docs/ROADMAP.md` and the `docs/dependency_map.md` graph: it explains *what* each pending task does, *why* it should help, and *what (if anything) you need to do*. Jargon is explained inline and in the [Glossary](#glossary) at the bottom.

_15 pending task(s). Completed work lives in `docs/PROJECT.md`, not here._

## At a glance

| Task | What | Status | Effort | Your move |
|---|---|---|---|---|
| **ITV-GATE0** | Smoke-test Meta.ai scheduled output | ⏸️ Held | 30 min of Dan's time over about 5 hours | — |
| **ITV-IMPL-1** | Build the registry and shared record types | ⏸️ Held | 120 min | — |
| **ITV-IMPL-2** | Add capped zero-spend search and text routes | ⏸️ Held | 110 min | — |
| **ITV-IMPL-3** | Check the single global workflow profile | ⏸️ Held | 100 min | — |
| **ITV-IMPL-4** | Extract pointers from saved entries | ⏸️ Held | 120 min | — |
| **ITV-IMPL-5** | Audit candidates and cap listicle research | ⏸️ Held | 120 min | — |
| **ITV-IMPL-6** | Run the one Telegram consumer for selections and replies | ⏸️ Held | 120 min | — |
| **ITV-IMPL-7** | Prepare reviewable changes and collect exact approvals | ⏸️ Held | 110 min | — |
| **ITV-IMPL-8** | Apply an approved change once and restore it | ⏸️ Held | 120 min | — |
| **ITV-IMPL-9** | Run session-counted trials and ask Keep or Revert | ⏸️ Held | 100 min | — |
| **ITV-IMPL-10** | Prove the read-only planner boundary for agy and Claude Code | ⏸️ Held | 110 min | — |
| **ITV-IMPL-11** | Poll Meta.ai reports from Drive, read-only | ⏸️ Held | 100 min | — |
| **ITV-IMPL-12** | Parse real Meta.ai report text | ⏸️ Held | 100 min | — |
| **ITV-IMPL-13** | Wire the pilot and pass the offline release gate | ⏸️ Held | 120 min | — |
| **ITV-IMPL-14** | Watch creators and send digests | ⏸️ Held | 115 min | — |

## ITV-GATE0 — Smoke-test Meta.ai scheduled output

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 30 min of Dan's time over about 5 hours  
**Depends on:** none — ready as soon as Maestro reaches it  
**How it runs:** you perform it (Maestro preps everything, then hands you one action)

**What & why.** Run the real Meta.ai scheduled tasks and see what lands in Drive before any code assumes its shape.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-1 — Build the registry and shared record types

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 120 min  
**Depends on:** none — ready as soon as Maestro reaches it  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Store posts, tools, sources, claims and delivery work in one local database. Replays add nothing twice.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-2 — Add capped zero-spend search and text routes

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 110 min  
**Depends on:** none — ready as soon as Maestro reaches it  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Fetch public evidence and ask a free text model, with hard limits and no paid fallback.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-3 — Check the single global workflow profile

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 100 min  
**Depends on:** ITV-IMPL-1 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Keep one dated description of Dan's harnesses, tools and skills, and share only its curated fields.

<details><summary>📖 Terms in this task</summary>

- **Workflow profile** — the local description of the global harnesses, tools, skills and capabilities used to check fit.

</details>

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-4 — Extract pointers from saved entries

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 120 min  
**Depends on:** ITV-IMPL-1 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Turn each saved entry into named tools and claims, drop empty comment-bait, and keep rebuttals.

<details><summary>📖 Terms in this task</summary>

- **Pointer** — a searchable tool, repository or technique, or a standalone prompt or rule.

</details>

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-5 — Audit candidates and cap listicle research

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 120 min  
**Depends on:** ITV-IMPL-2 ⏳ (still pending), ITV-IMPL-3 ⏳ (still pending), ITV-IMPL-4 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Check promising tools against primary sources and Dan's setup, at most five new ones per post.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-6 — Run the one Telegram consumer for selections and replies

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 120 min  
**Depends on:** ITV-IMPL-1 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Match links Dan sends to saved posts, reply once, and handle pick-list and merge questions.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-7 — Prepare reviewable changes and collect exact approvals

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 110 min  
**Depends on:** ITV-IMPL-6 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Show Dan the exact change, its risks and undo path, and accept only an approval for that version.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-8 — Apply an approved change once and restore it

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 120 min  
**Depends on:** ITV-IMPL-7 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Back up, apply the exact approved change once, and prove it can be undone.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-9 — Run session-counted trials and ask Keep or Revert

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 100 min  
**Depends on:** ITV-IMPL-8 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Watch the change across N real sessions, then ask Dan once whether to keep it.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-10 — Prove the read-only planner boundary for agy and Claude Code

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 110 min  
**Depends on:** ITV-IMPL-7 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Use an agent only to plan, with writes and commands verifiably blocked, on whichever quota has room.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-11 — Poll Meta.ai reports from Drive, read-only

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 100 min  
**Depends on:** ITV-GATE0 ⏳ (still pending), ITV-IMPL-1 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Export new and changed reports without ever writing to Drive, and keep failures visible.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-12 — Parse real Meta.ai report text

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 100 min  
**Depends on:** ITV-GATE0 ⏳ (still pending), ITV-IMPL-1 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** Split the real exported text into posts, keeping incomplete entries and naming what could not be read.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-13 — Wire the pilot and pass the offline release gate

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 120 min  
**Depends on:** ITV-IMPL-5 ⏳ (still pending), ITV-IMPL-9 ⏳ (still pending), ITV-IMPL-10 ⏳ (still pending), ITV-IMPL-11 ⏳ (still pending), ITV-IMPL-12 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** One command runs saved posts through the whole workflow; the 15 real posts must all come out right.

_auto (run `--refresh-explanations` for a fuller explanation)._

## ITV-IMPL-14 — Watch creators and send digests

**Status:** ⏸️ Held — Pinned out (`hold: true`) — Maestro will not launch it until the hold is cleared.

**Effort:** 115 min  
**Depends on:** ITV-IMPL-13 ⏳ (still pending)  
**How it runs:** Maestro runs it end-to-end autonomously

**What & why.** After the first kept improvement, process watched creators and backfill without duplicates.

_auto (run `--refresh-explanations` for a fuller explanation)._

## Glossary

_Every jargon term used above, defined once._

- **Selected post** — an Instagram post Dan saves or submits to the bot, or a YouTube link he explicitly submits.
- **Pointer** — a searchable tool, repository or technique, or a standalone prompt or rule.
- **Tool/Idea Registry** — the local record of distinct tools, ideas, source posts, claims and lifecycle decisions.
- **Workflow profile** — the local description of the global harnesses, tools, skills and capabilities used to check fit.
- **First value** — one real selected post produces a verified beneficial change that Dan keeps after its passive trial.
