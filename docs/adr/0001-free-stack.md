# ADR 0001: Free stack

- Status: accepted
- Date: 2026-12-11
- Facts below were read from the providers' own pages on 2026-12-11. Where a page did not state something, we say so rather than fill it in.

## Context

The Equal Access AI Policy allows only open-weight models or free tiers of commercial APIs at runtime. No purchased credits, no paid plans. Hosting has no such rule, but frugality is 15% of the rubric and judges must be able to test at no cost, so we stay on free resources everywhere.

## Decision: LLM providers (runtime)

| Provider | Use | Free terms as read | Data terms as read | Decision |
| --- | --- | --- | --- | --- |
| Groq, free plan | Primary for adjudication, extraction, form mapping | Free plan exists. The rate-limit table shows 30 RPM, 1K RPD, 8K TPM, 200K TPD for `openai/gpt-oss-20b`, `openai/gpt-oss-120b` and `qwen/qwen3.8-27b`, but the page labels those "base limits for the Developer plan". We size our limiter to these numbers and treat them as a ceiling, not a promise. OpenAI-compatible base URL `https://api.groq.com/openai/v1`. | "By default, Groq does not retain customer data for inference requests." Logs may be kept up to 30 days for abuse monitoring. Training use not mentioned. | **Use.** Open-weight models only. |
| OpenRouter `:free` models | Second in the fallback chain | 20 RPM. 50 requests per day when fewer than 10 credits were ever purchased. Buying credits raises this to 1000, which the policy forbids, so we **never buy credits** and size to 50 RPD. | Not stated on the limits page. | **Use** as fallback, open-weight `:free` models only. |
| Google AI Studio, free tier | Public website text only (truth-sheet extraction of the founder's public pages) | Free tier exists; per-model text limits are shown only inside AI Studio. | Free tier: Google "uses the content you submit ... to provide, improve, and develop Google products"; human reviewers may read inputs. | **Restricted.** Never send email bodies, chat transcripts or anything with personal data. Enforced in `llm/policy.py`. |
| Cerebras | none | No permanent free tier: a 30-day, $5 credit trial that needs a verified payment method. | Not stated. | **Rejected.** A card-gated trial is not "free to access" for everyone. |
| Ollama (local) | Offline fallback, CI-free development, evals | Open-weight models on our own hardware. | Nothing leaves the machine. | **Use** as last link in the chain and for self-hosted deployments. |

Every call is recorded in `llm_calls` (provider, model, tokens, latency, cache hit). `docs/ai-disclosure.md` is generated from that table.

## Decision: email

- **Inbound:** a team-controlled domain on Cloudflare Email Routing, routed to an Email Worker. The worker reads `message.raw` (documented) and POSTs it to `/api/inbound/email` with an HMAC-SHA256 signature. The Email Routing docs show `message.forward()` to verified addresses but do not show `fetch()` from the email handler; `fetch()` is a general Workers capability, and we verify it on the first deploy. Fallback: IMAP polling of a mailbox (`inbox/imap.py`). Limits as read: 25 MiB per message, 200 routing rules per domain.
- **Outbound** (close-out notes, persona emails to sales and support inboxes): Resend free plan, 100 emails per day, 3,000 per month, 3 custom domains. Our volume is a handful per shop.
- **Lab transport:** Northwind's simulated team builds real RFC 5322 MIME messages and POSTs them, signed, to the same inbound endpoint. The UI labels this "simulated transport". Parsing, correlation and classification are the production code paths.

## Decision: Postgres

**Neon free plan.** 1 GB per project, 100 CU-hours per project per month, scales to zero after 5 minutes idle (cannot be disabled on Free), and the page states Neon does not pause Free projects for inactivity. Supabase free pauses projects after one week of inactivity, which would break a weekly product, so it is the second choice. Locally and in CI: Postgres 16.

## Decision: hosting

| Option | As read | Decision |
| --- | --- | --- |
| Hugging Face Spaces (Docker) | Docker and Gradio Spaces now "require a paid plan to create" for personal accounts. | **Rejected.** |
| Render free web service | Spins down after 15 minutes without inbound traffic, ~1 min spin-up, 0.1 CPU and 512 MB, ephemeral disk, outbound SMTP blocked. | **Fallback** for the API with the embedded worker (ADR 0003). A Lab run keeps an SSE connection open, so the service stays awake for its 4 minutes. Not suitable for 72-hour real shops. |
| Oracle Cloud Always Free (Ampere A1) | The page returned HTTP 403 to our fetch; limits not verified by us. | **Preferred** for the always-on worker once Rahul creates the account and we verify the limits in the console. |
| Cloudflare Pages | 500 builds per month, 20,000 files, Functions count toward the Workers quota. | **Use** for the SvelteKit web app (static adapter + API calls) if we split web from API. |

## Consequences

- Rate limiting and caching are first-class: the gateway has a per-provider token bucket, a circuit breaker and a content-hash cache, and the Lab runs from cache after its first run.
- Any free-tier change is a config change (`GHOSTED_LLM_CHAIN`), not a code change.
- We re-check these pages before submission and update this ADR with the date.
