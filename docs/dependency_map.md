# Roadmap Dependency Map

**Auto-generated from `docs/ROADMAP.md` by `scripts/gen_dependency_map.py` — do not hand-edit.** Edit `docs/ROADMAP.md` and regenerate.

In-progress highlight: _none — orchestrator idle (`.orchestrator/state.json` present, `in_flight` empty)._

_Completed tasks are graduated out of `docs/ROADMAP.md` into `docs/PROJECT.md` (RAG product) / `docs/AUTONOMOUS_SYSTEM.md` (orchestrator); registry of record: `.orchestrator/completed_tasks.json` (4 graduated)._

```mermaid
flowchart TD
    classDef ready   fill:#3b82f6,color:#fff,stroke:none
    classDef blocked fill:#94a3b8,color:#fff,stroke:none
    classDef dan     fill:#f59e0b,color:#fff,stroke:none
    classDef held    fill:#8b5cf6,color:#fff,stroke:none
    classDef active  fill:#22c55e,color:#fff,stroke:none

    subgraph legend["Legend — node colour = why a task can / cannot run now"]
        direction LR
        Lready["ready<br/>runnable now (autonomous, deps met)"]:::ready
        Ldan["needs Dan<br/>runnable, waits on a human action / approval"]:::dan
        Lblocked["blocked<br/>waiting on an unfinished dependency"]:::blocked
        Lheld["held<br/>pinned out via hold:true — will not launch"]:::held
        Lactive["active<br/>in-flight now (from state.json)"]:::active
    end

    ITV-GATE0["ITV-GATE0 — Smoke-test Meta.ai scheduled output<br/>30 min of Dan's time over about 5 hours<br/>needs-dan · ?"]:::held
    ITV-IMPL-1["ITV-IMPL-1 — Build the registry and shared record types<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-2["ITV-IMPL-2 — Add capped zero-spend search and text routes<br/>110 min<br/>autonomous · ?"]:::held
    ITV-IMPL-3["ITV-IMPL-3 — Check the single global workflow profile<br/>100 min<br/>autonomous · ?"]:::held
    ITV-IMPL-4["ITV-IMPL-4 — Extract pointers from saved entries<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-5["ITV-IMPL-5 — Audit candidates and cap listicle research<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-6["ITV-IMPL-6 — Run the one Telegram consumer for selections and replies<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-7["ITV-IMPL-7 — Prepare reviewable changes and collect exact approvals<br/>110 min<br/>autonomous · ?"]:::held
    ITV-IMPL-8["ITV-IMPL-8 — Apply an approved change once and restore it<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-9["ITV-IMPL-9 — Run session-counted trials and ask Keep or Revert<br/>100 min<br/>autonomous · ?"]:::held
    ITV-IMPL-10["ITV-IMPL-10 — Prove the read-only planner boundary for agy and Claude Code<br/>110 min<br/>autonomous · ?"]:::held
    ITV-IMPL-11["ITV-IMPL-11 — Poll Meta.ai reports from Drive, read-only<br/>100 min<br/>autonomous · ?"]:::held
    ITV-IMPL-12["ITV-IMPL-12 — Parse real Meta.ai report text<br/>100 min<br/>autonomous · ?"]:::held
    ITV-IMPL-13["ITV-IMPL-13 — Wire the pilot and pass the offline release gate<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-14["ITV-IMPL-14 — Watch creators and send digests<br/>115 min<br/>autonomous · ?"]:::held

    ITV-IMPL-1 --> ITV-IMPL-3
    ITV-IMPL-1 --> ITV-IMPL-4
    ITV-IMPL-2 --> ITV-IMPL-5
    ITV-IMPL-3 --> ITV-IMPL-5
    ITV-IMPL-4 --> ITV-IMPL-5
    ITV-IMPL-1 --> ITV-IMPL-6
    ITV-IMPL-6 --> ITV-IMPL-7
    ITV-IMPL-7 --> ITV-IMPL-8
    ITV-IMPL-8 --> ITV-IMPL-9
    ITV-IMPL-7 --> ITV-IMPL-10
    ITV-GATE0 --> ITV-IMPL-11
    ITV-IMPL-1 --> ITV-IMPL-11
    ITV-GATE0 --> ITV-IMPL-12
    ITV-IMPL-1 --> ITV-IMPL-12
    ITV-IMPL-5 --> ITV-IMPL-13
    ITV-IMPL-9 --> ITV-IMPL-13
    ITV-IMPL-10 --> ITV-IMPL-13
    ITV-IMPL-11 --> ITV-IMPL-13
    ITV-IMPL-12 --> ITV-IMPL-13
    ITV-IMPL-13 --> ITV-IMPL-14
```
