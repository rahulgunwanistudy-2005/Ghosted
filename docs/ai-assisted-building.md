# AI-assisted building

Ghosted was built by Rahul Gunwani with **Claude Code** (Anthropic), used as a pair programmer across the whole repository: planning, writing code, tests and docs, running the test suites and evals, driving the browser for visual QA, and debugging. Rahul set the brief, the rules and the scope, and made the calls that need a person (accounts, consent, what to submit).

What that meant in practice:

- **Architecture and decisions** were proposed and recorded as ADRs (`docs/adr/`), each with the facts it relied on and the date they were checked.
- **Code** was written in small vertical slices, each ended by running ruff, mypy `--strict`, pytest and, for the web app, svelte-check, eslint and a build.
- **Evals** were written before tuning. When E2, E3 and E6 missed their bars, the misses were read one by one: real defects were fixed (numbers compared across topics, "monthly" not read as a billing period, "Every plan" read as a plan name, injected instructions reaching the model) and the remaining misses are reported, not hidden. A held-out injection set was written after the filter to measure generalisation honestly.
- **Visual QA** used Playwright screenshots of every screen at 1440 and 390 px in light and dark themes (`design/qa/before`, `design/qa/after`); the before set caught a 390 px overflow and missing list markers, fixed in the after set.

AI tools used to build (not at runtime):

| Tool | Use |
| --- | --- |
| Claude Code (Claude Opus) | Pair programming, tests, docs, evals, visual QA |
| Arcana UI `claude-design-pack` (MIT) | Design preset used as a token and spec source only (`design/DECISION.md`) |

Runtime AI is separate and listed in `docs/ai-disclosure.md`. Commits do not carry AI attribution trailers by the author's choice; this document is the declaration instead.
