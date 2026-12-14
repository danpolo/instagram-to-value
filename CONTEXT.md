# Instagram to Value — Context

This context defines project-specific language for Instagram acquisition and ingestion so design and implementation use the same boundaries.
## Terms

### Meta.ai acquisition

Native extraction by Dan's Meta.ai tasks into the private Drive inbox. ITV uses a scoped read-only Drive remote and holds no Instagram credentials or session. See [ADR 0005](docs/adr/0005-meta-drive-instagram-acquisition.md).
### Selected item

An Instagram post or Reel Dan saves or submits to the bot, or a supported YouTube link he submits. A bot-submitted Instagram link waits for matching Meta evidence. Saved, watch and bot entries with the same canonical ID share one item.
### Watched creator

An Instagram creator on the approved roster for routine Meta watch scans. A first-seen creator can have a pending backfill request before roster approval.
Avoid: followed account, subscribed creator.
### Acquisition validation gate

The requirement that the intended Meta account and Drive handoff pass all required representative cases, including annotated visual evidence, before live reliance.
Avoid: best-effort validation.
### Actionable outcome

A concrete next step derived from a reel that can improve, change, test, or deliberately preserve the user's setup. Manually selected reels require at least one actionable outcome; watched-creator reels may require none.
Avoid: insight, suggestion when no concrete next step exists.


### Measured evaluation

A comparison against the user's current baseline used when an idea claims an objectively measurable improvement, such as reduced token usage, latency, cost, or resource consumption. Integration requires evidence of advantage over the prior state.
Avoid: benchmark for qualitative changes that cannot be meaningfully reduced to a metric.


### Setup-aware evaluation

Evaluation of a reel-derived idea against the user's actual tools, projects, agent workflows, configuration, and relevant current state rather than against a generic environment.
Avoid: generic recommendation.


### Discovery roots

Configured directories or other known system locations where projects, installed tools, agent skills, and relevant configuration are automatically discovered. Outside these roots, inspection is targeted and on demand.
Avoid: unrestricted full-server scanning.


### Automation-relevant idea

A Reel idea that can produce a concrete benefit to the user's actual setup through agent execution, a one-time agent prompt, or conversion into a reusable script, skill or automated workflow. The adaptation itself must be feasible and safe within the project's normal approval policy.
Avoid: treating personally useful, manual-only advice as an ITV integration.


### Manual-only idea

A Reel technique requiring Dan to adopt or repeatedly perform manual steps when there is no useful agent-executable or automatable adaptation. It is irrelevant to ITV, produces no action or creator-score credit, and receives an explicit reasoned no-change disposition if Dan selected it manually.
Avoid: recommending manual behavioral change as an ITV action.


### No-action resolution

An explicit, evidence-backed decision that a selected Reel does not warrant a setup change, agent task or implementation. It satisfies the selected-Reel obligation to respond, without creating an action or increasing the creator's positive score.
Avoid: treating the absence of work as a silent failure or a completed improvement.


### Project profile

A general-purpose root-level PROJECT-PROFILE.md file using standardized Markdown, maintained by each project's own agents. It summarizes useful project context for the project itself and for ITV, which reads but does not maintain it; targeted live read-only inspection remains available.
Avoid: ITV-branded project files, ITV-generated project summary, or central project documentation that ITV must keep synchronized.
