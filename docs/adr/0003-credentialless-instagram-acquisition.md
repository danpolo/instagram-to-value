# Credentialless Instagram acquisition and validation

**Status** — Superseded by [ADR 0005](0005-meta-drive-instagram-acquisition.md) (2026-12-14).


A previous Reel-ingestion implementation depended on a logged-in browser session from a spare Instagram account, which was blocked. To avoid repeating that failure, the new system will acquire selected Reels and watched-creator content without any Instagram account, login, authenticated cookies, or user session. It will use existing, proven tools: free credentialless providers or self-hosted open-source components, with no required paid service. Instagram Saved collections are not an automated intake mechanism. This boundary does not imply access to private content.


Before adopting an acquisition chain, the implementation agent must demonstrate successful retrieval of every Reel in a representative public-Reel test corpus, with the content and creator information needed by downstream evaluation and watchlisting. Record the full per-Reel results, artifact coverage, failures and tool limitations. If even one corpus Reel fails, the selected chain is not accepted: bring the acquisition decision back for alternative-tool discovery rather than silently weaken the requirement or introduce authenticated access. Passing this corpus gate is validation evidence, not a promise that all future Instagram content will always be retrievable.


We deliberately accept the risk of acquisition gaps or delays rather than trading away the no-account/no-cookie boundary for a more convenient scraper.

Dan supplies the DATA-003 corpus: 8–12 Reel URLs he knows are public, each with a one-line note identifying the creator, rough age, whether the content is spoken, captioned or music-text, and language. The implementation agent records exactly these URLs in a committed corpus file and adds a loader that rejects an empty corpus or duplicate URLs. DATA-003 reports results for exactly that list; the implementation agent must not invent corpus entries. This makes the acquisition gate reproducible against public examples supplied by Dan rather than examples selected by the implementation agent to suit the acquisition tools. (Dan, 2026-11-16)

Dan runs the live acquisition gate from this server's IP; the implementation agent makes no request to Instagram. The implementation agent builds scripts/acquisition_gate.py to run the installed yt-dlp and gallery-dl anonymously, with a scrubbed environment, no cookie or login option, and spaced-out requests. The script writes per-item results JSON and a Markdown table and exits non-zero unless the committed evaluator passes the whole corpus. DATA-003 records the Dan-supplied corpus, tool comparison, artifact contract and exact one-line reproduction command, with live results explicitly marked 'pending Dan's run'. The implementation agent cannot run the tools here to check their flags, so Dan's first real run may require a flag fix. This separates preparation of reproducible validation from live requests under Dan's control while preserving the credentialless boundary and whole-corpus acceptance requirement. (Dan, 2026-11-16)
