# Roadmap Dependency Map

**Auto-generated from `docs/ROADMAP.md` by `scripts/gen_dependency_map.py` — do not hand-edit.** Edit `docs/ROADMAP.md` and regenerate.

In-progress (from `.orchestrator/state.json`): 02-acquisition-gate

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

    ITV-IMPL-1["ITV-IMPL-1 — Define the sealed Drive file contract<br/>autonomous"]:::held
    ITV-IMPL-2["ITV-IMPL-2 — Stage Drive evidence read-only with rclone<br/>autonomous"]:::held
    ITV-IMPL-3["ITV-IMPL-3 — Make intake and replay atomic in SQLite<br/>autonomous"]:::held
    ITV-IMPL-4["ITV-IMPL-4 — Block incomplete evidence before shortlisting<br/>autonomous"]:::held
    ITV-IMPL-5["ITV-IMPL-5 — Wire the dedicated bot to pending and selected intake<br/>autonomous"]:::held
    ITV-IMPL-6["ITV-IMPL-6 — Add bounded YouTube audio and exact-ID transcript intake<br/>autonomous"]:::held
    ITV-IMPL-7["ITV-IMPL-7 — Keep deterministic bounded server inventory local<br/>autonomous"]:::held
    ITV-IMPL-8["ITV-IMPL-8 — Supply project-owned profile bootstrap tooling<br/>autonomous"]:::held
    ITV-IMPL-9["ITV-IMPL-9 — Build the route-neutral offline evaluation slice<br/>autonomous"]:::held
    ITV-IMPL-10["ITV-IMPL-10 — Admit only eligible and reserved ITV agent tuples<br/>autonomous"]:::held
    ITV-IMPL-11["ITV-IMPL-11 — Enforce frozen role qualification and receipt checks<br/>autonomous"]:::held
    ITV-IMPL-12["ITV-IMPL-12 — Validate versioned executable plans with a fixture planner<br/>autonomous"]:::held
    ITV-IMPL-13["ITV-IMPL-13 — Qualify the narrow public search and fetch adapter<br/>autonomous"]:::held
    ITV-IMPL-14["ITV-IMPL-14 — Add receipt-gated zero-spend text routing<br/>autonomous"]:::held
    ITV-IMPL-15["ITV-IMPL-15 — Run the local screening and research slice<br/>autonomous"]:::held
    ITV-IMPL-16["ITV-IMPL-16 — Build the scoped Gemini batch export<br/>autonomous"]:::held
    ITV-IMPL-17["ITV-IMPL-17 — Reconcile Gemini batch results, deadlines and fallback<br/>autonomous"]:::held
    ITV-IMPL-18["ITV-IMPL-18 — Connect the selected analysis route to setup-aware evaluation<br/>autonomous"]:::held
    ITV-IMPL-19["ITV-IMPL-19 — Enforce the Claude Code read-only planner boundary<br/>autonomous"]:::held
    ITV-IMPL-20["ITV-IMPL-20 — Enforce the agy read-only planner boundary<br/>autonomous"]:::held
    ITV-IMPL-21["ITV-IMPL-21 — Wire shortlist-to-planner and freeze PLAN/REVISE cases<br/>autonomous"]:::held
    ITV-IMPL-22["ITV-IMPL-22 — Record independent scoped approvals in the dedicated bot<br/>autonomous"]:::held
    ITV-IMPL-23["ITV-IMPL-23 — Run and capture scoped disposable trials<br/>autonomous"]:::held
    ITV-IMPL-24["ITV-IMPL-24 — Dispatch approved project and global changes once<br/>autonomous"]:::held
    ITV-IMPL-25["ITV-IMPL-25 — Verify, roll back and recover an approved integration<br/>autonomous"]:::held
    ITV-IMPL-26["ITV-IMPL-26 — Prepare and record account and operator readiness gates<br/>needs-dan"]:::held
    ITV-IMPL-27["ITV-IMPL-27 — Trace the first explicitly approved real improvement<br/>needs-dan"]:::held
    ITV-IMPL-28["ITV-IMPL-28 — Roll out project-owned profiles after first value<br/>needs-dan"]:::held
    ITV-IMPL-29["ITV-IMPL-29 — Enable routine watch and bounded creator backfill<br/>autonomous"]:::held
    ITV-IMPL-30["ITV-IMPL-30 — Apply watch screening, scoring and capacity protection<br/>autonomous"]:::held
    ITV-IMPL-31["ITV-IMPL-31 — Deliver deduplicated digests and individual results<br/>autonomous"]:::held
    ITV-IMPL-32["ITV-IMPL-32 — Retain evidence according to outcome tier<br/>autonomous"]:::held
    ITV-IMPL-33["ITV-IMPL-33 — Qualify release recovery across the ITV workflow<br/>autonomous"]:::held

    ITV-IMPL-1 --> ITV-IMPL-2
    ITV-IMPL-2 --> ITV-IMPL-3
    ITV-IMPL-3 --> ITV-IMPL-4
    ITV-IMPL-4 --> ITV-IMPL-5
    ITV-IMPL-5 --> ITV-IMPL-6
    ITV-IMPL-6 --> ITV-IMPL-9
    ITV-IMPL-7 --> ITV-IMPL-9
    ITV-IMPL-9 --> ITV-IMPL-12
    ITV-IMPL-11 --> ITV-IMPL-12
    ITV-IMPL-9 --> ITV-IMPL-13
    ITV-IMPL-11 --> ITV-IMPL-13
    ITV-IMPL-9 --> ITV-IMPL-14
    ITV-IMPL-11 --> ITV-IMPL-14
    ITV-IMPL-13 --> ITV-IMPL-15
    ITV-IMPL-14 --> ITV-IMPL-15
    ITV-IMPL-9 --> ITV-IMPL-16
    ITV-IMPL-11 --> ITV-IMPL-16
    ITV-IMPL-16 --> ITV-IMPL-17
    ITV-IMPL-9 --> ITV-IMPL-18
    ITV-IMPL-10 --> ITV-IMPL-18
    ITV-IMPL-11 --> ITV-IMPL-18
    ITV-IMPL-10 --> ITV-IMPL-19
    ITV-IMPL-12 --> ITV-IMPL-19
    ITV-IMPL-10 --> ITV-IMPL-20
    ITV-IMPL-12 --> ITV-IMPL-20
    ITV-IMPL-12 --> ITV-IMPL-21
    ITV-IMPL-18 --> ITV-IMPL-21
    ITV-IMPL-21 --> ITV-IMPL-22
    ITV-IMPL-22 --> ITV-IMPL-23
    ITV-IMPL-23 --> ITV-IMPL-24
    ITV-IMPL-24 --> ITV-IMPL-25
    ITV-IMPL-25 --> ITV-IMPL-26
    ITV-IMPL-8 --> ITV-IMPL-27
    ITV-IMPL-26 --> ITV-IMPL-27
    ITV-IMPL-27 --> ITV-IMPL-28
    ITV-IMPL-27 --> ITV-IMPL-29
    ITV-IMPL-28 --> ITV-IMPL-30
    ITV-IMPL-29 --> ITV-IMPL-30
    ITV-IMPL-30 --> ITV-IMPL-31
    ITV-IMPL-31 --> ITV-IMPL-32
    ITV-IMPL-32 --> ITV-IMPL-33
```
