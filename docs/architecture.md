# Architecture

Ghosted is one Python engine with thin services around it, a SvelteKit front end, and a fictional target company (Northwind Signals) for the Lab.

## Components

Exported SVGs: [components](diagrams/components.svg), [shop lifecycle](diagrams/shop-lifecycle.svg), [one door run](diagrams/door-run-sequence.svg). Regenerate with `make diagrams`.

```mermaid
flowchart LR
  subgraph Browser
    W[SvelteKit web app<br/>apps/web]
  end
  subgraph API["API service (services/api)"]
    R[FastAPI routes<br/>auth, shops, domains, trust]
    SSE[SSE event stream]
    IN[Inbound webhook<br/>/api/inbound/email, /api/inbound/lab]
    RUN[Embedded runner<br/>or services/worker]
  end
  subgraph Engine["ghosted_engine (packages/engine)"]
    PC[Public check<br/>DNS + door detection]
    TS[Truth sheet<br/>crawl, rule + model claims]
    DR[Door engines<br/>form, chat, email]
    IB[Inbox<br/>parse, correlate, classify]
    AD[Adjudicator<br/>numeric, rules, model]
    SC[Scoring, revenue, leaks, fix drafts]
    GD[Guards<br/>ownership, allowlist, payment, CAPTCHA]
    GW[LLM gateway<br/>policy, cache, rate limits, recorder]
    ST[(Postgres<br/>queue, outbox, events, audit, llm_calls)]
  end
  subgraph External
    SITE[Founder's site, chat widget, inboxes]
    CF[Cloudflare Email Routing<br/>Email Worker]
    LLM[Open-weight or free-tier models<br/>Groq, OpenRouter :free, Ollama;<br/>Gemini for public text only]
    NW[Northwind Signals<br/>apps/lab, compressed clock]
  end
  W -->|/api, same origin| R
  W -->|EventSource| SSE
  R --> Engine
  RUN --> Engine
  DR -->|Playwright, allowlisted| SITE
  DR -->|Lab| NW
  NW -->|signed MIME| IN
  SITE -->|replies| CF -->|signed raw MIME| IN
  IN --> IB
  GW --> LLM
  TS --> GW
  AD --> GW
  IB --> GW
  Engine --> ST
```

- **Engine** (`packages/engine`, mypy `--strict`): all logic. Types at every boundary are Pydantic models in `domain.py`. Time only through an injected `Clock` (`RealClock` or `CompressedClock`); config only through `Settings`.
- **API** (`services/api`): FastAPI, thin. By default it runs the job runner in-process (ADR 0003), so a single free container serves the whole product. `services/worker` runs the same runner standalone.
- **Postgres**: the job queue (`SELECT ... FOR UPDATE SKIP LOCKED`, leases, idempotent keys, backoff; ADR 0002), the outbox for every outward action, events for SSE, the audit log, and `llm_calls` for the AI disclosure.
- **Northwind Signals** (`apps/lab`): a real website, chat widget and inboxes for a fictional company. Its team replies on a schedule set by the scenario, on a clock compressed 1080× (72 hours in 4 minutes). It sends real RFC 5322 messages, signed with HMAC, to the same inbound endpoint as production mail.

## Shop lifecycle

```mermaid
stateDiagram-v2
  [*] --> draft: Lab start, or real shop on a verified domain
  draft --> draft: read site, detect doors, list claims<br/>(founder confirms truth sheet, enters predictions)
  draft --> approved: founder approves plan (checkpoint)
  approved --> knocking: start: re-check ownership, anchor clock
  knocking --> watching: every door knocked (or failed, never retried blindly)
  watching --> adjudicating: watch window ends (72 h per door)
  adjudicating --> reported: verdicts, scores, leaks, fix drafts
  reported --> reported: founder challenges a verdict or corrects a reply (recompute)
  reported --> closed: close-out notes sent 7 days after the knock
  draft --> failed
  knocking --> failed: guardrail (ownership gone, etc.)
  watching --> failed
```

Each transition is a job on the Postgres queue. Every handler is idempotent; outward actions go through the outbox (`pending -> sending -> sent`). A row found in `sending` after a crash becomes `uncertain` and is reported, never resent: a buyer never receives the same knock twice (E8).

## One door run (sales inbox, real shop)

```mermaid
sequenceDiagram
  autonumber
  participant Q as Queue
  participant K as door.knock handler
  participant G as Guards
  participant O as Outbox
  participant M as Mail transport
  participant S as Founder's sales inbox
  participant CF as Cloudflare Email Worker
  participant I as /api/inbound/email
  participant C as Classifier
  Q->>K: claim job (lease 5 min)
  K->>G: domain still verified? team notice acked? (live DNS / file check)
  G-->>K: ok, or GuardrailViolation (shop stops)
  K->>O: stage knock:{run} then mark sending
  K->>M: send question as Maya (buyer+token@persona domain)
  M->>S: email
  K->>O: mark sent, record knock time
  S-->>CF: reply to buyer+token@...
  CF->>I: raw MIME, HMAC-signed
  I->>I: verify signature, encrypt raw MIME (30-day expiry)
  I->>C: parse, correlate by token, time from Date header (clamped)
  C-->>I: rules first, else model (private content: no training providers)
  I->>Q: update door run, emit SSE event, enqueue link checks
  Note over Q,K: at watch end: no person replied -> ghosted (verdict method "clock")
```

## Where judgement happens

| Decision | Who | Where in code |
| --- | --- | --- |
| Domain may be tested | Founder (proof + team notice) | `routes/domains.py`, re-checked in `shop/jobs.py::_guard_real` |
| Which facts are true | Founder (truth sheet) | `routes/shops.py` claims endpoints; approval blocked while any claim is unreviewed |
| What to knock on, when | Founder (plan approval) | `routes/shops.py::approve` |
| Reply kind | Rules, then model; founder can correct | `inbox/classify.py`, `POST /messages/{id}/kind` |
| Answer matches the site | Numeric rules, then model with quote verification; founder can challenge | `adjudicate/`, `POST /verdicts/{id}/challenge` |
| Fix goes live | Founder only, outside Ghosted | fixes are stored as drafts with a decision |

## Security boundaries

- Browser automation runs only on the verified domain and known vendor hosts (`guards/policy.py::Allowlist`); it stops at CAPTCHAs, login walls and payment fields.
- Untrusted text (chat answers, emails, page text) is wrapped in an untrusted-content envelope, and sentences addressed to an AI are removed before a model reads it (`injection.py`).
- `llm/policy.py` refuses to send private content (emails, transcripts, personal data) to a provider that trains on inputs.
- Inbound webhooks need an HMAC signature; transport is fixed by path, so a forged "Lab" placement cannot be claimed for real mail.
- Secrets live in `.env` only; gitleaks runs in CI.
