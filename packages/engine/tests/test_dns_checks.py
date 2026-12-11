from __future__ import annotations

from ghosted_engine.dns.checks import check_dkim, evaluate_dmarc, evaluate_mx, evaluate_spf


def lookup_from(table: dict[str, list[str]], wildcard: list[str] | None = None):  # type: ignore[no-untyped-def]
    async def lookup(name: str, rdtype: str) -> list[str]:
        if name in table:
            return table[name]
        if wildcard is not None and "._domainkey." in name:
            return wildcard
        return []

    return lookup


async def test_dkim_found_under_a_common_selector() -> None:
    f = await check_dkim(
        "a.example", lookup_from({"google._domainkey.a.example": ["v=DKIM1; k=rsa; p=MIGf"]})
    )
    assert f.verdict == "ok"
    assert f.value == "google"


async def test_wildcard_dkim_proves_nothing() -> None:
    f = await check_dkim("example.com", lookup_from({}, wildcard=["v=DKIM1; p="]))
    assert f.verdict == "unknown"
    assert "wildcard" in f.detail


async def test_revoked_key_is_not_a_key() -> None:
    f = await check_dkim("a.example", lookup_from({"s1._domainkey.a.example": ["v=DKIM1; p="]}))
    assert f.verdict == "revoked"
    assert not f.present


def test_null_mx_means_no_email() -> None:
    assert evaluate_mx(["0 ."]).verdict == "null"
    assert evaluate_mx(["1 aspmx.l.google.com."]).detail == "Mail is handled by Google Workspace."
    assert evaluate_mx([]).verdict == "missing"


def test_spf_and_dmarc_verdicts() -> None:
    assert evaluate_spf(["v=spf1 include:_spf.google.com ~all"]).verdict == "ok"
    assert evaluate_spf(["v=spf1 +all"]).verdict == "weak"
    assert evaluate_spf(["v=spf1 -all", "v=spf1 ~all"]).verdict == "invalid"
    assert evaluate_dmarc(["v=DMARC1; p=reject"]).detail == "p=reject: failing mail is rejected."
    assert evaluate_dmarc(["v=DMARC1; p=none; rua=mailto:x@a.example"]).verdict == "monitoring"
    assert evaluate_dmarc([]).verdict == "missing"
