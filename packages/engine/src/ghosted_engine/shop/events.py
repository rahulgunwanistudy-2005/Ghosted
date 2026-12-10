"""Shop events feed the live Door Timeline (SSE) and the audit trail."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ghosted_engine.store.models import AuditLog, Event


def emit(
    session: AsyncSession,
    shop_id: uuid.UUID,
    kind: str,
    at_sim: datetime,
    door: str | None = None,
    **data: Any,
) -> None:
    session.add(Event(shop_id=shop_id, kind=kind, door=door, at_sim=at_sim, data=data))


def audit(
    session: AsyncSession,
    *,
    actor: str,
    action: str,
    subject_type: str,
    subject_id: str,
    shop_id: uuid.UUID | None = None,
    org_id: uuid.UUID | None = None,
    reason: str | None = None,
    **data: Any,
) -> None:
    session.add(
        AuditLog(
            actor=actor,
            action=action,
            subject_type=subject_type,
            subject_id=subject_id,
            shop_id=shop_id,
            org_id=org_id,
            reason=reason,
            data=data,
        )
    )
