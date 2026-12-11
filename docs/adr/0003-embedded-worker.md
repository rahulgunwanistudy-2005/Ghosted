# ADR 0003: Worker embedded in the API process by default

- Status: accepted
- Date: 2026-12-11

## Context

Free hosting tiers give one small always-on container, sometimes one that sleeps when idle. Two processes (API and worker) double the footprint.

## Decision

With `GHOSTED_EMBEDDED_WORKER=true` (default) the API starts the job `Runner` in its own event loop. The same `Runner` also runs standalone (`ghosted-worker`) when `GHOSTED_EMBEDDED_WORKER=false`. Both use the Postgres queue (ADR 0002), so two or more runners can coexist safely; switching modes needs no code change.

Requests that enqueue work `poke()` the runner so a due job starts at once; otherwise it polls every second.

## Consequences

- One container to deploy. Browser runs (Playwright Chromium) share its memory; concurrency is capped at 4 jobs per process.
- If the host sleeps, timers fire late, never early or twice. Lab shops run within one active session, so this does not affect the demo. Real shops on a sleeping host are delayed and the delay is recorded (simulated time is real time there).
- If the host sleeps during a **Lab** shop, the compressed clock keeps counting: one real minute asleep is 18 simulated hours. Knocks or replies that land after the watch window are reported as such; doors whose knock never finished are marked failed at watch end instead of holding the shop open. Run the Lab on a host that stays awake.
