# Submission checklist (deadline 18 Dec 2026, 17:00 Paris)

Everything below needs a person: an account, a payment-free sign-up, a recording, or a consent. Everything else is done in the repo.

## Must do

1. **Host the Lab so judges can try it for free.** Easiest: an Oracle Cloud Always Free Ampere VM (4 cores, 24 GB) and path A of `infra/DEPLOY.md` (about 20 minutes). Create the account, open ports 80 and 443, then:
   ```bash
   git clone https://github.com/rahulgunwanistudy-2005/Ghosted.git && cd Ghosted
   ./infra/make_env.sh
   docker compose -f infra/docker-compose.yml --env-file .env --profile ollama up -d --build
   ```
   Put the URL into `docs/devpost.md` (`LAB_URL`). If no VM is possible in time, path C (Render + Neon + Cloudflare Pages) works for the Lab.
2. **Optional free Groq key** (console.groq.com, free plan, no card): add `GHOSTED_GROQ_API_KEY` and set `GHOSTED_LLM_CHAIN=groq,ollama` in `.env` on the host.
3. **Record the video** from `docs/video-script.md` (under 3:00), upload, put the link in `docs/devpost.md` (`VIDEO_URL`).
4. **Paste `docs/devpost.md` into Devpost**, add the repository link, and submit. Open every link once from a logged-out browser.

## Should do if time allows

5. **Time-saved sessions**: 3 to 5 people, protocol in `docs/time-saved-protocol.md`, results in `docs/time-saved-sessions.csv`.
6. **Real cohort shops** (72 hours each, so they can no longer finish before the deadline unless started now): persona domain on Cloudflare Email Routing (`infra/DEPLOY.md` section B), a Resend account for outbound, and consenting founders using `docs/cohort/`.
7. **Gmail seed inbox** with an app password for spam placement (`GHOSTED_SEED_IMAP_*`).

## Already done

- CI green on `main`: ruff, mypy --strict, 76 Python tests, vitest, eval smoke, gitleaks, web build, and a Compose job that builds the images, starts the stack and checks it through Caddy.
- Tag `demo-freeze` marks the build for judging (`git checkout demo-freeze`).
- Evals in `evals/reports/latest.md` on open-weight `qwen2.5:7b`: E1, E2, E5 to E9 pass; E3 passes accuracy (0.986) but misses not-covered recall (0.79); E4 not run.
- Lighthouse on the landing page: performance 90, accessibility 100.
- Visual QA at 1440 and 390 px, light and dark: `design/qa/`.
- All documents linked from `README.md`.
