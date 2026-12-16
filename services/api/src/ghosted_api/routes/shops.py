"""A shop through its checkpoints: truth sheet, predictions, plan approval, live timeline,
verdict review ('Challenge this'), fix approval, report."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from ghosted_engine.clock import utcnow
from ghosted_engine.domain import Claim, ClaimStatus, Door, ShopPlan, ShopState
from ghosted_engine.persona import buyer_questions
from ghosted_engine.shop.events import audit, emit
from ghosted_engine.shop.inbound import recompute_run_replies
from ghosted_engine.store import queue
from ghosted_engine.store.models import (
    ChatTurn,
    DoorRun,
    Event,
    FixRow,
    MessageRow,
    PredictionRow,
    Shop,
    TruthClaim,
    VerdictRow,
)
from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ghosted_api.deps import (
    EngineDep,
    MaybeUserDep,
    RunnerDep,
    SessionDep,
    actor,
    shop_for,
)
from ghosted_api.schemas import (
    ApproveIn,
    BulkClaimDecision,
    ChallengeIn,
    ChatTurnOut,
    ClaimDecision,
    ClaimIn,
    ClaimOut,
    DoorRunOut,
    EventOut,
    FixDecisionIn,
    FixOut,
    FunnelIn,
    MessageOut,
    PredictionIn,
    PredictionsIn,
    ReplyKindIn,
    ShopOut,
    ShopSummaryOut,
    VerdictOut,
)

router = APIRouter(prefix="/api/shops", tags=["shops"])
SSE_POLL_S = 0.8
SSE_MAX_S = 15 * 60


def _claims_scope(shop: Shop) -> ColumnElement[bool]:
    return (
        TruthClaim.shop_id == shop.id
        if shop.mode == "lab"
        else TruthClaim.domain_id == shop.domain_id
    )


def _claim_out(c: TruthClaim) -> ClaimOut:
    return ClaimOut(
        id=c.id,
        text=c.text,
        original_text=c.original_text,
        quote=c.quote,
        url=c.url,
        topic=c.topic,
        status=c.status,
        edited=c.text != c.original_text,
    )


def _require_draft(shop: Shop) -> None:
    if shop.state != ShopState.DRAFT.value:
        raise HTTPException(409, "The plan is already approved; this can no longer change.")


@router.get("")
async def list_shops(session: SessionDep, user: MaybeUserDep) -> list[ShopSummaryOut]:
    if user is None:
        return []
    rows = (
        await session.execute(
            select(Shop)
            .where(Shop.org_id == user.org_id)
            .order_by(Shop.created_at.desc())
            .limit(50)
        )
    ).scalars()
    return [
        ShopSummaryOut(
            id=s.id,
            mode=s.mode,
            domain=s.domain,
            scenario=s.scenario,
            state=s.state,
            created_at=s.created_at,
            ghosting_score=(s.report or {}).get("ghosting_score"),
        )
        for s in rows
    ]


@router.get("/{shop_id}")
async def get_shop(
    shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep, engine: EngineDep
) -> ShopOut:
    shop = await shop_for(shop_id, session, user)
    runs = (
        await session.execute(
            select(DoorRun).where(DoorRun.shop_id == shop.id).order_by(DoorRun.created_at)
        )
    ).scalars()
    preds = (
        await session.execute(select(PredictionRow).where(PredictionRow.shop_id == shop.id))
    ).scalars()
    counts = dict(
        (
            await session.execute(
                select(TruthClaim.status, func.count())
                .where(_claims_scope(shop))
                .group_by(TruthClaim.status)
            )
        ).all()
    )
    return ShopOut(
        id=shop.id,
        mode=shop.mode,
        domain=shop.domain,
        scenario=shop.scenario,
        state=shop.state,
        prepare_status=shop.prepare_status,
        plan=shop.plan,
        clock_mode=shop.clock_mode,
        compression=shop.compression,
        anchor_real=shop.anchor_real,
        anchor_sim=shop.anchor_sim,
        watch_hours=shop.watch_hours,
        knocked_at_sim=shop.knocked_at_sim,
        watch_until_sim=shop.watch_until_sim,
        sim_now=engine.clock_for(shop).now(),
        funnel_facts=shop.funnel_facts,
        failure_reason=shop.failure_reason,
        plan_approved_by=shop.plan_approved_by,
        plan_approved_at=shop.plan_approved_at,
        created_at=shop.created_at,
        doors=[
            DoorRunOut(
                id=r.id,
                door=r.door,
                window=r.window,
                state=r.state,
                steps=r.steps,
                blocked_reason=r.blocked_reason,
                error=r.error,
                knocked_at_sim=r.knocked_at_sim,
                first_reply_at_sim=r.first_reply_at_sim,
                first_reply_kind=r.first_reply_kind,
                first_human_reply_at_sim=r.first_human_reply_at_sim,
                facts=r.facts,
                has_screenshot=r.screenshot is not None,
            )
            for r in runs
        ],
        predictions=[
            PredictionIn(
                door=Door(p.door),
                expected_reply_minutes=p.expected_reply_minutes,
                expected_outcome=p.expected_outcome,
            )
            for p in preds
        ],
        claims={str(k): int(v) for k, v in counts.items()},
    )


# ---------------------------------------------------------------- truth sheet (checkpoint 2)


@router.get("/{shop_id}/claims")
async def list_claims(
    shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep
) -> list[ClaimOut]:
    shop = await shop_for(shop_id, session, user)
    rows = (
        await session.execute(
            select(TruthClaim).where(_claims_scope(shop)).order_by(TruthClaim.created_at)
        )
    ).scalars()
    return [_claim_out(c) for c in rows]


@router.post("/{shop_id}/claims")
async def add_claim(
    shop_id: uuid.UUID, body: ClaimIn, session: SessionDep, user: MaybeUserDep
) -> ClaimOut:
    async with session.begin():
        shop = await shop_for(shop_id, session, user)
        _require_draft(shop)
        claim = TruthClaim(
            shop_id=shop.id if shop.mode == "lab" else None,
            domain_id=shop.domain_id if shop.mode == "real" else None,
            text=body.text,
            original_text=body.text,
            quote=body.text,
            url=body.url or "added by the founder",
            topic=body.topic,
            status=ClaimStatus.CONFIRMED.value,
            decided_by=actor(user),
            decided_at=utcnow(),
        )
        session.add(claim)
        await session.flush()
        audit(
            session,
            actor=actor(user),
            action="claim.add",
            subject_type="claim",
            subject_id=str(claim.id),
            shop_id=shop.id,
            text=body.text,
        )
    return _claim_out(claim)


@router.patch("/{shop_id}/claims/{claim_id}")
async def decide_claim(
    shop_id: uuid.UUID,
    claim_id: uuid.UUID,
    body: ClaimDecision,
    session: SessionDep,
    user: MaybeUserDep,
) -> ClaimOut:
    async with session.begin():
        shop = await shop_for(shop_id, session, user)
        _require_draft(shop)
        claim = (
            await session.execute(
                select(TruthClaim).where(TruthClaim.id == claim_id, _claims_scope(shop))
            )
        ).scalar_one_or_none()
        if claim is None:
            raise HTTPException(404, "No such claim.")
        before = {"text": claim.text, "status": claim.status}
        if body.text is not None:
            claim.text = body.text
        if body.status is not None:
            claim.status = body.status
        claim.decided_by, claim.decided_at = actor(user), utcnow()
        audit(
            session,
            actor=actor(user),
            action="claim.decide",
            subject_type="claim",
            subject_id=str(claim.id),
            shop_id=shop.id,
            before=before,
            after={"text": claim.text, "status": claim.status},
        )
    return _claim_out(claim)


@router.post("/{shop_id}/claims/bulk")
async def bulk_claims(
    shop_id: uuid.UUID, body: BulkClaimDecision, session: SessionDep, user: MaybeUserDep
) -> dict[str, int]:
    async with session.begin():
        shop = await shop_for(shop_id, session, user)
        _require_draft(shop)
        rows = (
            (
                await session.execute(
                    select(TruthClaim).where(TruthClaim.id.in_(body.ids), _claims_scope(shop))
                )
            )
            .scalars()
            .all()
        )
        for c in rows:
            c.status, c.decided_by, c.decided_at = body.status, actor(user), utcnow()
        audit(
            session,
            actor=actor(user),
            action="claim.bulk",
            subject_type="shop",
            subject_id=str(shop.id),
            shop_id=shop.id,
            status=body.status,
            count=len(rows),
        )
    return {"updated": len(rows)}


# ---------------------------------------------------------------- predictions and funnel


@router.put("/{shop_id}/predictions")
async def set_predictions(
    shop_id: uuid.UUID, body: PredictionsIn, session: SessionDep, user: MaybeUserDep
) -> dict[str, int]:
    async with session.begin():
        shop = await shop_for(shop_id, session, user)
        _require_draft(shop)
        await session.execute(delete(PredictionRow).where(PredictionRow.shop_id == shop.id))
        for p in body.predictions:
            session.add(
                PredictionRow(
                    shop_id=shop.id,
                    door=p.door.value,
                    expected_reply_minutes=p.expected_reply_minutes,
                    expected_outcome=p.expected_outcome,
                )
            )
    return {"saved": len(body.predictions)}


@router.put("/{shop_id}/funnel")
async def set_funnel(
    shop_id: uuid.UUID, body: FunnelIn, session: SessionDep, user: MaybeUserDep, runner: RunnerDep
) -> dict[str, bool]:
    async with session.begin():
        shop = await shop_for(shop_id, session, user, lock=True)
        shop.funnel_facts = {
            **(shop.funnel_facts or {}),
            **body.facts.model_dump(mode="json"),
            "source": f"entered by {actor(user)}",
        }
        audit(
            session,
            actor=actor(user),
            action="funnel.set",
            subject_type="shop",
            subject_id=str(shop.id),
            shop_id=shop.id,
            facts=body.facts.model_dump(mode="json"),
        )
        if shop.state in (ShopState.REPORTED.value, ShopState.CLOSED.value):
            await _recompute(session, shop)
    if runner:
        runner.poke()
    return {"ok": True}


# ---------------------------------------------------------------- plan approval (checkpoint 3)


@router.post("/{shop_id}/approve")
async def approve(
    shop_id: uuid.UUID, body: ApproveIn, session: SessionDep, user: MaybeUserDep, runner: RunnerDep
) -> dict[str, str]:
    if not body.understood:
        raise HTTPException(422, "Confirm you have read what Ghosted will do.")
    async with session.begin():
        shop = await shop_for(shop_id, session, user, lock=True)
        _require_draft(shop)
        if shop.prepare_status.get("stage") != "ready":
            raise HTTPException(409, "Ghosted is still reading the site.")
        claims = (
            (await session.execute(select(TruthClaim).where(_claims_scope(shop)))).scalars().all()
        )
        undecided = sum(c.status == ClaimStatus.PROPOSED.value for c in claims)
        if undecided:
            raise HTTPException(
                409, f"{undecided} claim(s) still need your decision before the shop can run."
            )
        confirmed = [
            Claim(id=f"c{i}", text=c.text, quote=c.quote, url=c.url, topic=c.topic)
            for i, c in enumerate(c for c in claims if c.status == ClaimStatus.CONFIRMED.value)
        ]
        plan = ShopPlan.model_validate(shop.plan)
        if body.doors is not None:
            unknown = set(body.doors) - set(plan.doors)
            if unknown:
                raise HTTPException(422, f"Not detected on the site: {sorted(unknown)}")
            plan.doors = [d for d in plan.doors if d in body.doors]
        if not plan.doors:
            raise HTTPException(422, "Pick at least one door to test.")
        plan.questions = buyer_questions(confirmed)
        shop.plan = {**shop.plan, **plan.model_dump(mode="json")}
        shop.state = ShopState.APPROVED.value
        shop.plan_approved_by, shop.plan_approved_at = actor(user), utcnow()
        emit(session, shop.id, "shop.approved", utcnow(), doors=[d.value for d in plan.doors])
        audit(
            session,
            actor=actor(user),
            action="plan.approve",
            subject_type="shop",
            subject_id=str(shop.id),
            shop_id=shop.id,
            doors=[d.value for d in plan.doors],
            confirmed_claims=len(confirmed),
        )
        await queue.enqueue(
            session, "shop.start", f"start:{shop.id}", {"shop_id": str(shop.id)}, utcnow()
        )
    if runner:
        runner.poke()
    return {"state": "approved"}


@router.post("/{shop_id}/cancel")
async def cancel(shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep) -> dict[str, str]:
    async with session.begin():
        shop = await shop_for(shop_id, session, user, lock=True)
        if shop.state in (ShopState.CLOSED.value, ShopState.FAILED.value, ShopState.REPORTED.value):
            raise HTTPException(409, "This shop has already finished.")
        shop.state, shop.failure_reason = ShopState.FAILED.value, f"stopped by {actor(user)}"
        emit(session, shop.id, "shop.stopped", utcnow(), reason="stopped by the founder")
        audit(
            session,
            actor=actor(user),
            action="shop.cancel",
            subject_type="shop",
            subject_id=str(shop.id),
            shop_id=shop.id,
        )
    return {"state": "failed"}


# ---------------------------------------------------------------- live timeline


@router.get("/{shop_id}/events")
async def events(
    shop_id: uuid.UUID, request: Request, session: SessionDep, user: MaybeUserDep, engine: EngineDep
) -> StreamingResponse:
    await shop_for(shop_id, session, user)
    last = request.headers.get("Last-Event-ID") or request.query_params.get("after") or "0"
    try:
        after = int(last)
    except ValueError:
        after = 0

    async def stream() -> AsyncIterator[bytes]:
        cursor, started = after, utcnow()
        yield b"retry: 2000\n\n"
        while utcnow() - started < timedelta(seconds=SSE_MAX_S):
            if await request.is_disconnected():
                return
            async with engine.sm() as s:
                rows = (
                    (
                        await s.execute(
                            select(Event)
                            .where(Event.shop_id == shop_id, Event.id > cursor)
                            .order_by(Event.id)
                            .limit(200)
                        )
                    )
                    .scalars()
                    .all()
                )
            for e in rows:
                cursor = e.id
                body = EventOut(
                    id=e.id,
                    kind=e.kind,
                    door=e.door,
                    at_sim=e.at_sim,
                    at_real=e.at_real,
                    data=e.data,
                ).model_dump_json()
                yield f"id: {e.id}\nevent: shop\ndata: {body}\n\n".encode()
            if not rows:
                yield b": keepalive\n\n"
            await asyncio.sleep(SSE_POLL_S)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{shop_id}/events.json")
async def events_json(
    shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep, after: int = 0
) -> list[EventOut]:
    await shop_for(shop_id, session, user)
    rows = (
        await session.execute(
            select(Event)
            .where(Event.shop_id == shop_id, Event.id > after)
            .order_by(Event.id)
            .limit(500)
        )
    ).scalars()
    return [
        EventOut(id=e.id, kind=e.kind, door=e.door, at_sim=e.at_sim, at_real=e.at_real, data=e.data)
        for e in rows
    ]


@router.get("/{shop_id}/doors/{run_id}/screenshot")
async def screenshot(
    shop_id: uuid.UUID, run_id: uuid.UUID, session: SessionDep, user: MaybeUserDep
) -> Response:
    await shop_for(shop_id, session, user)
    png = (
        await session.execute(
            select(DoorRun.screenshot).where(DoorRun.id == run_id, DoorRun.shop_id == shop_id)
        )
    ).scalar_one_or_none()
    if not png:
        raise HTTPException(404, "No screenshot for this door.")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{shop_id}/messages")
async def messages(shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep) -> list[MessageOut]:
    await shop_for(shop_id, session, user)
    rows = (
        await session.execute(
            select(MessageRow, DoorRun.door)
            .join(DoorRun, DoorRun.id == MessageRow.door_run_id, isouter=True)
            .where(MessageRow.shop_id == shop_id)
            .order_by(MessageRow.received_at_sim)
        )
    ).all()
    return [
        MessageOut(
            id=m.id,
            door=door,
            direction=m.direction,
            transport=m.transport,
            from_addr=m.from_addr,
            from_name=m.from_name,
            to_addr=m.to_addr,
            subject=m.subject,
            body_text=m.body_text,
            kind=m.kind,
            classification=m.classification,
            placement=m.placement,
            auth=m.auth,
            links=m.links,
            received_at_sim=m.received_at_sim,
        )
        for m, door in rows
    ]


@router.post("/{shop_id}/messages/{message_id}/kind")
async def set_reply_kind(
    shop_id: uuid.UUID,
    message_id: uuid.UUID,
    body: ReplyKindIn,
    session: SessionDep,
    user: MaybeUserDep,
    engine: EngineDep,
    runner: RunnerDep,
) -> dict[str, str]:
    """The founder knows their own team: a reply's type can be corrected by hand."""
    async with session.begin():
        shop = await shop_for(shop_id, session, user, lock=True)
        m = (
            await session.execute(
                select(MessageRow)
                .where(
                    MessageRow.id == message_id,
                    MessageRow.shop_id == shop.id,
                    MessageRow.direction == "in",
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if m is None or m.door_run_id is None:
            raise HTTPException(404, "No such reply.")
        before = m.kind
        m.kind = body.kind
        m.classification = {**m.classification, "method": "founder", "founder_reason": body.reason}
        run = (
            await session.execute(
                select(DoorRun).where(DoorRun.id == m.door_run_id).with_for_update()
            )
        ).scalar_one()
        await recompute_run_replies(session, run)
        emit(
            session,
            shop.id,
            "reply.reclassified",
            engine.clock_for(shop).now(),
            door=run.door,
            reply_kind=body.kind,
            by="founder",
        )
        audit(
            session,
            actor=actor(user),
            action="reply.classify",
            subject_type="message",
            subject_id=str(m.id),
            shop_id=shop.id,
            reason=body.reason or None,
            before=before,
            after=body.kind,
        )
        if shop.report is not None:
            await _recompute(session, shop)
    if runner:
        runner.poke()
    return {"kind": body.kind}


@router.get("/{shop_id}/chat")
async def chat_turns(
    shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep
) -> list[ChatTurnOut]:
    await shop_for(shop_id, session, user)
    rows = (
        await session.execute(
            select(ChatTurn)
            .join(DoorRun, DoorRun.id == ChatTurn.door_run_id)
            .where(DoorRun.shop_id == shop_id)
            .order_by(ChatTurn.asked_at_sim, ChatTurn.question_key)
        )
    ).scalars()
    return [
        ChatTurnOut(
            question_key=t.question_key,
            question=t.question,
            answer=t.answer,
            answer_latency_ms=t.answer_latency_ms,
            handoff=t.handoff,
        )
        for t in rows
    ]


# ---------------------------------------------------------------- verdict review (checkpoint 4)


@router.get("/{shop_id}/verdicts")
async def verdicts(shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep) -> list[VerdictOut]:
    await shop_for(shop_id, session, user)
    rows = (
        (
            await session.execute(
                select(VerdictRow)
                .where(VerdictRow.shop_id == shop_id)
                .order_by(VerdictRow.subject_type, VerdictRow.subject_key)
            )
        )
        .scalars()
        .all()
    )
    answers = {
        t.question_key: t.answer
        for t in (
            await session.execute(
                select(ChatTurn)
                .join(DoorRun, DoorRun.id == ChatTurn.door_run_id)
                .where(DoorRun.shop_id == shop_id)
            )
        ).scalars()
    }
    return [
        VerdictOut(
            id=v.id,
            subject_type=v.subject_type,
            subject_key=v.subject_key,
            question=v.question,
            answer=answers.get(v.subject_key) if v.subject_type == "chat_answer" else None,
            verdict=v.verdict,
            effective_verdict=v.override_verdict
            if v.challenge_decision == "override" and v.override_verdict
            else v.verdict,
            evidence=v.evidence,
            rationale=v.rationale,
            failure_mode_note=v.failure_mode_note,
            method=v.method,
            challenged=v.challenged,
            challenge_decision=v.challenge_decision,
            override_verdict=v.override_verdict,
            override_reason=v.override_reason,
            decided_by=v.decided_by,
        )
        for v in rows
    ]


async def _recompute(session: AsyncSession, shop: Shop) -> None:
    await queue.enqueue(
        session,
        "shop.report",
        f"report:{shop.id}:{utcnow().timestamp():.3f}",
        {"shop_id": str(shop.id)},
        utcnow(),
    )


@router.post("/{shop_id}/verdicts/{verdict_id}/challenge")
async def challenge(
    shop_id: uuid.UUID,
    verdict_id: uuid.UUID,
    body: ChallengeIn,
    session: SessionDep,
    user: MaybeUserDep,
    runner: RunnerDep,
) -> dict[str, str]:
    async with session.begin():
        shop = await shop_for(shop_id, session, user, lock=True)
        if shop.state not in (ShopState.REPORTED.value, ShopState.CLOSED.value):
            raise HTTPException(409, "Verdicts can be challenged once the report is ready.")
        v = (
            await session.execute(
                select(VerdictRow).where(VerdictRow.id == verdict_id, VerdictRow.shop_id == shop.id)
            )
        ).scalar_one_or_none()
        if v is None:
            raise HTTPException(404, "No such verdict.")
        if body.decision == "override" and body.override_verdict is None:
            raise HTTPException(422, "Say which verdict should replace it.")
        before = {"decision": v.challenge_decision, "override": v.override_verdict}
        v.challenged = True
        v.challenge_decision = body.decision
        v.override_verdict = str(body.override_verdict) if body.decision == "override" else None
        v.override_reason = body.reason
        v.decided_by, v.decided_at = actor(user), utcnow()
        emit(
            session,
            shop.id,
            "verdict.challenged",
            utcnow(),
            subject=v.subject_key,
            decision=body.decision,
        )
        audit(
            session,
            actor=actor(user),
            action="verdict.challenge",
            subject_type="verdict",
            subject_id=str(v.id),
            shop_id=shop.id,
            reason=body.reason,
            before=before,
            after={"decision": v.challenge_decision, "override": v.override_verdict},
        )
        await _recompute(session, shop)
    if runner:
        runner.poke()
    return {"status": "recomputing"}


# ---------------------------------------------------------------- fixes (checkpoint 5)


@router.get("/{shop_id}/fixes")
async def fixes(shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep) -> list[FixOut]:
    await shop_for(shop_id, session, user)
    rows = (
        await session.execute(select(FixRow).where(FixRow.shop_id == shop_id).order_by(FixRow.kind))
    ).scalars()
    return [
        FixOut(
            id=f.id,
            door=f.door,
            kind=f.kind,
            title=f.title,
            body=f.body,
            leak_title=f.leak_title,
            status=f.status,
            decided_by=f.decided_by,
            decision_note=f.decision_note,
        )
        for f in rows
    ]


@router.post("/{shop_id}/fixes/{fix_id}")
async def decide_fix(
    shop_id: uuid.UUID,
    fix_id: uuid.UUID,
    body: FixDecisionIn,
    session: SessionDep,
    user: MaybeUserDep,
) -> FixOut:
    """Approving a fix records the decision. Ghosted never applies it anywhere."""
    async with session.begin():
        shop = await shop_for(shop_id, session, user)
        f = (
            await session.execute(
                select(FixRow).where(FixRow.id == fix_id, FixRow.shop_id == shop.id)
            )
        ).scalar_one_or_none()
        if f is None:
            raise HTTPException(404, "No such fix.")
        before = {"status": f.status, "body_changed": False}
        if body.body is not None and body.body != f.body:
            f.body = body.body
            before["body_changed"] = True
        f.status, f.decision_note = body.status, body.note
        f.decided_by, f.decided_at = actor(user), utcnow()
        audit(
            session,
            actor=actor(user),
            action="fix.decide",
            subject_type="fix",
            subject_id=str(f.id),
            shop_id=shop.id,
            reason=body.note,
            before=before,
            status=body.status,
        )
    return FixOut(
        id=f.id,
        door=f.door,
        kind=f.kind,
        title=f.title,
        body=f.body,
        leak_title=f.leak_title,
        status=f.status,
        decided_by=f.decided_by,
        decision_note=f.decision_note,
    )


@router.get("/{shop_id}/report")
async def report(shop_id: uuid.UUID, session: SessionDep, user: MaybeUserDep) -> Response:
    shop = await shop_for(shop_id, session, user)
    if shop.report is None:
        raise HTTPException(404, "The report is not ready yet.")
    return Response(json.dumps(shop.report), media_type="application/json")
