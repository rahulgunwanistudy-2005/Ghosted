# Ghosted

A weekly mystery shopper for your own inbound funnel. A fictional buyer knocks on every door (demo form, sales inbox, chat widget, trial signup, support inbox), watches what comes back for 72 hours, checks every answer against your own site, ranks the leaks by revenue at risk and drafts the fixes. You decide everything that matters; Ghosted changes nothing live and contacts no real customer.

Two-thirds of companies never answer their own demo form ([Clay, Sept 2026](https://www.clay.com/blog/claygent-experiment-speed-to-lead), 6,346 companies; [RevenueHero, 2024](https://www.revenuehero.io/blog/b2b-lead-response-times): 635 of 1,000 B2B teams stayed silent).

![A Lab shop: the Door Timeline](docs/media/lab-run.gif)

## Try it free: the Lab

The Lab runs a full shop against **Northwind Signals**, a fictional company with a real website, inboxes, a chat widget and a team that replies on a schedule. Its clock is compressed 1080×, so the 72-hour watch passes in about four minutes. Pick a scenario (typical, well run, ghost town), confirm Northwind's facts, predict, approve, and read the report.

## Quickstart (Docker Compose, under 10 minutes)

```bash
git clone https://github.com/rahulgunwanistudy-2005/Ghosted.git && cd Ghosted
./infra/make_env.sh
docker compose -f infra/docker-compose.yml --env-file .env --profile ollama up -d --build
open http://localhost:8080/lab
```

`make_env.sh` writes `.env` with fresh secrets and a local open-weight model (Ollama, `qwen2.5:7b`, about 6 GB of RAM; `qwen2.5:3b` fits smaller machines with weaker verdicts). A free Groq key with `GHOSTED_LLM_CHAIN=groq,ollama` moves the model calls off the machine. Full deployment, HTTPS and the Cloudflare inbound email worker: [infra/DEPLOY.md](infra/DEPLOY.md).

## Develop

```bash
uv sync --all-packages --python 3.12 && uv run playwright install chromium
(cd apps/web && npm ci)
createdb ghosted && createdb ghosted_test && uv run alembic upgrade head
make dev        # API + embedded worker on :8010, Northwind on :8100, web on :5173
make check      # ruff, mypy --strict, pytest, svelte-check, eslint, build
```

## Evals

```bash
make evals          # all suites, writes evals/reports/latest.md
make evals-smoke    # E1, E5, E7 without a model (runs in CI)
```

Results, with every miss listed: [evals/reports/latest.md](evals/reports/latest.md).

## How it works

```
founder ─ verify domain + tell team ─ confirm facts ─ predict + approve ─┐
                                                                          ▼
   read site ─ detect doors ─ knock (form, email, signup, chat) ─ watch 72 h ─ classify replies
                                                                          │
              report: prediction vs reality, score, leaks by revenue, fix drafts, gaps
                                                                          │
founder ─ challenge any verdict, correct any reply, approve / edit / reject each fix
```

Architecture, lifecycle and a door-run sequence diagram: [docs/architecture.md](docs/architecture.md).

## Rules it keeps

- Real shops only on domains whose owner proved control, re-checked before every knock, after the team was told.
- No CAPTCHA solving, no login bypass, no payment fields, nothing bought.
- No code path writes to your site, DNS, CRM or chatbot. Fixes are drafts.
- Runtime models are open-weight or free tiers only; emails and transcripts never go to a provider that trains on inputs. Paid calls: 0, shown live on the Trust page.
- Every number in the UI is computed or cited.

## Documents

| | |
| --- | --- |
| [Architecture](docs/architecture.md) | Components, shop lifecycle, one door run |
| [AI disclosure](docs/ai-disclosure.md) | Every model and tool, limits, measured calls and tokens |
| [AI-assisted building](docs/ai-assisted-building.md) | How Claude Code was used to build this |
| [Human judgment](docs/human-judgment.md) | The five checkpoints and what Ghosted never decides |
| [Responsible AI](docs/responsible-ai.md) | Data, privacy, consent, ethics, limitations, abuse prevention |
| [Time-saved report](docs/time-saved-report.md) | Protocol, measured system timings, study status |
| [Devpost text](docs/devpost.md) | The project page |
| [Video script](docs/video-script.md) | 3:00 script and shot list |
| [Cohort materials](docs/cohort/README.md) | Outreach message, consent form |
| [Design decision](design/DECISION.md) | Design preset, tokens, contrast |
| [ADRs](docs/adr/) | Free stack, queue, embedded worker, Northwind bot, Lab transport |
| [Deploy](infra/DEPLOY.md) | Compose, HTTPS, inbound email, Lab-only split stack |

## Layout

`packages/engine` (the agent, mypy --strict) · `services/api` (FastAPI) · `services/worker` · `apps/lab` (Northwind Signals) · `apps/web` (SvelteKit 2, Svelte 5, Tailwind v4) · `evals` (E1 to E9) · `infra`.

Built for the AI Agents for Founders Challenge (HETIC, 2026). MIT licence.
