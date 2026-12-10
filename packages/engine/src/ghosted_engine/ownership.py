"""Domain ownership proof: a DNS TXT record or a file under /.well-known/. Checked at
verification time and again before every real-shop action (guards)."""

from __future__ import annotations

import secrets

import httpx

from ghosted_engine.dns.checks import TxtLookup, resolve, txt_verification_present
from ghosted_engine.errors import ExternalCallError

WELL_KNOWN_PATH = "/.well-known/ghosted-verify.txt"


def new_token() -> str:
    return secrets.token_urlsafe(18)


async def _file_present(domain: str, token: str, timeout_s: float) -> bool:
    url = f"https://{domain}{WELL_KNOWN_PATH}"
    try:
        async with httpx.AsyncClient(timeout=timeout_s, follow_redirects=False) as client:
            resp = await client.get(url)
    except httpx.HTTPError:
        return False
    return resp.status_code == 200 and f"ghosted-verify={token}" in resp.text[:2000]


async def check_ownership(
    domain: str, token: str, *, timeout_s: float = 10.0, lookup: TxtLookup = resolve
) -> str | None:
    """Returns the method that proved ownership ('dns' or 'file'), or None."""
    try:
        if await txt_verification_present(domain, token, lookup):
            return "dns"
    except ExternalCallError:
        pass
    if await _file_present(domain, token, timeout_s):
        return "file"
    return None
