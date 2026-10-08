# Roadmap Dependency Map

**Auto-generated from `docs/ROADMAP.md` by `scripts/gen_dependency_map.py` — do not hand-edit.** Edit `docs/ROADMAP.md` and regenerate.

In-progress (from `.orchestrator/state.json`): 01-runtime-evidence

_Completed tasks are graduated out of `docs/ROADMAP.md` into `docs/PROJECT.md` (RAG product) / `docs/AUTONOMOUS_SYSTEM.md` (orchestrator); registry of record: `.orchestrator/completed_tasks.json` (1 graduated)._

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

    01-runtime-evidence-followups["01-runtime-evidence-followups — Review follow-ups of 01-runtime-evidence<br/>autonomous"]:::ready
    02-acquisition-gate["02-acquisition-gate — Acquisition gate: compare credentialless tools and validate a varied public Reel corpus (DATA-003)<br/>autonomous"]:::held
    03-selected-intake["03-selected-intake — Telegram-selected URL intake, normalization, durable state and per-Reel response<br/>autonomous"]:::held
    04-quota-adapter["04-quota-adapter — QuotaPulse adapter with protected-reserve scheduling; manual Reels outrank watches<br/>autonomous"]:::ready
    05-setup-evaluation["05-setup-evaluation — Profile reader, fresh setup inventory, claim extraction and evaluation outcomes<br/>autonomous"]:::held
    06-safe-experiments["06-safe-experiments — Disposable untrusted-code execution and the privilege-request gate<br/>autonomous"]:::held
    07-approval-ledger["07-approval-ledger — Approval ledger: privileged-test and bounded integration-plan approvals<br/>autonomous"]:::held
    08-agent-executor["08-agent-executor — Route approved plans to project and global agents; verify and recover<br/>autonomous"]:::held
    09-operator-gates["09-operator-gates — Operator gates: provision bot access, answer privileged-test requests, approve real plans<br/>needs-dan"]:::held
    10-first-value["10-first-value — First value: one real selected Reel end to end, with an approved verified live change<br/>autonomous"]:::held
    11-profile-tooling["11-profile-tooling — PROJECT-PROFILE.md contract, one-time setup skill, placement guidance, deterministic validation<br/>autonomous"]:::held
    12-profile-rollout["12-profile-rollout — Roll out the profile setup across Dan's projects<br/>needs-dan"]:::held
    13-watchlist-ingestion["13-watchlist-ingestion — Watchlist: first-discovery backfill, ~daily new-Reel checks, retry/resume, dedup<br/>autonomous"]:::held
    14-screening-capacity["14-screening-capacity — Cheap screening, quota-aware budgeting, creator scoring, probation and conditional eviction<br/>autonomous"]:::held
    15-digest-retention["15-digest-retention — Daily watched-creator digest, per-proposal controls, outcome-tier retention<br/>autonomous"]:::held
    16-recovery-release["16-recovery-release — Metrics, interrupted-run replay, security regression and operational checks<br/>autonomous"]:::held

    02-acquisition-gate --> 03-selected-intake
    03-selected-intake --> 05-setup-evaluation
    04-quota-adapter --> 05-setup-evaluation
    05-setup-evaluation --> 06-safe-experiments
    06-safe-experiments --> 07-approval-ledger
    07-approval-ledger --> 08-agent-executor
    08-agent-executor --> 09-operator-gates
    09-operator-gates --> 10-first-value
    10-first-value --> 11-profile-tooling
    11-profile-tooling --> 12-profile-rollout
    10-first-value --> 13-watchlist-ingestion
    13-watchlist-ingestion --> 14-screening-capacity
    12-profile-rollout --> 14-screening-capacity
    13-watchlist-ingestion --> 15-digest-retention
    14-screening-capacity --> 16-recovery-release
    15-digest-retention --> 16-recovery-release
```
