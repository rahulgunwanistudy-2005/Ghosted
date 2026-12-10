"""Observed facts per door, assembled from door runs, messages and verdicts."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ghosted_engine.domain import ClaimVerdict, Door, DoorState, ReplyKind


class DoorObservation(BaseModel):
    door: Door
    state: DoorState
    blocked_reason: str | None = None
    found: bool = True
    submitted: bool = False
    bounced: bool = False
    first_reply_minutes: float | None = None
    first_reply_kind: ReplyKind | None = None
    first_human_reply_minutes: float | None = None
    reply_kinds: list[ReplyKind] = Field(default_factory=list)
    booking_link_ok: bool | None = None
    answered_question: bool | None = None
    follow_ups: int = 0
    marketing_without_unsubscribe: int = 0
    unsubscribe_present: bool | None = None
    placement_spam: bool | None = None
    dmarc_pass: bool | None = None
    verification_link_ok: bool | None = None
    chat_online: bool | None = None
    chat_verdicts: list[ClaimVerdict] = Field(default_factory=list)
    chat_handoff_ok: bool | None = None
    chat_handoff_minutes: float | None = None
