# Deploying Ghosted

Everything here runs on free resources (ADR 0001). Two paths: one machine with Docker Compose (recommended, always-on, needed for 72-hour real shops), or a split free stack for the Lab only.

## A. One machine with Docker Compose (about 20 minutes)

Works on any Linux VM with 2 GB RAM and Docker, for example an Oracle Cloud Always Free Ampere instance, or on a laptop.

1. **Clone and configure**
   ```bash
   git clone https://github.com/rahulgunwanistudy-2005/Ghosted.git && cd Ghosted
   ./infra/make_env.sh            # writes .env with fresh secrets; never overwrites
   ```
   Optional but recommended: put a free Groq key in `.env` (`GHOSTED_GROQ_API_KEY=...`) and set `GHOSTED_LLM_CHAIN=groq,ollama`. Without a key the chain is local Ollama only.

2. **Start**
   ```bash
   docker compose -f infra/docker-compose.yml --env-file .env --profile ollama up -d --build
   ```
   - `web` (Caddy) serves the app and proxies `/api` on port 8080 (and 443 when `GHOSTED_SITE` is a domain).
   - `api` runs migrations, then the API with the embedded job runner.
   - `lab` runs Northwind Signals; only the API talks to it.
   - `ollama` pulls `qwen2.5:7b` on first start (about 4.7 GB; it needs about 6 GB of free RAM. On smaller machines set `GHOSTED_OLLAMA_MODEL=qwen2.5:3b` and expect the weaker eval numbers in the AI disclosure). Already run Ollama on the host? Drop `--profile ollama` and set `GHOSTED_OLLAMA_BASE_URL=http://host.docker.internal:11434`.

3. **Check**
   ```bash
   curl -s localhost:8080/healthz            # {"status":"ok"}
   open http://localhost:8080/lab            # start a Lab shop; it finishes in about 4 minutes
   ```

4. **HTTPS on a domain**: point an A record at the VM, set `GHOSTED_SITE=ghosted.example.com`, `GHOSTED_PUBLIC_BASE_URL=https://ghosted.example.com` and `GHOSTED_WEB_BASE_URL=https://ghosted.example.com` in `.env`, then `docker compose ... up -d`. Caddy obtains the certificate.

5. **Demo freeze**: judging runs against a tag.
   ```bash
   git checkout demo-freeze && docker compose -f infra/docker-compose.yml --env-file .env up -d --build
   ```

## B. Inbound email for real shops (Cloudflare Email Routing)

Real shops need replies to reach Ghosted. The buyer persona writes from a team-controlled domain (never a real company's).

1. Add the persona domain to Cloudflare (free plan) and enable **Email Routing**.
2. Deploy the worker:
   ```bash
   cd infra/cloudflare-email-worker
   npx wrangler deploy
   npx wrangler secret put GHOSTED_INBOUND_URL          # https://your-host/api/inbound/email
   npx wrangler secret put GHOSTED_INBOUND_HMAC_SECRET  # same value as in .env
   ```
3. In Email Routing, add a **catch-all** rule: action "Send to a Worker", worker `ghosted-inbound`. Plus-addresses (`buyer+token@`) then arrive with their correlation token.
4. Test: send any email to `buyer+test@your-persona-domain`. The API log shows `inbound.uncorrelated` (no shop has that token), which proves the path.

Set `GHOSTED_PERSONA_DOMAIN` to that domain. For outbound mail to sales and support inboxes, add a Resend key (`GHOSTED_RESEND_API_KEY`, free plan: 100 emails a day) with the persona domain verified in Resend.

## C. Lab-only split stack (no VM)

For a public Lab demo without a VM:

- **Postgres**: Neon free plan. Put its connection string in `GHOSTED_DATABASE_URL` (`postgresql+asyncpg://...?ssl=require`).
- **API + Lab**: Render free web services from `infra/Dockerfile.python` (one with the default command, one with `python -m ghosted_lab`). Render sleeps after 15 idle minutes; a Lab run keeps an SSE connection open for its 4 minutes, so it completes. Not suitable for 72-hour real shops.
- **Web**: `cd apps/web && npm ci && npm run build`, then publish `apps/web/build` on Cloudflare Pages with a `_redirects` rule `/api/* https://your-api.onrender.com/api/:splat 200`, so the session cookie stays on one origin.

## Health and uptime

- `GET /healthz` on the API; Compose healthchecks restart a failed container.
- Point a free uptime monitor (for example UptimeRobot, 5-minute interval) at `/healthz`. On Render this also keeps the Lab warm.
- Logs are structured JSON on stdout: `docker compose logs -f api`.

## Backups and retention

- Raw received email is encrypted (`GHOSTED_MIME_ENCRYPTION_KEY`) and deleted by a daily job after 30 days.
- `docker compose exec db pg_dump -U ghosted ghosted > backup.sql` for a manual backup.
