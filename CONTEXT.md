# Instagram to Value Context

This context defines project-specific language for Instagram acquisition and ingestion so design and implementation use the same boundaries.

## Language

### Credentialless acquisition

Retrieval of Instagram content using no Instagram account, login, credentials, authenticated cookies, or user session. It may use a free hosted provider or a self-hosted open-source tool.
Avoid: public scraping, anonymous scraping when the distinction could be confused with Instagram account privacy.

### Selected reel

A Reel URL intentionally sent by the user to the Telegram bot for ingestion.
Avoid: saved reel, interesting reel when referring to the system state.

### Watched creator

The Instagram creator associated with a selected reel whose eligible reels are subsequently discovered and ingested by the system.
Avoid: followed account, subscribed creator.

### Acquisition validation gate

The requirement that the chosen credentialless tool chain successfully acquires every reel in the representative test corpus before that acquisition design is accepted.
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

### Project profile

A general-purpose root-level PROJECT-PROFILE.md file using standardized Markdown, maintained by each project's own agents. It summarizes useful project context for the project itself and for ITV, which reads but does not maintain it; targeted live read-only inspection remains available.
Avoid: ITV-branded project files, ITV-generated project summary, or central project documentation that ITV must keep synchronized.
