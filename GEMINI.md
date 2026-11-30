# GEMINI.md

This repo is worked on by both Claude Code and Gemini. **Read `CLAUDE.md` first and follow it exactly**: the session
routine (pull `develop`, read `CLAUDE.md` + `docs/ROADMAP.md`, tell the owner in 3 lines where we left off; at the end
update status, session log and roadmap, commit, push to `develop`), the working rules (tests green before every
commit, money as `Decimal`, private storage, audit, EN + IT strings) and the code map. `CLAUDE.md` and `docs/` are the
single source of context; never keep anything important only in your own memory.

- Current task: `docs/PLAN_PAPER_FILES.md` (Next line in `CLAUDE.md`).
- Run commands in the VS Code terminal from the project folder. Tests: `docker compose exec web pytest`.
- The owner is not a developer: explain in plain language, one decision at a time, and wait for "go" before
  committing or deploying. Push only to `develop`; `main` is the live site and needs the owner's go-ahead.
- Only one AI edits files at a time. End commit messages with `Co-Authored-By: Gemini <noreply@google.com>`.
