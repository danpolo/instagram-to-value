# Credentialless Instagram acquisition and validation


A previous Reel-ingestion implementation depended on a logged-in browser session from a spare Instagram account, which was blocked. To avoid repeating that failure, the new system will acquire selected Reels and watched-creator content without any Instagram account, login, authenticated cookies, or user session. It will use existing, proven tools: free credentialless providers or self-hosted open-source components, with no required paid service. Instagram Saved collections are not an automated intake mechanism. This boundary does not imply access to private content.


Before adopting an acquisition chain, the implementation agent must demonstrate successful retrieval of every Reel in a representative public-Reel test corpus, with the content and creator information needed by downstream evaluation and watchlisting. Record the full per-Reel results, artifact coverage, failures and tool limitations. If even one corpus Reel fails, the selected chain is not accepted: bring the acquisition decision back for alternative-tool discovery rather than silently weaken the requirement or introduce authenticated access. Passing this corpus gate is validation evidence, not a promise that all future Instagram content will always be retrievable.


We deliberately accept the risk of acquisition gaps or delays rather than trading away the no-account/no-cookie boundary for a more convenient scraper.

Dan supplies the DATA-003 corpus: 8–12 Reel URLs he knows are public, each with a one-line note identifying the creator, rough age, whether the content is spoken, captioned or music-text, and language. The implementation agent records exactly these URLs in a committed corpus file and adds a loader that rejects an empty corpus or duplicate URLs. DATA-003 reports results for exactly that list; the implementation agent must not invent corpus entries. This makes the acquisition gate reproducible against public examples supplied by Dan rather than examples selected by the implementation agent to suit the acquisition tools. (Dan, 2026-11-16)
