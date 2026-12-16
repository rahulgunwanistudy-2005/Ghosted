#!/bin/sh
# Creates .env from .env.example with fresh random secrets. Never overwrites an existing .env.
set -eu
cd "$(dirname "$0")/.."
if [ -f .env ]; then echo ".env already exists; leaving it alone."; exit 0; fi
rand() { python3 -c 'import secrets; print(secrets.token_urlsafe(32))'; }
sed -e "s|^GHOSTED_SECRET_KEY=.*|GHOSTED_SECRET_KEY=$(rand)|" \
    -e "s|^GHOSTED_MIME_ENCRYPTION_KEY=.*|GHOSTED_MIME_ENCRYPTION_KEY=$(rand)|" \
    -e "s|^GHOSTED_INBOUND_HMAC_SECRET=.*|GHOSTED_INBOUND_HMAC_SECRET=$(rand)|" \
    -e "s|^GHOSTED_DATABASE_URL=.*|GHOSTED_DATABASE_URL=postgresql+asyncpg://ghosted:ghosted@db/ghosted|" \
    -e "s|^GHOSTED_PERSONA_DOMAIN=$|GHOSTED_PERSONA_DOMAIN=fernhollow.example|" \
    -e "s|^GHOSTED_LLM_CHAIN=.*|GHOSTED_LLM_CHAIN=ollama|" \
    .env.example > .env
echo "Wrote .env with new secrets. Add GHOSTED_GROQ_API_KEY and set GHOSTED_LLM_CHAIN=groq,ollama for a stronger free model."
