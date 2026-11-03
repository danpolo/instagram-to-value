# Agent Data Request — Instagram to Value


## Purpose


Collect facts unavailable from this ChatGPT session so the implementation agent can build the agreed system without inventing interfaces or weakening the hard credentialless-acquisition gate. This is evidence collection, **not** authorization to redesign or mutate live settings.


**Repository / revision:** New implementation repository and branch not yet established; report the exact repository, branch and commit inspected. The old `danpolo/instagram-to-value` code is a prior attempt, not an authoritative architecture.


## Collection rules


- Preserve DATA-001 / DATA-002 / DATA-003 IDs in the return report.
- Prefer direct file inspection, deterministic CLI output, minimal read-only tests and captured actual errors over estimates.
- Do not reveal secrets, tokens, private code contents, OAuth state or sensitive file paths unnecessarily. Redact output.
- Do not create or use Instagram accounts or authenticated cookies and do not install privileged tools to collect facts.
- Collect evidence; do not turn a failed acquisition gate into a weaker criterion.
- Return a report, with each request's inspected revision, methods, findings, supporting file paths, and blockers.


## Requests


### DATA-001 — QuotaPulse canonical provider selection and telemetry


**Blocked decision:** Exact AGY/Codex/Claude scheduling adapter and safe protected-reserve implementation.


**Need to know:** Where the existing server-side QuotaPulse implementation lives; how it defines weekly usage pace and chooses the provider with the highest pace; whether it has a stable machine-readable CLI/API/data file; provider freshness/update frequency; which quota variables represent weekly and short-window pressures; error and stale-data behaviors; whether invoking it has any cost or side effects.


**Why ChatGPT cannot obtain it:** The live code, current quota state and local CLI are on the user's server, not in this chat.


**Collection instructions:**
1. Locate actual QuotaPulse installation/configuration and relevant launch scripts. Read their selection code and command help; do not assume that the name or numeric sign of 'pace' is intuitive.
2. Run only non-destructive read/status queries and capture a redacted sample output, timestamp and failure/staleness behavior, if testable.
3. Report the exact invocation/interface and a few representative selection examples from real code or deterministic test fixtures.


**Return:** Paths and revisions, selection algorithm as documented by source excerpts, fields and units, refresh/staleness, safe invocation and sample result, supported providers, any missing data.


**Do not:** Build a new quota model, change QuotaPulse, fabricate values or consume paid quota to gather basic facts.


### DATA-002 — Deployment, sandbox and agent integration capabilities


**Blocked decision:** Safe adapter implementations for live project inspection, disposable experiments, and approved delegation to project/global agents; operator-only integration actions.


**Need to know:** OS and runtimes; available Docker/rootless-container or equivalent isolation, mount/network restrictions; non-secret project root locations; locations of shared skills/instructions; existing CLI agent invocation and any headless/noninteractive constraints; available Telegram bot configuration mechanism; which changes require operator privileges.


**Why ChatGPT cannot obtain it:** Requires inspection of the current private home-server and user-specific agent configuration.


**Collection instructions:**
1. Inspect runtime versions, user/group privileges, service manager and supported isolation features non-destructively; do not list tokens or mount private data into tests.
2. Inventory a bounded set of known project roots, agent instruction locations and shared-tool locations; record examples of project-local and global agent entry points.
3. Identify the minimum paths/permission surfaces for invoking existing project agents from the coordinator and the clean rollback boundaries; report known missing requirements rather than choosing unapproved workarounds.
4. Describe operator-only setup for bot credentials, any privileged install, and approvals, without copying secret values.


**Return:** Redacted capabilities matrix, relevant commands/paths, security limitations, runnable agent entry points, and explicit operator tasks.


**Do not:** Run third-party repositories, mutate projects, read private secrets or treat the old ITV repository as a required base.


### DATA-003 — Representative credentialless Instagram acquisition gate


**Blocked decision:** Acceptance of the Instagram acquisition chain; all processing that requires reliable retrieved Reel content.


**Need to know:** Which existing *free*, currently operational credentialless tools can fetch Reel content and discover creators/Reels without any Instagram account, login/session or cookie; per-Reel success and artifact completeness on a representative corpus; limits and failure patterns.


**Why ChatGPT cannot obtain it fully:** Reliable validation depends on reproducible runs from the planned deployment environment, the actual candidate tools, live availability and a representative local test corpus.


**Collection instructions:**
1. Assemble a reproducible corpus of public Reel URLs from multiple creators, ages, and content presentations (e.g. captioned, spoken video, music/text-driven, language variation and long/short where possible). Record selection method, number, public visibility and what a successful acquisition must contain. Do not include private content.
2. Document evaluated existing providers/open-source tools, required price and credentials, license and any operational limitations. Reject options that require Instagram authentication or paid use.
3. In an isolated/test environment, run the candidate chain against **every** corpus item, saving redacted per-item results, acquisition attempts, metadata/media/transcription input availability, errors, runtime and resource usage. A chain passes only if **every** representative Reel is successfully acquired under the agreed content contract.
4. If any fail, document the exact failures and stop adoption; bring the acquisition decision back to the grill for alternative discovery. Do not switch to Instagram account/cookie approaches.
5. Include the proposed minimum acquisition artifact contract as an evidence-backed candidate (canonical Reel URL/ID, creator ID, publish time if available, caption, retrievable media and sufficient inputs for transcription/analysis); explicitly mark missing or unreliable fields.


**Return:** Corpus manifest, tool versions/sources, complete success/failure matrix, material artifact coverage, costs/auth requirements and exact reproduction command.


**Do not:** Declare partial success sufficient, manufacture missing artifacts, claim a live rate without evidence, or make product-level fallback decisions.


## Expected return


Provide a report with separate DATA-001, DATA-002 and DATA-003 sections: concise factual answer; repository/commit; commands and methods; redacted evidence and relevant file paths; any uncollected facts or uncertainty. Do not make design decisions on the user's behalf. A DATA-003 failure explicitly blocks acceptance of the acquisition design; independent work can continue.
