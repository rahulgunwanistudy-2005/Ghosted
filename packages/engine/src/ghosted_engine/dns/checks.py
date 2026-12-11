"""Email-authentication and ownership checks over DNS."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import dns.asyncresolver
import dns.exception
import dns.resolver

from ghosted_engine.domain import DnsFinding

TxtLookup = Callable[[str, str], Awaitable[list[str]]]

COMMON_DKIM_SELECTORS = (
    "google",
    "selector1",
    "selector2",
    "k1",
    "k2",
    "s1",
    "s2",
    "default",
    "dkim",
    "mail",
    "mandrill",
    "resend",
    "smtp",
    "hs1",
    "hs2",
)


async def resolve(name: str, rdtype: str, timeout_s: float = 5.0) -> list[str]:
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = timeout_s
    try:
        answer = await resolver.resolve(name, rdtype)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
        return []
    except dns.exception.Timeout:
        return []
    out: list[str] = []
    for rr in answer:
        if rdtype == "TXT":
            out.append(b"".join(rr.strings).decode("utf-8", "replace"))
        else:
            out.append(rr.to_text())
    return out


def evaluate_spf(records: list[str]) -> DnsFinding:
    spf = [r for r in records if r.lower().startswith("v=spf1")]
    if not spf:
        return DnsFinding(
            record="SPF",
            present=False,
            verdict="missing",
            detail="No SPF record. Receivers cannot tell which servers may send as this domain.",
        )
    if len(spf) > 1:
        return DnsFinding(
            record="SPF",
            present=True,
            value=" | ".join(spf),
            verdict="invalid",
            detail="More than one SPF record. RFC 7208 treats this as a permanent error.",
        )
    value = spf[0]
    terms = value.lower().split()
    if "+all" in terms or "all" in terms:
        verdict, detail = "weak", "Ends in +all, which authorises every server on the internet."
    elif "-all" in terms:
        verdict, detail = "strict", "Ends in -all: unlisted senders fail."
    elif "~all" in terms:
        verdict, detail = "ok", "Ends in ~all: unlisted senders soft-fail."
    else:
        verdict, detail = "weak", "No 'all' mechanism, so unlisted senders are neutral."
    return DnsFinding(record="SPF", present=True, value=value, verdict=verdict, detail=detail)


def evaluate_dmarc(records: list[str]) -> DnsFinding:
    dmarc = [r for r in records if r.lower().startswith("v=dmarc1")]
    if not dmarc:
        return DnsFinding(
            record="DMARC",
            present=False,
            verdict="missing",
            detail="No DMARC record. Gmail and Yahoo require one for bulk senders since 2024.",
        )
    value = dmarc[0]
    tags = {
        k.strip().lower(): v.strip()
        for k, _, v in (part.partition("=") for part in value.split(";"))
        if k.strip()
    }
    policy = tags.get("p", "").lower()
    if policy == "none":
        verdict, detail = "monitoring", "p=none: failures are reported but still delivered."
    elif policy in ("quarantine", "reject"):
        verb = "rejected" if policy == "reject" else "sent to spam"
        verdict, detail = "enforced", f"p={policy}: failing mail is {verb}."
    else:
        verdict, detail = "invalid", "DMARC record has no valid p= tag."
    return DnsFinding(record="DMARC", present=True, value=value, verdict=verdict, detail=detail)


def evaluate_mx(records: list[str]) -> DnsFinding:
    if not records:
        return DnsFinding(
            record="MX",
            present=False,
            verdict="missing",
            detail="No MX record. Email to this domain cannot be delivered.",
        )
    hosts = sorted(records)
    if all(h.split()[-1] == "." for h in hosts):
        return DnsFinding(
            record="MX",
            present=True,
            value=", ".join(hosts),
            verdict="null",
            detail="Null MX (RFC 7505): this domain declares it accepts no email at all.",
        )
    provider = _mx_provider(" ".join(hosts).lower())
    detail = f"Mail is handled by {provider}." if provider else "Mail servers found."
    return DnsFinding(
        record="MX", present=True, value=", ".join(hosts), verdict="ok", detail=detail
    )


def _mx_provider(joined: str) -> str | None:
    for needle, name in (
        ("google.com", "Google Workspace"),
        ("googlemail.com", "Google Workspace"),
        ("outlook.com", "Microsoft 365"),
        ("protection.outlook", "Microsoft 365"),
        ("zoho", "Zoho Mail"),
        ("mxroute", "MXroute"),
        ("protonmail", "Proton Mail"),
        ("mimecast", "Mimecast"),
        ("pphosted", "Proofpoint"),
        ("fastmail", "Fastmail"),
        ("cloudflare", "Cloudflare Email Routing"),
    ):
        if needle in joined:
            return name
    return None


def _dkim_key(records: list[str]) -> str | None:
    """The p= value of a DKIM record, '' for a revoked key, None if there is no record."""
    for r in records:
        tags = {
            k.strip().lower(): v.strip() for k, _, v in (t.partition("=") for t in r.split(";"))
        }
        if "p" in tags:
            return tags["p"]
    return None


async def check_dkim(domain: str, lookup: TxtLookup) -> DnsFinding:
    probe = await lookup(f"ghosted-probe-x7q._domainkey.{domain}", "TXT")
    if _dkim_key(probe) is not None:
        return DnsFinding(
            record="DKIM",
            present=False,
            verdict="unknown",
            detail="Every selector answers the same record (a wildcard), so common selectors "
            "prove nothing. DKIM is confirmed only from the signatures on replies we receive.",
        )
    found: list[str] = []
    revoked: list[str] = []
    for selector in COMMON_DKIM_SELECTORS:
        key = _dkim_key(await lookup(f"{selector}._domainkey.{domain}", "TXT"))
        if key:
            found.append(selector)
        elif key == "":
            revoked.append(selector)
    if found:
        return DnsFinding(
            record="DKIM",
            present=True,
            value=", ".join(found),
            verdict="ok",
            detail=f"DKIM keys published for selector(s): {', '.join(found)}.",
        )
    if revoked:
        return DnsFinding(
            record="DKIM",
            present=False,
            value=", ".join(revoked),
            verdict="revoked",
            detail=f"Only revoked (empty) keys under: {', '.join(revoked)}.",
        )
    return DnsFinding(
        record="DKIM",
        present=False,
        verdict="unknown",
        detail="No key under common selectors. DKIM selectors cannot be listed from DNS, "
        "so this is confirmed only from the signatures on replies we receive.",
    )


async def email_auth_findings(domain: str, lookup: TxtLookup = resolve) -> list[DnsFinding]:
    spf = evaluate_spf(await lookup(domain, "TXT"))
    dmarc = evaluate_dmarc(await lookup(f"_dmarc.{domain}", "TXT"))
    mx = evaluate_mx(await lookup(domain, "MX"))
    dkim = await check_dkim(domain, lookup)
    return [mx, spf, dkim, dmarc]


async def txt_verification_present(domain: str, token: str, lookup: TxtLookup = resolve) -> bool:
    expected = f"ghosted-verify={token}"
    for name in (domain, f"_ghosted.{domain}"):
        if any(r.strip() == expected for r in await lookup(name, "TXT")):
            return True
    return False
