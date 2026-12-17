# AI disclosure

Ghosted uses AI models at runtime for four tasks. Everything else (door detection, DNS checks, timing, numeric checks, scoring, revenue, guardrails) is deterministic code. The Equal Access AI Policy allows only open-weight models or free tiers at runtime; Ghosted buys no credits and uses no paid plan. Paid calls are counted live on the Trust page and must stay at zero.

## Models and providers

Limits and data terms were read from each provider's own pages on 11 Dec 2026 (details and quotes in [ADR 0001](adr/0001-free-stack.md)).

| Provider | Model | Plan | Open weight | Trains on inputs | Allowed content | Limits we size to |
| --- | --- | --- | --- | --- | --- | --- |
| Groq | `openai/gpt-oss-20b` | Free plan | Yes | Not by default (logs up to 30 days for abuse) | Everything | 30 requests/min, 1,000/day |
| OpenRouter | `qwen/qwen-2.5-72b-instruct:free` | `:free` models, no credits ever bought | Yes | Not stated | Everything | 20/min, 50/day |
| Google AI Studio | `gemini-2.5-flash` | Free tier | No | Yes (may be used to improve products) | **Public page text only** | 10/min, 250/day |
| Ollama (self-hosted) | `qwen2.5:3b` (default), `qwen2.5:7b` | Open-weight on our hardware | Yes | No (nothing leaves the machine) | Everything | Local |

The chain is set by `GHOSTED_LLM_CHAIN` and tried in order. `llm/policy.py` refuses to send private content (email bodies, chat transcripts, personal data) to any provider marked as training on inputs, whatever the chain says.

**What ran for the numbers in this repository:** local Ollama only (`qwen2.5:3b`, and `qwen2.5:7b` for one eval comparison). No Groq or OpenRouter key was configured during development, so every measured call below is open-weight and on our own machine.

## What each task does

| Task | Model input | Model output | Checked by |
| --- | --- | --- | --- |
| `extract_claims` | Public page text | Candidate facts with verbatim quotes | Quote must appear on the page; headings dropped; rule-based claims added; founder confirms each |
| `map_form_fields` | Form field labels and the fictional persona | Values for fields rules could not fill | Never payment or identity data; payment fields stop the door |
| `classify_reply` | One email reply, after removing text addressed to an AI | Person, auto-reply, bot, marketing or bounce | Rules decide first; founder can correct any reply |
| `adjudicate` | A buyer question, the bot's answer (injection-stripped) and the closest confirmed facts | Supported, contradicted, not covered, or declined, with cited fact ids | Numeric checks run first; a "contradicted" verdict must cite a quote; founder can challenge |

## Measured usage (from `llm_calls`, 11 to 17 Dec 2026)

| Run kind | Task | Calls | Cache hits | Failed | Prompt tokens | Completion tokens | Mean latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lab | extract_claims | 42 | 2 | 3 | 16,023 | 6,366 | 8.8 s |
| Lab | adjudicate | 9 | 0 | 1 | 7,270 | 1,692 | 13.9 s |
| Lab | classify_reply | 4 | 2 | 1 | 347 | 48 | 9.2 s |
| Public check | (none) | 0 | | | | | |
| Real shop | (none run yet) | 0 | | | | | |

**Per Lab shop** (uncached calls, 6 shops): median 9 calls and about 6,200 tokens; maximum 10 calls. A real shop runs the same pipeline plus form mapping on an unfamiliar form, so we expect it to stay under the 25-call bar; no real shop has been measured yet. Failed calls are retried on the next provider; if all fail, the item becomes "Needs your review", never a guess.

Eval runs are recorded separately (`run_kind = eval`) and are not included above.

## AI-assisted building

The code, tests and docs were written with Claude Code as a pair programmer. See [ai-assisted-building.md](ai-assisted-building.md).
