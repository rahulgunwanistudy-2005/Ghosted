"""Domain contract shared by the engine, API, worker and web app.

These models are the boundary types: no untyped dicts cross module seams.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class Door(StrEnum):
    DEMO_FORM = "demo_form"
    SALES_INBOX = "sales_inbox"
    CHAT_WIDGET = "chat_widget"
    TRIAL_SIGNUP = "trial_signup"
    SUPPORT_INBOX = "support_inbox"


DOOR_LABELS: dict[Door, str] = {
    Door.DEMO_FORM: "Demo form",
    Door.SALES_INBOX: "Sales inbox",
    Door.CHAT_WIDGET: "Chat widget",
    Door.TRIAL_SIGNUP: "Trial signup",
    Door.SUPPORT_INBOX: "Support inbox",
}


class ShopState(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    KNOCKING = "knocking"
    WATCHING = "watching"
    ADJUDICATING = "adjudicating"
    REPORTED = "reported"
    CLOSED = "closed"
    FAILED = "failed"


class DoorState(StrEnum):
    PENDING = "pending"
    KNOCKING = "knocking"
    WATCHING = "watching"
    ANSWERED = "answered"
    GHOSTED = "ghosted"
    BLOCKED = "blocked"
    FAILED = "failed"
    NOT_FOUND = "not_found"


class ShopMode(StrEnum):
    LAB = "lab"
    REAL = "real"


class ReplyKind(StrEnum):
    HUMAN = "human"
    AUTO_REPLY = "auto_reply"
    BOT = "bot"
    MARKETING = "marketing"
    BOUNCE = "bounce"
    UNKNOWN = "unknown"


class ClaimVerdict(StrEnum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    NOT_COVERED = "not_covered"
    DECLINED = "declined"
    NEEDS_REVIEW = "needs_review"


class ClaimStatus(StrEnum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class FixStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


class Placement(StrEnum):
    INBOX = "inbox"
    SPAM = "spam"
    UNKNOWN = "unknown"


class AuthResult(StrEnum):
    PASS = "pass"  # noqa: S105
    FAIL = "fail"
    SOFTFAIL = "softfail"
    NEUTRAL = "neutral"
    NONE = "none"
    UNKNOWN = "unknown"


# ---------- public check ----------


class DnsFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    record: str
    present: bool
    value: str | None = None
    verdict: str
    detail: str


class DetectedDoor(BaseModel):
    door: Door
    found: bool
    url: str | None = None
    detail: str
    vendor: str | None = None
    blocked_reason: str | None = None


class FrictionHint(BaseModel):
    code: str
    detail: str
    url: str | None = None


class PublicCheckResult(BaseModel):
    domain: str
    checked_at: datetime
    dns: list[DnsFinding]
    doors: list[DetectedDoor]
    friction: list[FrictionHint]
    pages_fetched: list[str]
    coverage_gaps: list[str]


# ---------- truth sheet ----------


class ProposedClaim(BaseModel):
    text: Annotated[str, Field(min_length=3, max_length=500)]
    quote: Annotated[str, Field(min_length=3, max_length=800)]
    url: str
    topic: str = "general"


class Claim(BaseModel):
    id: str
    text: str
    quote: str
    url: str
    topic: str = "general"


# ---------- chat adjudication ----------


class BuyerQuestion(BaseModel):
    key: str
    text: str
    topic: str


class Evidence(BaseModel):
    claim_id: str
    quote: str
    url: str


class Adjudication(BaseModel):
    question_key: str
    answer: str
    verdict: ClaimVerdict
    evidence: list[Evidence] = Field(default_factory=list)
    rationale: str
    failure_mode_note: str
    method: str

    @model_validator(mode="after")
    def contradicted_needs_quote(self) -> Adjudication:
        if self.verdict in (ClaimVerdict.CONTRADICTED, ClaimVerdict.SUPPORTED) and not any(
            e.quote.strip() for e in self.evidence
        ):
            raise ValueError(f"a {self.verdict} verdict requires at least one quoted claim")
        return self


# ---------- inbox ----------


class ParsedMessage(BaseModel):
    message_id: str
    in_reply_to: str | None
    references: list[str]
    from_addr: str
    from_name: str | None
    to_addrs: list[str]
    subject: str
    date: datetime | None
    headers: dict[str, str]
    text: str
    html: str | None
    auth_spf: AuthResult
    auth_dkim: AuthResult
    auth_dmarc: AuthResult
    list_unsubscribe: str | None
    correlation_token: str | None


class Classification(BaseModel):
    kind: ReplyKind
    confidence: float = Field(ge=0, le=1)
    reasons: list[str]
    method: str


# ---------- scoring ----------


class FunnelFacts(BaseModel):
    """The founder's own numbers per door. Estimates, entered by the founder."""

    monthly_inbound: dict[Door, float] = Field(default_factory=dict)
    win_rate: float = Field(default=0.2, ge=0, le=1)
    win_rate_by_door: dict[Door, float] = Field(
        default_factory=dict, description="Overrides win_rate for a door, e.g. trials convert less."
    )
    deal_size: float = Field(
        default=6000.0, ge=0, description="Annual contract value of a won deal."
    )

    def win_rate_for(self, door: Door) -> float:
        return self.win_rate_by_door.get(door, self.win_rate)


class Prediction(BaseModel):
    door: Door
    expected_reply_minutes: float | None
    expected_outcome: str


class DoorScore(BaseModel):
    door: Door
    score: int = Field(ge=0, le=100)
    state: DoorState
    first_reply_minutes: float | None
    reply_kind: ReplyKind | None
    components: dict[str, int]
    explanation: str


class Leak(BaseModel):
    door: Door
    title: str
    revenue_at_risk_monthly: float
    formula: str
    inputs: dict[str, float]
    sources: list[str]
    severity: int


class FixDraft(BaseModel):
    door: Door | None
    kind: str
    title: str
    body: str
    leak_title: str | None = None


class CoverageGap(BaseModel):
    door: Door | None
    what: str
    why: str


class PersonaSpec(BaseModel):
    first_name: str
    last_name: str
    company: str
    company_domain: str
    title: str
    team_size: str
    phone: str | None = None
    message: str

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class ShopPlan(BaseModel):
    domain: str
    doors: list[Door]
    persona: PersonaSpec
    questions: list[BuyerQuestion]
    windows: list[str]
    sales_email: str | None = None
    support_email: str | None = None
    demo_url: HttpUrl | None = None
    signup_url: HttpUrl | None = None
    chat_url: HttpUrl | None = None
    watch_hours: float = 72.0
    close_out_note: bool = True
