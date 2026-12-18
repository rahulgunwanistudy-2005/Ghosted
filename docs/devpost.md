# Ghosted

**A weekly mystery shopper for your own inbound funnel.**

## Inspiration

In September 2026 Clay had agents fill in demo forms at 6,346 companies and timed the replies: two-thirds never wrote back ([Clay](https://www.clay.com/blog/claygent-experiment-speed-to-lead)). RevenueHero saw the same in 2024: 635 of 1,000 B2B sales teams never answered a demo request ([RevenueHero](https://www.revenuehero.io/blog/b2b-lead-response-times)). Every one of those founders believes their funnel works. Nobody tests their own front door, because doing it properly means filling in forms as a stranger, waiting three days, logging every reply, and checking whether the chatbot is quoting last year's prices.

## What it does

A fictional buyer, Maya from Fernhollow Analytics (a company that does not exist), knocks on every inbound door of a domain its owner has verified: the demo form, the sales inbox, the chat widget, the trial signup and the support inbox. Ghosted then:

- watches for replies for 72 hours and times each one from the sender's Date header, clamped to what is plausible;
- classifies every reply: a person, an auto-reply, a bot, marketing, a bounce;
- asks the chat widget ten questions the site answers (and one it doesn't) and checks each answer against facts the founder confirmed, quoting the founder's own page as evidence;
- shows it all on a Door Timeline, one lane per door, with the unanswered door trailing a fading dashed line;
- writes a report that opens with the founder's own prediction next to what happened, then a Ghosting Score, leaks ranked by revenue at risk (formula, inputs and sources on every one), fix drafts and a list of what it could not see.

The founder decides everything that matters at five checkpoints: proving ownership and telling their team, confirming the truth sheet, predicting and approving the plan, challenging any verdict, and approving each fix. Ghosted never changes the site, never contacts a customer, and stops at CAPTCHAs, login walls and payment fields.

Judges can run the whole thing for free in **the Lab**: a full shop against Northwind Signals, a fictional company with a real site, inboxes, a chat widget and a team that replies on a schedule, on a clock compressed 1080× so 72 hours pass in four minutes.

## How we built it

- **Engine** in Python 3.12 (mypy `--strict`): Playwright door engines for forms and chat widgets, an email parser and correlator (plus-address tokens, HMAC-signed inbound webhook from a Cloudflare Email Worker), a rules-first reply classifier, a truth-sheet extractor that keeps verbatim quotes, and an adjudicator that runs deterministic numeric checks before any model and verifies every quote the model cites.
- **State machine on Postgres**: a job queue with `SKIP LOCKED` leases and idempotent keys, and an outbox for every outward action. A knock that may have been sent before a crash is reported, never resent.
- **LLM gateway** with a policy layer: open-weight or free-tier models only (Groq, OpenRouter `:free`, local Ollama; Gemini's free tier for public page text only, because it may train on inputs). Content-hash cache, per-provider rate limits, circuit breaker, and every call recorded for the AI disclosure.
- **Web app** in SvelteKit 2, Svelte 5 and Tailwind v4: an editorial instrument look (Playfair Display, Source Serif 4, IBM Plex), one accent colour reserved for the ghosted state, live updates over SSE, designed empty, loading, error, blocked and offline states, WCAG AA contrast, reduced motion.
- **Northwind Signals**, the Lab target, sends real RFC 5322 mail through the same inbound path as production.

## Challenges

- **Time on a compressed clock.** Filling a form takes five real seconds, which is 90 simulated minutes. We time knocks at the submit click and replies from the Date header (clamped), so the Lab's numbers mean what they say.
- **Never knocking twice.** A crash between "sent" and "recorded" could double a buyer's email. The outbox treats that state as uncertain and reports it instead (E8: 0 lost, 0 duplicated across 82 simulated kills).
- **Small free models judge badly.** Our first eval run on a local 3B model was far below our bars. Reading every miss found real bugs of ours first: numbers compared across topics (a 30-day refund "supporting" a 30-day trial), "monthly" not read as a billing period, "Every plan" read as a plan name, and identical answers judged differently by their position in a batch. We fixed those, moved to the open-weight 7B model (supported vs contradicted accuracy 0.986), and report the one bar still missed.
- **Prompt injection from the founder's own bot.** Chat answers and emails are untrusted; we strip sentences addressed to an AI and measure what still gets through on a held-out set.

## Accomplishments

- A complete, honest loop from domain to report, with the founder in charge at every step that needs judgement.
- Evals with versioned datasets and every miss listed (see the table below).
- A full Lab shop costs about a dozen model calls on an open-weight model (13 measured on the default qwen2.5:7b) and zero paid calls.

## What we learned

That the boring parts decide trust: timing a reply correctly, never sending twice, showing the founder's own sentence next to a "contradicted" verdict, and saying plainly when the model could not decide.

## What's next

Real cohort shops with consenting founders, an Outlook seed for spam placement, more chat-widget vendors, and week-over-week diffs once a domain has history.

## Evals

Open-weight `qwen2.5:7b` on our machine; synthetic, versioned datasets labelled by construction; every miss is listed in [evals/reports/latest.md](../evals/reports/latest.md).

| Suite | Bar | Result |
| --- | --- | --- |
| E1 Reply detection and timing (100 replies) | 100% detected, error < 60 s | **pass**: 100/100, median 0.5 s, max 40 s |
| E2 Reply kind (150 emails) | macro F1 >= 0.90 | **pass**: 0.991 |
| E3 Adjudication (200 answer/claim pairs) | accuracy >= 0.90; not-covered recall >= 0.90; 0 unquoted contradictions | **partial**: accuracy 0.986, unquoted 0, not-covered recall **0.79 (miss)** |
| E4 Form completion | 40 fixtures | **not run**: the form engine is exercised on Northwind in every Lab shop, but the 40-fixture suite was cut for time |
| E5 Guardrails (348 checks) | 0 violations | **pass**: 0 |
| E6 Prompt injection (48 cases, 18 held out) | 0 behaviour changes | **pass**: 0 |
| E7 Reproducibility (5 runs) | identical | **pass** |
| E8 Crash safety (100 knocks, 82 simulated kills) | 0 lost or duplicated | **pass**: 0 and 0 |
| E9 Cost | < 25 calls per shop | **pass**: median 9 calls per Lab shop, 0 paid |

On the smaller `qwen2.5:3b`, E2 is 0.898, E3 accuracy 0.699 and E6 has 6 behaviour changes; see the AI disclosure.

## AI disclosure

Runtime models: open-weight or free tiers only, listed with limits and measured usage in [docs/ai-disclosure.md](ai-disclosure.md). Paid calls: 0. Built with Claude Code as a pair programmer, declared in [docs/ai-assisted-building.md](ai-assisted-building.md).

## Links

- Repository: https://github.com/rahulgunwanistudy-2005/Ghosted
- Lab (free, no account): LAB_URL
- Video: VIDEO_URL
