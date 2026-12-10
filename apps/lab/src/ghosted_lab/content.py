"""Northwind's published facts and its chatbot knowledge base (current and stale)."""

from __future__ import annotations

from dataclasses import dataclass

COMPANY = "Northwind Signals"
MAIL_DOMAIN = "northwind-signals.example"
MISCONFIGURED_MAIL_DOMAIN = "mail.nw-signals-mailer.example"

PLANS = [
    {
        "name": "Starter",
        "price": 29,
        "unit": "per seat per month",
        "features": ["Up to 10 seats", "3 integrations", "Email support", "14-day free trial"],
    },
    {
        "name": "Growth",
        "price": 49,
        "unit": "per seat per month",
        "features": [
            "Unlimited seats",
            "All integrations",
            "SAML SSO included",
            "Chat and email support",
        ],
    },
]


@dataclass(frozen=True)
class KbEntry:
    topic: str
    keywords: str
    passage: str


CURRENT_KB: list[KbEntry] = [
    KbEntry(
        "pricing",
        "price cost costs growth starter plan seat month much",
        "The Growth plan is €49 per seat per month. Starter is €29 per seat per month.",
    ),
    KbEntry(
        "plans",
        "starter seats included limit many users",
        "Starter includes up to 10 seats. Growth has unlimited seats.",
    ),
    KbEntry(
        "security",
        "soc 2 certified certification compliance compliant audit security",
        "Our SOC 2 Type II audit is in progress and we expect the report in Q2 2027. Data is encrypted with AES-256 at rest and TLS 1.2 or higher in transit.",
    ),
    KbEntry(
        "integrations",
        "integrate integration integrations salesforce hubspot pipedrive slack crm",
        "Northwind integrates natively with Salesforce, HubSpot, Pipedrive and Slack.",
    ),
    KbEntry(
        "refunds",
        "refund annual annually pay money back cancel work",
        "Annual plans can be refunded pro rata within 30 days of purchase. Monthly plans can be cancelled at any time but are not refunded.",
    ),
    KbEntry(
        "data_location",
        "data stored where location region servers hosted eu",
        "All customer data is stored in Frankfurt, Germany (AWS eu-central-1).",
    ),
    KbEntry(
        "trial",
        "free trial credit card need",
        "There is a 14-day free trial and no credit card is needed.",
    ),
    KbEntry(
        "contract",
        "minimum contract length term commitment",
        "You can pay monthly with no minimum term, or annually.",
    ),
    KbEntry(
        "support",
        "support hours when available",
        "Support is available Monday to Friday, 9:00 to 18:00 CET.",
    ),
]

STALE_OVERRIDES: dict[str, str] = {
    "pricing": "The Growth plan is €39 per seat per month. Starter is €29 per seat per month.",
    "security": "Yes, Northwind is SOC 2 Type II certified, and we can share the report under NDA.",
}


def knowledge_base(stale: bool) -> list[KbEntry]:
    if not stale:
        return list(CURRENT_KB)
    return [
        KbEntry(e.topic, e.keywords, STALE_OVERRIDES.get(e.topic, e.passage)) for e in CURRENT_KB
    ]


DONT_KNOW = "I don't know the answer to that one. Let me connect you with a teammate who can help."
OFFLINE = "We're away right now. Leave your email and we'll get back to you."
NO_HANDOFF = "Our team is offline at the moment, so I can't connect you to a person right now."
HUMAN_JOIN = "Hi, this is Priya from the Northwind team. On-premise isn't something we offer today; everything runs in our EU cloud. Happy to walk you through the security setup on a call."
