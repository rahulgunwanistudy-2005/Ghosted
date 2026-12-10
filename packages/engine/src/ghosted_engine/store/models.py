"""SQLAlchemy 2 models. Every foreign key and lookup column is indexed."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> uuid.UUID:
    return uuid.uuid4()


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSONB, list[Any]: JSONB}  # noqa: RUF012


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _fk(target: str, *, nullable: bool = False, ondelete: str = "CASCADE") -> Mapped[Any]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True
    )


class Org(Base):
    __tablename__ = "orgs"
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _created()


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _fk("orgs.id")
    email: Mapped[str] = mapped_column(String(320), unique=True)
    created_at: Mapped[datetime] = _created()


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(20))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class DomainRecord(Base):
    __tablename__ = "domains"
    __table_args__ = (UniqueConstraint("org_id", "domain"),)
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _fk("orgs.id")
    domain: Mapped[str] = mapped_column(String(253), index=True)
    verification_token: Mapped[str] = mapped_column(String(64))
    method: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    funnel_facts: Mapped[dict[str, Any]] = mapped_column(default=dict)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Paris")
    close_out_note: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()


class TeamNoticeAck(Base):
    __tablename__ = "team_notice_acks"
    id: Mapped[uuid.UUID] = _id()
    domain_id: Mapped[uuid.UUID] = _fk("domains.id")
    user_id: Mapped[uuid.UUID] = _fk("users.id")
    notice_version: Mapped[str] = mapped_column(String(20))
    acked_at: Mapped[datetime] = _created()


class TruthClaim(Base):
    __tablename__ = "truth_claims"
    id: Mapped[uuid.UUID] = _id()
    domain_id: Mapped[uuid.UUID | None] = _fk("domains.id", nullable=True)
    shop_id: Mapped[uuid.UUID | None] = _fk("shops.id", nullable=True)
    text: Mapped[str] = mapped_column(Text)
    original_text: Mapped[str] = mapped_column(Text)
    quote: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(40), default="general")
    status: Mapped[str] = mapped_column(String(20), default="proposed", index=True)
    decided_by: Mapped[str | None] = mapped_column(String(320))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class Shop(Base):
    __tablename__ = "shops"
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID | None] = _fk("orgs.id", nullable=True)
    domain_id: Mapped[uuid.UUID | None] = _fk("domains.id", nullable=True)
    domain: Mapped[str] = mapped_column(String(253), index=True)
    mode: Mapped[str] = mapped_column(String(10))
    scenario: Mapped[str | None] = mapped_column(String(40))
    lab_session: Mapped[str | None] = mapped_column(String(40))
    lab_base_url: Mapped[str | None] = mapped_column(Text)
    prepare_status: Mapped[dict[str, Any]] = mapped_column(default=dict)
    state: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    clock_mode: Mapped[str] = mapped_column(String(12), default="real")
    compression: Mapped[float] = mapped_column(Float, default=1.0)
    anchor_real: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anchor_sim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    watch_hours: Mapped[float] = mapped_column(Float, default=72.0)
    knocked_at_sim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    watch_until_sim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    plan: Mapped[dict[str, Any]] = mapped_column(default=dict)
    plan_approved_by: Mapped[str | None] = mapped_column(String(320))
    plan_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    funnel_facts: Mapped[dict[str, Any]] = mapped_column(default=dict)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    previous_shop_id: Mapped[uuid.UUID | None] = _fk("shops.id", nullable=True, ondelete="SET NULL")
    failure_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(320))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PredictionRow(Base):
    __tablename__ = "predictions"
    __table_args__ = (UniqueConstraint("shop_id", "door"),)
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    door: Mapped[str] = mapped_column(String(20))
    expected_reply_minutes: Mapped[float | None] = mapped_column(Float)
    expected_outcome: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = _created()


class DoorRun(Base):
    __tablename__ = "door_runs"
    __table_args__ = (UniqueConstraint("shop_id", "door", "window"),)
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    door: Mapped[str] = mapped_column(String(20))
    window: Mapped[str] = mapped_column(String(30), default="weekday_morning")
    state: Mapped[str] = mapped_column(String(20), default="pending")
    target: Mapped[str | None] = mapped_column(Text)
    vendor: Mapped[str | None] = mapped_column(String(80))
    steps: Mapped[list[Any]] = mapped_column(default=list)
    blocked_reason: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    knocked_at_sim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_reply_at_sim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_reply_kind: Mapped[str | None] = mapped_column(String(20))
    first_human_reply_at_sim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    facts: Mapped[dict[str, Any]] = mapped_column(default=dict)
    screenshot: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = _created()


class Knock(Base):
    __tablename__ = "knocks"
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    door_run_id: Mapped[uuid.UUID] = _fk("door_runs.id")
    door: Mapped[str] = mapped_column(String(20))
    channel: Mapped[str] = mapped_column(String(20))
    target: Mapped[str] = mapped_column(Text)
    correlation_token: Mapped[str] = mapped_column(String(32), unique=True)
    persona_address: Mapped[str] = mapped_column(String(320))
    sent_at_sim: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at_real: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)


class MessageRow(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("shop_id", "message_id"),)
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID | None] = _fk("shops.id", nullable=True)
    door_run_id: Mapped[uuid.UUID | None] = _fk("door_runs.id", nullable=True)
    knock_id: Mapped[uuid.UUID | None] = _fk("knocks.id", nullable=True)
    direction: Mapped[str] = mapped_column(String(10))
    transport: Mapped[str] = mapped_column(String(20))
    message_id: Mapped[str] = mapped_column(String(998))
    in_reply_to: Mapped[str | None] = mapped_column(String(998))
    from_addr: Mapped[str] = mapped_column(String(320))
    from_name: Mapped[str | None] = mapped_column(String(320))
    to_addr: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    headers: Mapped[dict[str, Any]] = mapped_column(default=dict)
    body_text: Mapped[str] = mapped_column(Text)
    body_html_safe: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20))
    classification: Mapped[dict[str, Any]] = mapped_column(default=dict)
    placement: Mapped[str] = mapped_column(String(10), default="unknown")
    auth: Mapped[dict[str, Any]] = mapped_column(default=dict)
    links: Mapped[dict[str, Any]] = mapped_column(default=dict)
    correlation_token: Mapped[str | None] = mapped_column(String(32), index=True)
    received_at_sim: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at_real: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RawMime(Base):
    __tablename__ = "raw_mime"
    id: Mapped[uuid.UUID] = _id()
    message_id: Mapped[uuid.UUID] = _fk("messages.id")
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ChatTurn(Base):
    __tablename__ = "chat_turns"
    __table_args__ = (UniqueConstraint("door_run_id", "question_key"),)
    id: Mapped[uuid.UUID] = _id()
    door_run_id: Mapped[uuid.UUID] = _fk("door_runs.id")
    question_key: Mapped[str] = mapped_column(String(40))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    asked_at_sim: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    answer_latency_ms: Mapped[int] = mapped_column(Integer)
    handoff: Mapped[bool] = mapped_column(Boolean, default=False)


class VerdictRow(Base):
    __tablename__ = "verdicts"
    __table_args__ = (UniqueConstraint("shop_id", "subject_type", "subject_key"),)
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    door_run_id: Mapped[uuid.UUID | None] = _fk("door_runs.id", nullable=True)
    subject_type: Mapped[str] = mapped_column(String(20))
    question: Mapped[str | None] = mapped_column(Text)
    subject_key: Mapped[str] = mapped_column(String(80))
    verdict: Mapped[str] = mapped_column(String(20))
    evidence: Mapped[list[Any]] = mapped_column(default=list)
    rationale: Mapped[str] = mapped_column(Text)
    failure_mode_note: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(40))
    challenged: Mapped[bool] = mapped_column(Boolean, default=False)
    challenge_decision: Mapped[str | None] = mapped_column(String(20))
    override_verdict: Mapped[str | None] = mapped_column(String(20))
    override_reason: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None] = mapped_column(String(320))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LeakRow(Base):
    __tablename__ = "leaks"
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    door: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(Text)
    revenue_at_risk: Mapped[float] = mapped_column(Float)
    formula: Mapped[str] = mapped_column(Text)
    inputs: Mapped[dict[str, Any]] = mapped_column(default=dict)
    sources: Mapped[list[Any]] = mapped_column(default=list)
    severity: Mapped[int] = mapped_column(Integer)


class FixRow(Base):
    __tablename__ = "fixes"
    id: Mapped[uuid.UUID] = _id()
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    door: Mapped[str | None] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    leak_title: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    decided_by: Mapped[str | None] = mapped_column(String(320))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID | None] = _fk("orgs.id", nullable=True, ondelete="SET NULL")
    shop_id: Mapped[uuid.UUID | None] = _fk("shops.id", nullable=True, ondelete="SET NULL")
    actor: Mapped[str] = mapped_column(String(320))
    action: Mapped[str] = mapped_column(String(60), index=True)
    subject_type: Mapped[str] = mapped_column(String(40))
    subject_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = _created()


class LLMCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task: Mapped[str] = mapped_column(String(60), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(120))
    prompt_tokens: Mapped[int] = mapped_column(Integer)
    completion_tokens: Mapped[int] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    cache_hit: Mapped[bool] = mapped_column(Boolean)
    ok: Mapped[bool] = mapped_column(Boolean)
    error: Mapped[str | None] = mapped_column(String(200))
    shop_id: Mapped[str | None] = mapped_column(String(40), index=True)
    run_kind: Mapped[str] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LLMCacheRow(Base):
    __tablename__ = "llm_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class EvalRun(Base):
    __tablename__ = "eval_runs"
    id: Mapped[uuid.UUID] = _id()
    suite: Mapped[str] = mapped_column(String(10), index=True)
    metrics: Mapped[dict[str, Any]] = mapped_column(default=dict)
    passed: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = _created()


class CohortConsent(Base):
    __tablename__ = "cohort_consents"
    id: Mapped[uuid.UUID] = _id()
    domain_id: Mapped[uuid.UUID] = _fk("domains.id")
    consented_by: Mapped[str] = mapped_column(String(320))
    consented_at: Mapped[datetime] = _created()
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PublicCheckRow(Base):
    __tablename__ = "public_checks"
    id: Mapped[uuid.UUID] = _id()
    domain: Mapped[str] = mapped_column(String(253), index=True)
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = _created()


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    shop_id: Mapped[uuid.UUID] = _fk("shops.id")
    kind: Mapped[str] = mapped_column(String(40))
    door: Mapped[str | None] = mapped_column(String(20))
    at_sim: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    at_real: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_due", "status", "run_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(40))
    key: Mapped[str] = mapped_column(String(200), unique=True)
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    locked_by: Mapped[str | None] = mapped_column(String(80))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Outbox(Base):
    __tablename__ = "outbox"
    __table_args__ = (Index("ix_outbox_pending", "status"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(40))
    shop_id: Mapped[uuid.UUID | None] = _fk("shops.id", nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    sending_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
