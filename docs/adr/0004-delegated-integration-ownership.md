# Delegate integrations to project-owned and environment-appropriate agents


Instagram to Value (ITV) will coordinate evaluation and integration, rather than become a separate coding environment that changes every project itself. After the user approves a bounded integration plan in Telegram, project-specific changes are delegated to an agent working within the affected project's own repository and existing instructions, skills, and workflow. Global changes—shared agent skills, CLI installations, server configuration or common tools—are delegated to an agent with appropriately scoped access to the target environment.


ITV remains responsible for routing work, tracking plan scope, collecting verification evidence, reporting outcomes, and coordinating recovery or rollback where feasible. A material deviation from an approved plan requires a new approval; delegation does not grant standing write permission. Separate authorization for privileged evaluation and the persistent-mutation approval boundary are defined in ADR 0001.


This was chosen over having one ITV-controlled implementation agent modify everything directly: it preserves each project's operational context and ownership, avoids duplicating agent workflows, and limits cross-project changes. The trade-off is that ITV must integrate with existing agent runners and handle their failures rather than assuming a single universal executor.
