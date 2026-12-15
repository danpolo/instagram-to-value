# Project — Instagram to Value

ITV turns Dan's Instagram saves into grounded recommendations and verified improvements to his global AI workflow. Meta.ai writes Saved and creator reports into private Drive. ITV reads the Google Doc text, merges tool and idea references in a local registry and validates claims against public sources and one local `WORKFLOW-PROFILE.md`.

Dan reviews each selected post's outcome and authorizes exact changes through the dedicated ITV Telegram bot. The environment owner applies authorized reversible changes. ITV observes the change during ordinary work and reports the evidence for Dan's Keep/Revert decision. Routine creator watch and backfill follow the first verified improvement.

## Source documents

- [PLAN revision 7](PLAN.md) defines design and release gates. [GOALS](GOALS.md) defines acceptance, including the 15 real-post qualification and live operator checks.
- [ROADMAP](ROADMAP.md) lists Gate 0 and the fourteen implementation lanes (held from Maestro, run as orchestrator lanes). [UPCOMING](UPCOMING.md) and the [dependency map](dependency_map.md) are generated from the roadmap.
- [CONTEXT](../CONTEXT.md) defines the terms. [DECISIONS](DECISIONS.md) and [ADR 0006](adr/0006-pointer-first-workflow-registry.md) record the current decisions.
- The [original project brief](../PROJECT-BRIEF.md) and [prior implementation](../README.md) document earlier work. The existing pytest adapter checks that implementation for regressions. Revision 7 acceptance also requires the new lane tests and operator evidence.

## Glossary

- **Selected post** — an Instagram post Dan saves or submits to the bot, or a YouTube link he explicitly submits.
- **Pointer** — a searchable tool, repository or technique, or a standalone prompt or rule.
- **Tool/Idea Registry** — the local record of distinct tools, ideas, source posts, claims and lifecycle decisions.
- **Workflow profile** — the local description of the global harnesses, tools, skills and capabilities used to check fit.
- **First value** — one real selected post produces a verified beneficial change that Dan keeps after its passive trial.

## Graduated-task markers (auto-maintained)

_Appended by `scripts/mark_task_complete.py` on graduation. The marker comment is what `scripts/check_roadmap_consistency.py` looks for; feel free to enrich the prose or move the entry into the relevant section above — just keep the marker._

- **01-runtime-evidence** — Runtime evidence: answer DATA-001 (QuotaPulse) and DATA-002 (runtime, sandbox, agents) (graduated 2026-10-08) <!-- graduated: 01-runtime-evidence -->
- **01-runtime-evidence-followups** — Review follow-ups of 01-runtime-evidence (graduated 2026-10-08) <!-- graduated: 01-runtime-evidence-followups -->
- **04-quota-adapter** — QuotaPulse adapter with protected-reserve scheduling; manual Reels outrank watches (graduated 2026-10-09) <!-- graduated: 04-quota-adapter -->
- **04-quota-adapter-followups** — Review follow-ups of 04-quota-adapter (graduated 2026-10-09) <!-- graduated: 04-quota-adapter-followups -->
