# GitHub portfolio preparation handoff

## Goal

Prepare the clean, tested Instagram-to-Value pipeline for a new public GitHub repository and portfolio pin. Stop after a publication-ready local commit; do not create the remote or pin it.

## Read first

- `/home/dan/.codex/AGENTS.md`, especially SymDex safety.
- Repository instructions, package metadata, source, tests, and `scripts/secrets_lib.py`.
- `/home/dan/.agent/diagrams/github-data-engineering-portfolio-audit.html`.
- Inspect whether the local `phase2` branch is merged before deciding what belongs in public history.

## In scope

- Write a recruiter-facing root README explaining ingestion, transformation/value extraction, schemas/state, failure handling, reproducibility, and architecture.
- Add a portfolio-safe `.gitignore`, safe `.env.example` if appropriate, license decision, CI, and concise local setup.
- Audit current files/history and both branches for credentials, PII, runtime outputs, and large files without printing values.
- Verify tests and decide whether `phase2` should be merged, retained locally, or excluded; never publish an unreviewed branch.
- Prepare one clean public-ready commit on `main`.

## Out of scope

- Do not create/push a GitHub repository or pin it.
- Do not publish tokens, downloaded personal data, scraped private content, or unreviewed branches.
- Do not rewrite or delete branches and do not run SymDex directly.

## Verification and report-back

- Report exact test totals (baseline observed before this handoff: 204 passed), runtime, and CI result if available.
- Report `phase2` merged/unmerged status and commit counts relative to `main`.
- Report tracked file count, secret-risk findings, and files larger than 10 MiB.
- Report prepared commit SHA and confirm `git status --short` is clean or enumerate exceptions.

## Suggested skills

- `superpowers:brainstorming` before README and public product framing.
- `superpowers:using-git-worktrees` if branch comparison needs isolation.
- `superpowers:verification-before-completion` before hand-back.

