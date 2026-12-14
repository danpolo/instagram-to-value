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

    ITV-IMPL-1["ITV-IMPL-1 — Export Meta reports from Drive<br/>110 min<br/>autonomous · ?"]:::held
    ITV-IMPL-2["ITV-IMPL-2 — Merge tool and idea evidence<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-3["ITV-IMPL-3 — Check a single global workflow profile<br/>100 min<br/>autonomous · ?"]:::held
    ITV-IMPL-4["ITV-IMPL-4 — Audit candidates against public evidence<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-5["ITV-IMPL-5 — Connect selected links and approvals in Telegram<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-6["ITV-IMPL-6 — Apply and restore an authorized change once<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-7["ITV-IMPL-7 — Observe trials and ask Keep or Revert<br/>110 min<br/>autonomous · ?"]:::held
    ITV-IMPL-8["ITV-IMPL-8 — Verify account handoff and first value<br/>120 min<br/>autonomous · ?"]:::held
    ITV-IMPL-9["ITV-IMPL-9 — Enable bounded creator watch and digests<br/>115 min<br/>autonomous · ?"]:::held

    ITV-IMPL-1 --> ITV-IMPL-2
    ITV-IMPL-2 --> ITV-IMPL-3
    ITV-IMPL-3 --> ITV-IMPL-4
    ITV-IMPL-4 --> ITV-IMPL-5
    ITV-IMPL-5 --> ITV-IMPL-6
    ITV-IMPL-6 --> ITV-IMPL-7
    ITV-IMPL-7 --> ITV-IMPL-8
    ITV-IMPL-8 --> ITV-IMPL-9
```
