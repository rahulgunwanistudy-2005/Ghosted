"""HMAC signing for the inbound email webhook (Cloudflare Email Worker, Lab transport)."""

from __future__ import annotations

import hashlib
import hmac

MAX_SKEW_S = 300


def sign(secret: str, timestamp: int, body: bytes) -> str:
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def verify(secret: str, timestamp: int, signature: str, body: bytes, now: int) -> bool:
    if not secret or abs(now - timestamp) > MAX_SKEW_S:
        return False
    return hmac.compare_digest(sign(secret, timestamp, body), signature)
