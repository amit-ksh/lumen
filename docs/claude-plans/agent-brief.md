# Brief for agents working in the `claude/program` worktree

Read this before starting any workstream.

- **Worktree:** `D:\personal\apps\mediguard\.claude\worktrees\program`. Branch `claude/program`. Run everything from here.
- **Off limits:** the main checkout `D:\personal\apps\mediguard`, its containers (`mediguard-db-1`), the ports 3000/3001/8000/5432/55432/9200, and `C:\Users\<user>\.codex\**`. Codex is working there. Never stop other processes or containers.
- **Environment:** see the "## Environment" section of `docs/claude-program.md`. Our ports are dev DB 55440, test DB 55441, API 8010 and web 3010. Use `.venv/Scripts/python.exe`, not system Python. The demo credentials file is `data/generated/local-demo/credentials.json`; never print its passwords into docs, commits or reports.
- **Rules:** `AGENTS.md` is binding (product boundaries, tenant scoping, idempotency, no payload, no clinical advice, no fabricated results). Load the relevant `.agents/skills/mediguard-*` skill for your domain.
- **Plans:** features are in `docs/claude-plans/features.md`, the UI spec in `docs/claude-plans/ui-revamp.md`.
- **Docs:** program checkpoint docs use `docs/cNNN-*.md`; take the next free number with `ls docs | grep ^c`. ADR numbers are reserved in features.md. Migrations follow the numbering in features.md. Before creating one, confirm the head with `alembic heads` and check that the `down_revision` matches.
- **Contracts:** after any API change, run `pnpm api:generate`, then `pnpm api:check`. The generated client goes in the same commit.
- **Gates:** run what applies before committing. Use `scripts/mg.py lint`, strict typing, the scoped `pytest` with PostgreSQL against `.env.test` (port 55441), `pnpm test:client`, `pnpm format:check` and `pnpm build`. For UI work, also run the relevant `tests/app` specs. Never weaken a test. Record the real commands and results in your checkpoint doc.
- **Committing in a shared worktree:** other agents commit here at the same time. Stage only your own paths explicitly (`git add <paths>`), never `git add -A` or `.`. If `index.lock` exists, wait a few seconds and retry; never delete it. End commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Status:** when your item is done, update its row in `docs/claude-program.md` to `DONE (<sha>)`, and add a one-line entry under `## Log`.
- **Report:** under 200 words, covering what was built, the commits, the real test results, and anything left open or gated.
- **Shared working tree hazard:** every agent in this worktree imports the same uncommitted code. Another agent's half-finished model or migration edits will break your test runs; the drift is not your bug. So: at most ONE implementation agent changes the API, models or migrations at a time. Verification runs go in the pinned checkout `.claude/worktrees/verify` (`git -C .claude/worktrees/verify checkout --detach <sha>`, then `uv sync --locked --all-packages` there), never in this tree while another agent is editing.
