from __future__ import annotations

from ghosted_engine.inbox.signing import sign, verify


def test_signature_round_trip() -> None:
    sig = sign("s3cret", 1000, b"body")
    assert verify("s3cret", 1000, sig, b"body", 1010)


def test_rejects_tampered_body_wrong_secret_stale_and_empty_secret() -> None:
    sig = sign("s3cret", 1000, b"body")
    assert not verify("s3cret", 1000, sig, b"body!", 1000)
    assert not verify("other", 1000, sig, b"body", 1000)
    assert not verify("s3cret", 1000, sig, b"body", 1000 + 3600)
    assert not verify("", 1000, sign("", 1000, b"body"), b"body", 1000)
