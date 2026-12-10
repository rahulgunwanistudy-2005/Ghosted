# ADR 0002: Jobs on Postgres with SKIP LOCKED

- Status: accepted
- Date: 2026-12-11

## Context

A shop is a chain of timed steps: prepare, start, one knock per door, watch end (72 simulated hours later), adjudicate, report, close-out after 7 days. Steps must survive restarts, run at a set time, never run twice concurrently, and never repeat an external side effect.

## Decision

- A `jobs` table with a unique `key` per step. `enqueue` is `INSERT ... ON CONFLICT DO NOTHING`, so scheduling the same step twice is a no-op.
- Workers claim due jobs with `SELECT ... FOR UPDATE SKIP LOCKED` inside an `UPDATE ... RETURNING`. A job whose worker died is reclaimed after a 5-minute lease.
- Failures retry with exponential backoff (2^n s, max 300 s) up to 5 attempts, then go `dead` and stay visible. Guardrail violations go `dead` at once and stop the whole shop (`shop.stopped` event, reason shown).
- External side effects (form submit, email send, close-out note) go through an `outbox` row: `pending -> sending -> sent`. Only one caller can move a row from `pending` to `sending`. A row stuck in `sending` past a 10-minute lease belonged to a worker that crashed mid-call; it becomes `uncertain` and is **never retried**. The door is reported as failed, with the reason. We trade a possible missing knock (visible) for zero duplicate knocks on a founder's real team.

## Alternatives rejected

- Redis/RQ, Celery: a second stateful service on a free tier for no gain at our volume (tens of jobs per shop).
- Cloud schedulers: vendor lock-in and a second source of truth for shop state.

## Consequences

One database is the whole system state; a judge can read every step of a shop from three tables (`jobs`, `outbox`, `events`).
