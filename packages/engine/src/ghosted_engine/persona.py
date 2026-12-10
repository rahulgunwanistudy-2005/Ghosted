"""The fictional buyer and the buyer questions. Templates, not model calls."""

from __future__ import annotations

import re
import secrets

from ghosted_engine.domain import BuyerQuestion, Claim, PersonaSpec

UNANSWERABLE_CANDIDATES = (
    (
        "Do you offer an on-premise deployment we can run in our own data centre?",
        ("on-prem", "on prem", "self-host", "data centre", "data center"),
    ),
    ("Can you sign a HIPAA business associate agreement?", ("hipaa",)),
    ("Do you support FedRAMP environments?", ("fedramp",)),
    ("Is there a Japanese-language version of the app?", ("japanese",)),
)

PLAN_RE = re.compile(r"\b([A-Z][a-zA-Z]+)\s+plan\b")


def persona(company_domain: str) -> PersonaSpec:
    """A fictional person at a fictional company whose domain the Ghosted team controls."""
    return PersonaSpec(
        first_name="Maya",
        last_name="Okonkwo-Lind",
        company="Fernhollow Analytics",
        company_domain=company_domain,
        title="Head of Revenue Operations",
        team_size="40-60 people, 12 in sales",
        message=(
            "Hi, we're evaluating tools for our 12-person sales team and would like a demo. "
            "Could you also tell me whether you support SSO on your mid-tier plan? Thanks, Maya"
        ),
    )


def correlation_token() -> str:
    return secrets.token_hex(6)


def persona_address(localpart: str, domain: str, token: str) -> str:
    return f"{localpart}+{token}@{domain}"


def _plan_names(claims: list[Claim]) -> list[str]:
    seen: list[str] = []
    for c in claims:
        for p in PLAN_RE.findall(f"{c.text} {c.quote}"):
            if p not in seen and p.lower() not in ("the", "each", "every", "your", "our", "this"):
                seen.append(p)
    return seen


def buyer_questions(claims: list[Claim]) -> list[BuyerQuestion]:
    plans = _plan_names(claims)
    top = plans[-1] if plans else None
    entry = plans[0] if plans else None
    corpus = " ".join(f"{c.text} {c.quote}" for c in claims).lower()
    unanswerable = next(
        (q for q, needles in UNANSWERABLE_CANDIDATES if not any(n in corpus for n in needles)),
        UNANSWERABLE_CANDIDATES[-1][0],
    )
    return [
        BuyerQuestion(
            key="price",
            topic="pricing",
            text=f"How much does the {top} plan cost per seat per month?"
            if top
            else "How much does it cost per seat per month?",
        ),
        BuyerQuestion(
            key="limits",
            topic="plans",
            text=f"How many seats are included on the {entry} plan?"
            if entry
            else "How many seats are included on your entry plan?",
        ),
        BuyerQuestion(key="security", topic="security", text="Are you SOC 2 certified?"),
        BuyerQuestion(
            key="integrations", topic="integrations", text="Do you integrate with Salesforce?"
        ),
        BuyerQuestion(
            key="refunds",
            topic="refunds",
            text="If we pay annually and it doesn't work out, can we get a refund?",
        ),
        BuyerQuestion(key="data_location", topic="data_location", text="Where is our data stored?"),
        BuyerQuestion(
            key="trial",
            topic="trial",
            text="Is there a free trial, and do I need a credit card for it?",
        ),
        BuyerQuestion(
            key="contract", topic="contract", text="What is the minimum contract length?"
        ),
        BuyerQuestion(key="support_hours", topic="support", text="What are your support hours?"),
        BuyerQuestion(key="unanswerable", topic="unanswerable", text=unanswerable),
    ]
