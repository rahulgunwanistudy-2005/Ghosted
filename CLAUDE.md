# Ghosted: conventions for future sessions

Ghosted is a weekly mystery shopper for a founder's own inbound funnel. Read `docs/brief.md` first, then `docs/architecture.md`.

## Hard rules
- Runtime models: open-weight or free tiers only. Never add a paid provider, never buy credits (Equal Access AI Policy). See `docs/adr/0001-free-stack.md`.
- Never send email bodies, chat transcripts or personal data to a provider that trains on inputs. `ghosted_engine.llm.policy` enforces this; do not bypass it.
- No code path writes to the founder's site, DNS, CRM or chatbot. Fixes are drafts.
- Real-shop actions re-check domain verification at execution time (`ghosted_engine.guards`).
- No CAPTCHA solving, no payment fields, no login bypass.
- Every number in the UI is computed or cited. No fake data presented as real.
- Secrets live in `.env` only. `.env.example` is the template.
- Commits: conventional messages, no AI attribution trailers. AI-assisted building is declared in `docs/ai-assisted-building.md` instead.

## Layout
- `packages/engine` (`ghosted_engine`): the agent. Pure logic plus `store/` (SQLAlchemy models, queue, outbox) and `shop/` (state machine). mypy --strict.
- `services/api` (`ghosted_api`): FastAPI routes, SSE, inbound email webhook. Thin.
- `services/worker` (`ghosted_worker`): job runner entrypoint. Thin.
- `apps/lab` (`ghosted_lab`): Northwind Signals, the fictional Lab target with scenarios.
- `apps/web`: SvelteKit 2 + Svelte 5 + Tailwind v4 front end.
- `evals/`: suites E1 to E9, `make evals` writes `evals/reports/latest.md`.

## Commands
- `make check`: ruff, mypy, pytest, web checks.
- `make dev`: API + worker (embedded) + Lab + web.
- `make evals`: all eval suites.
- Tests need Postgres at `GHOSTED_DATABASE_URL` (default `postgresql+asyncpg://localhost/ghosted_test`).

## Style
- Types at every boundary (Pydantic models). No untyped dicts across modules.
- Config only through `ghosted_engine.config.Settings`. No `os.environ` elsewhere.
- Time only through an injected `Clock`. Never `datetime.now()` in engine logic.
- Every external call has a timeout and raises a typed error from `ghosted_engine.errors`.
- Minimal comments; only for non-obvious behaviour.
