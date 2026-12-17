# Responsible AI

## What Ghosted does

A fictional buyer (Maya Okonkwo-Lind, Head of RevOps at Fernhollow Analytics, a company that does not exist) knocks on the inbound doors of a domain its owner has verified: the demo form, the sales inbox, the chat widget, the trial signup and the support inbox. It watches for replies for 72 hours, checks chatbot answers against facts the founder confirmed, and reports leaks with fix drafts.

## Data used and where it goes

| Data | Source | Stored | Sent to a model? |
| --- | --- | --- | --- |
| Public page text | Founder's site | Claims with quotes, page URLs | Yes, for claim extraction. Gemini's free tier (which may train on inputs) is allowed only for this public text. |
| Chatbot answers | Founder's widget | Transcript, verdicts | Only to providers that do not train on inputs (Groq, OpenRouter `:free`, local Ollama). Enforced in `llm/policy.py`. |
| Email replies | Founder's team | Parsed text, headers summary, timings; raw MIME encrypted | Only to non-training providers, only when rules cannot classify it, after removing text addressed to an AI. |
| Founder account | Founder | Email address, decisions in the audit log | No. |
| Model usage | Ghosted | `llm_calls`: provider, model, tokens, latency, cache hit | Not applicable. Shown live on the Trust page. |

## Privacy and retention

- Raw received email is encrypted at rest with a Fernet key and deleted by a daily job after 30 days (`maintenance.purge_mime`). Parsed text and verdicts stay with the report so it remains reproducible.
- Email bodies are rendered as plain text: HTML, images and tracking pixels are never loaded.
- Secrets live in `.env` only; gitleaks runs on every push.
- No third-party analytics or trackers in the web app.

## Consent model

- **Real shops:** only on domains whose owner proved control (DNS or well-known file), re-checked before every knock, and only after the owner confirms their team has been told that a test may arrive. One real shop per domain per 7 days.
- **Cohort comparisons:** opt-in per domain, revocable at any time (`cohort-consent` with `revoke=true`), audited.
- **The Lab** targets Northwind Signals, a fictional company we run. No real person is contacted.

## The close-out note

After the watch window, every thread the buyer opened receives a short note: this was a mystery-shopper test commissioned by the company itself, no action is needed, and the buyer does not exist. The owner can turn it off per domain. In the Lab it is recorded but not sent.

## Mystery-shopping ethics

Mystery shopping is an established practice when the business commissions it. Ghosted keeps to that frame:
- the owner commissions every real shop and their team is told in advance that tests happen;
- the persona is clearly fictional and never impersonates a real person or company;
- no CAPTCHA is solved, no login is bypassed, no payment field is touched (the door is reported as blocked instead);
- nothing is bought, no card details are entered, nothing is posted publicly;
- the buyer never sends the same knock twice, even after a crash (E8);
- no code path writes to the founder's site, DNS, CRM or chatbot: fixes are drafts.

## Known limitations

- **CAPTCHAs, login walls, payment fields** stop a door. It is reported as blocked and not scored.
- **Offline or human-only chat widgets** are reported as offline; the handoff wait is bounded.
- **Spam placement** is checked with a single Gmail seed. Outlook filtering can differ and is listed as a coverage gap.
- **One sample.** One buyer knocks once per window; a single shop can catch a bad day.
- **Model error rates** (from `evals/reports/latest.md`, open-weight `qwen2.5:7b`): reply-type macro F1 0.991; supported vs contradicted accuracy 0.986; not-covered recall 0.79, below our 0.90 bar, because an evasive answer ("we take security very seriously") to a SOC 2 question is judged "contradicted" rather than "not covered". On the smaller `qwen2.5:3b` the figures are much lower (see `docs/ai-disclosure.md`). Every model verdict can be challenged, and failed model calls become "Needs your review", never a guess.
- **Revenue at risk** multiplies the founder's own estimates by response-time effects from cited studies (HBR 2011 as cited by RevenueHero 2024; Clay 2026). It is an order of magnitude, not a forecast.

## Bias and failure cases

- **Sender bias:** classification looks at message structure and content, never at a person's name or language variety. A short, plain human reply can look automated; founders can correct the type, and the correction recomputes the report.
- **Language:** the buyer writes in English and the rules are tuned on English; replies in other languages fall back to the model and are more often unclassified.
- **Prompt injection:** chatbot answers and emails are untrusted. They are wrapped in an untrusted-content envelope and sentences addressed to an AI are removed and reported (E6 measures the residual effect, including a held-out set).
- **Stale truth sheet:** if the founder's own page is wrong, a correct bot answer looks "contradicted". The verdict note says so, and the founder can edit the fact or challenge the verdict.

## Abuse prevention

- No shop on a domain without live ownership proof; competitors cannot be shopped.
- Rate limits: one real shop per domain per 7 days, one public check per domain per 24 hours (cached), per-IP limits on the Lab (10 an hour), public checks (30 an hour) and sign-in links (5 per 15 minutes).
- The browser is confined to the verified domain and known form or chat vendors (`guards/policy.py::Allowlist`, E5: 0 violations in 348 checks).
- Inbound webhooks require an HMAC signature with a 5-minute window.
- Every human decision is in an append-only audit log.
