"""Northwind's three scenario presets. Times are in simulated minutes after the buyer's knock.

Everything here is fictional and labelled as such in every page Northwind serves.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class ScenarioName(StrEnum):
    TYPICAL = "typical"
    WELL_RUN = "well_run"
    GHOST_TOWN = "ghost_town"


class MailKind(StrEnum):
    AUTO_ACK = "auto_ack"
    HUMAN_DEMO = "human_demo"
    HUMAN_SALES = "human_sales"
    TICKET_ACK = "ticket_ack"
    HUMAN_SUPPORT = "human_support"
    MARKETING = "marketing"
    HUMAN_FOLLOW_UP = "human_follow_up"
    VERIFY = "verify"
    BOUNCE = "bounce"


@dataclass(frozen=True)
class ScheduledMail:
    kind: MailKind
    after_minutes: float
    spam: bool = False


@dataclass(frozen=True)
class Scenario:
    name: ScenarioName
    title: str
    summary: str
    demo_form: tuple[ScheduledMail, ...]
    sales_inbox: tuple[ScheduledMail, ...]
    support_inbox: tuple[ScheduledMail, ...]
    signup: tuple[ScheduledMail, ...]
    chat_online: bool
    stale_kb: bool
    handoff_minutes: float | None
    funnel: dict[str, float] = field(default_factory=dict)
    win_rate: float = 0.2
    deal_size: float = 4700.0


# Northwind's fictional founder estimates: prospects per month through each door, and how
# often a well-handled prospect from that door becomes a customer. Deal size is roughly
# 8 Growth seats for a year (8 x EUR 49 x 12).
FUNNEL: dict[str, float] = {
    "demo_form": 40,
    "sales_inbox": 15,
    "chat_widget": 90,
    "trial_signup": 120,
    "support_inbox": 10,
}
WIN_RATE_BY_DOOR: dict[str, float] = {
    "demo_form": 0.25,
    "sales_inbox": 0.25,
    "chat_widget": 0.05,
    "trial_signup": 0.08,
    "support_inbox": 0.2,
}

SCENARIOS: dict[ScenarioName, Scenario] = {
    ScenarioName.TYPICAL: Scenario(
        name=ScenarioName.TYPICAL,
        title="Typical startup",
        summary="Instant auto-reply, a person 26 hours later, an unanswered sales inbox, a bot quoting last year's price, verification email in spam.",
        demo_form=(
            ScheduledMail(MailKind.AUTO_ACK, 0.5),
            ScheduledMail(MailKind.HUMAN_DEMO, 26 * 60),
            ScheduledMail(MailKind.MARKETING, 50 * 60),
        ),
        sales_inbox=(),
        support_inbox=(ScheduledMail(MailKind.TICKET_ACK, 1),),
        signup=(ScheduledMail(MailKind.VERIFY, 3, spam=True),),
        chat_online=True,
        stale_kb=True,
        handoff_minutes=None,
        funnel=FUNNEL,
    ),
    ScenarioName.WELL_RUN: Scenario(
        name=ScenarioName.WELL_RUN,
        title="Well run",
        summary="A person replies within minutes with a booking link, the bot is current and hands off to a human, email is authenticated.",
        demo_form=(
            ScheduledMail(MailKind.HUMAN_DEMO, 8),
            ScheduledMail(MailKind.HUMAN_FOLLOW_UP, 48 * 60),
        ),
        sales_inbox=(ScheduledMail(MailKind.HUMAN_SALES, 45),),
        support_inbox=(
            ScheduledMail(MailKind.TICKET_ACK, 1),
            ScheduledMail(MailKind.HUMAN_SUPPORT, 3 * 60),
        ),
        signup=(ScheduledMail(MailKind.VERIFY, 0.5),),
        chat_online=True,
        stale_kb=False,
        handoff_minutes=2,
        funnel=FUNNEL,
    ),
    ScenarioName.GHOST_TOWN: Scenario(
        name=ScenarioName.GHOST_TOWN,
        title="Ghost town",
        summary="The form accepts the lead and nothing comes back. The sales alias bounces, support is silent, the chat widget is offline.",
        demo_form=(),
        sales_inbox=(ScheduledMail(MailKind.BOUNCE, 0.2),),
        support_inbox=(),
        signup=(),
        chat_online=False,
        stale_kb=True,
        handoff_minutes=None,
        funnel=FUNNEL,
    ),
}
