"""Request and response bodies. The web app's TypeScript types mirror these."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from ghosted_engine.domain import ClaimVerdict, Door, FunnelFacts
from pydantic import BaseModel, EmailStr, Field


class PublicCheckIn(BaseModel):
    domain: str = Field(min_length=3, max_length=253)


class MagicLinkIn(BaseModel):
    email: EmailStr


class MagicLinkOut(BaseModel):
    sent: bool
    dev_link: str | None = None


class MeOut(BaseModel):
    email: str
    org_id: uuid.UUID


class LabShopIn(BaseModel):
    scenario: Literal["typical", "well_run", "ghost_town"] = "typical"


class ShopCreated(BaseModel):
    id: uuid.UUID


class ShopSummaryOut(BaseModel):
    id: uuid.UUID
    mode: str
    domain: str
    scenario: str | None
    state: str
    created_at: datetime
    ghosting_score: int | None


class ClaimOut(BaseModel):
    id: uuid.UUID
    text: str
    original_text: str
    quote: str
    url: str
    topic: str
    status: str
    edited: bool


class ClaimIn(BaseModel):
    text: str = Field(min_length=3, max_length=500)
    topic: str = Field(default="general", max_length=40)
    url: str = Field(default="", max_length=2000)


class ClaimDecision(BaseModel):
    status: Literal["confirmed", "rejected", "proposed"] | None = None
    text: str | None = Field(default=None, min_length=3, max_length=500)


class BulkClaimDecision(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    status: Literal["confirmed", "rejected"]


class PredictionIn(BaseModel):
    door: Door
    expected_reply_minutes: float | None = Field(default=None, ge=0, le=60 * 24 * 30)
    expected_outcome: Literal["human_reply", "auto_reply", "no_reply", "answered", "wrong_answer"]


class PredictionsIn(BaseModel):
    predictions: list[PredictionIn] = Field(max_length=10)


class ApproveIn(BaseModel):
    doors: list[Door] | None = None
    understood: bool = Field(description="The founder read what Ghosted will do and when.")


class DoorRunOut(BaseModel):
    id: uuid.UUID
    door: str
    window: str
    state: str
    steps: list[Any]
    blocked_reason: str | None
    error: str | None
    knocked_at_sim: datetime | None
    first_reply_at_sim: datetime | None
    first_reply_kind: str | None
    first_human_reply_at_sim: datetime | None
    facts: dict[str, Any]
    has_screenshot: bool


class ShopOut(BaseModel):
    id: uuid.UUID
    mode: str
    domain: str
    scenario: str | None
    state: str
    prepare_status: dict[str, Any]
    plan: dict[str, Any]
    clock_mode: str
    compression: float
    anchor_real: datetime | None
    anchor_sim: datetime | None
    watch_hours: float
    knocked_at_sim: datetime | None
    watch_until_sim: datetime | None
    sim_now: datetime
    funnel_facts: dict[str, Any]
    failure_reason: str | None
    plan_approved_by: str | None
    plan_approved_at: datetime | None
    created_at: datetime
    doors: list[DoorRunOut]
    predictions: list[PredictionIn]
    claims: dict[str, int]


class EventOut(BaseModel):
    id: int
    kind: str
    door: str | None
    at_sim: datetime
    at_real: datetime
    data: dict[str, Any]


class MessageOut(BaseModel):
    id: uuid.UUID
    door: str | None
    direction: str
    transport: str
    from_addr: str
    from_name: str | None
    to_addr: str
    subject: str
    body_text: str
    kind: str
    classification: dict[str, Any]
    placement: str
    auth: dict[str, Any]
    links: dict[str, Any]
    received_at_sim: datetime


class ChatTurnOut(BaseModel):
    question_key: str
    question: str
    answer: str
    answer_latency_ms: int
    handoff: bool


class ReplyKindIn(BaseModel):
    kind: Literal["human", "auto_reply", "bot", "marketing", "bounce"]
    reason: str = Field(default="", max_length=1000)


class VerdictOut(BaseModel):
    id: uuid.UUID
    subject_type: str
    subject_key: str
    question: str | None
    answer: str | None
    verdict: str
    effective_verdict: str
    evidence: list[Any]
    rationale: str
    failure_mode_note: str
    method: str
    challenged: bool
    challenge_decision: str | None
    override_verdict: str | None
    override_reason: str | None
    decided_by: str | None


class ChallengeIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)
    override_verdict: ClaimVerdict | Literal["ghosted", "answered"] | None = None
    decision: Literal["override", "upheld"]


class FixOut(BaseModel):
    id: uuid.UUID
    door: str | None
    kind: str
    title: str
    body: str
    leak_title: str | None
    status: str
    decided_by: str | None
    decision_note: str | None


class FixDecisionIn(BaseModel):
    status: Literal["approved", "rejected", "draft"]
    body: str | None = Field(default=None, max_length=20_000)
    note: str | None = Field(default=None, max_length=2000)


class FunnelIn(BaseModel):
    facts: FunnelFacts


class DomainIn(BaseModel):
    domain: str = Field(min_length=3, max_length=253)


class DomainOut(BaseModel):
    id: uuid.UUID
    domain: str
    status: str
    method: str | None
    verification_token: str
    txt_record: str
    well_known_url: str
    verified_at: datetime | None
    last_checked_at: datetime | None
    team_notice_acked: bool
    cohort_consent: bool
    close_out_note: bool
    last_shop_at: datetime | None


class TeamNoticeIn(BaseModel):
    version: str = Field(min_length=1, max_length=20)
    confirmed: bool


class DomainSettingsIn(BaseModel):
    close_out_note: bool | None = None
    funnel_facts: FunnelFacts | None = None


class RealShopIn(BaseModel):
    domain_id: uuid.UUID


class ProviderUsage(BaseModel):
    provider: str
    model: str
    calls: int
    cache_hits: int
    failures: int
    prompt_tokens: int
    completion_tokens: int


class TrustOut(BaseModel):
    chain: list[dict[str, Any]]
    usage: list[ProviderUsage]
    usage_by_task: dict[str, int]
    paid_calls: int
    since: datetime | None
