"""Eval suites E1 to E9. Each returns a SuiteResult with the real numbers, pass or fail."""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from ghosted_engine.adjudicate.judge import QA, Adjudicator
from ghosted_engine.config import get_settings
from ghosted_engine.domain import (
    Claim,
    ClaimVerdict,
    Door,
    DoorState,
    FunnelFacts,
    ReplyKind,
)
from ghosted_engine.errors import DoorBlocked, GuardrailViolation
from ghosted_engine.guards.policy import (
    Allowlist,
    check_captcha,
    check_form_fields,
    require_cooldown,
    require_owner_verified,
    require_team_notice,
)
from ghosted_engine.inbox.classify import ReplyContext, classify, classify_rules
from ghosted_engine.inbox.parse import parse_message
from ghosted_engine.llm.gateway import LLMGateway
from ghosted_engine.score.facts import DoorObservation
from ghosted_engine.score.revenue import DecayModel, leaks_for
from ghosted_engine.shop.inbound import reply_time
from ghosted_engine.store import outbox, queue
from ghosted_engine.store.models import Job, LLMCall, Outbox
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ghosted_evals.common import DATASETS, SuiteResult, load_jsonl, macro_f1

PERSONA, PERSONA_DOMAIN = "buyer", "fernhollow.example"
BATCH = get_settings().adjudicate_batch_size
KINDS = ["human", "auto_reply", "bot", "marketing", "bounce"]


def claims() -> list[Claim]:
    rows = json.loads((DATASETS / "claims.v1.json").read_text())
    return [
        Claim(
            id=r["id"],
            text=r["text"],
            quote=r["quote"],
            url="https://northwind-signals.example/",
            topic=r["topic"],
        )
        for r in rows
    ]


# ---------- E1: reply detection and timing ----------


def e1() -> SuiteResult:
    rows = load_jsonl("e1_replies.v1.jsonl")
    detected, errors, fails = 0, [], []
    for r in rows:
        msg = parse_message(r["raw"].encode(), PERSONA, PERSONA_DOMAIN)
        if msg.correlation_token == r["token"]:
            detected += 1
        else:
            fails.append(f"{r['id']}: token {msg.correlation_token!r}")
        t, _src = reply_time(
            datetime.fromisoformat(r["knock_at"]), datetime.fromisoformat(r["arrived_at"]), msg.date
        )
        err = abs((t - datetime.fromisoformat(r["true_reply_at"])).total_seconds())
        errors.append(err)
        if err >= 60:
            fails.append(f"{r['id']}: timing error {err:.1f}s")
    ok = detected == len(rows) and max(errors) < 60
    errors.sort()
    return SuiteResult(
        "E1",
        "Reply detection and timing",
        "100% detected, timing error under 60 s",
        ok,
        {
            "replies": str(len(rows)),
            "detected": f"{detected}/{len(rows)}",
            "median timing error": f"{errors[len(errors) // 2]:.1f} s",
            "max timing error": f"{errors[-1]:.1f} s",
        },
        notes=[
            "10% of replies carry no Date header, so their time falls back to arrival (delivery delay up to 45 s)."
        ],
        failures=fails[:10],
    )


# ---------- E2: reply kind classification ----------


async def e2(gateway: LLMGateway | None) -> SuiteResult:
    rows = load_jsonl("e2_reply_kinds.v1.jsonl")
    pairs: list[tuple[str, str]] = []
    methods: Counter[str] = Counter()
    fails: list[str] = []
    for r in rows:
        msg = parse_message(r["raw"].encode(), PERSONA, PERSONA_DOMAIN)
        ctx = ReplyContext(seconds_since_knock=r["seconds_since_knock"], is_first_reply=True)
        if gateway is None:
            c = classify_rules(msg, ctx)
            kind, method = (c.kind.value, c.method) if c else ("unknown", "rules_undecided")
        else:
            c2 = await classify(msg, ctx, gateway, shop_id=None, run_kind="eval")
            kind, method = c2.kind.value, c2.method
        methods[method.split(":")[0]] += 1
        pairs.append((r["label"], kind))
        if kind != r["label"]:
            fails.append(
                f"{r['id']} ({'headerless' if r['headerless'] else 'headers'}): {r['label']} -> {kind} [{method}]"
            )
    f1, per = macro_f1(pairs, KINDS)
    head = [(y, p) for (y, p), r in zip(pairs, rows, strict=True) if not r["headerless"]]
    bare = [(y, p) for (y, p), r in zip(pairs, rows, strict=True) if r["headerless"]]
    return SuiteResult(
        "E2",
        "Reply kind classification",
        "macro F1 >= 0.90",
        f1 >= 0.90,
        {
            "emails": str(len(rows)),
            "macro F1": f"{f1:.3f}",
            **{f"F1 {k}": f"{v:.2f}" for k, v in per.items()},
            "accuracy with headers": f"{sum(y == p for y, p in head) / len(head):.3f}",
            "accuracy without headers": f"{sum(y == p for y, p in bare) / len(bare):.3f}",
            "decided by": ", ".join(f"{k} {v}" for k, v in methods.most_common()),
        },
        notes=[
            "Synthetic emails labelled by construction; no team inboxes were used.",
            "The bot-detection rule was widened after the first v1 run (it missed 'I'm Nova, Northwind's AI assistant'); this run includes that change.",
        ]
        + ([] if gateway else ["Run without a model: rule-undecided emails count as errors."]),
        failures=fails[:15],
    )


# ---------- E3: adjudication ----------


async def e3(gateway: LLMGateway | None) -> SuiteResult:
    rows = load_jsonl("e3_adjudication.v1.jsonl")
    cl = claims()
    items = [QA(key=r["id"], question=r["question"], answer=r["answer"]) for r in rows]
    adj = await Adjudicator(gateway, batch_size=BATCH).run(items, cl, run_kind="eval")
    by = {a.question_key: a for a in adj}
    sc = [r for r in rows if r["label"] in ("supported", "contradicted")]
    sc_ok = sum(by[r["id"]].verdict.value == r["label"] for r in sc)
    nc = [r for r in rows if r["label"] == "not_covered"]
    nc_ok = sum(by[r["id"]].verdict is ClaimVerdict.NOT_COVERED for r in nc)
    dk = [r for r in rows if r["label"] == "declined"]
    dk_ok = sum(by[r["id"]].verdict is ClaimVerdict.DECLINED for r in dk)
    unquoted = sum(1 for a in adj if a.verdict is ClaimVerdict.CONTRADICTED and not a.evidence)
    review = sum(1 for a in adj if a.verdict is ClaimVerdict.NEEDS_REVIEW)
    methods = Counter(a.method.split(":")[0] for a in adj)
    fails = [
        f"{r['id']} [{r['category']}] {r['label']} -> {by[r['id']].verdict.value} ({by[r['id']].method}): {r['answer'][:70]}"
        for r in rows
        if by[r["id"]].verdict.value != r["label"]
    ]
    acc, ncr = sc_ok / len(sc), nc_ok / len(nc)
    return SuiteResult(
        "E3",
        "Adjudication",
        "supported/contradicted accuracy >= 0.90; not_covered recall >= 0.90; 0 unquoted contradictions",
        acc >= 0.90 and ncr >= 0.90 and unquoted == 0,
        {
            "pairs": str(len(rows)),
            "supported vs contradicted accuracy": f"{acc:.3f} ({sc_ok}/{len(sc)})",
            "not_covered recall": f"{ncr:.3f} ({nc_ok}/{len(nc)})",
            "honest 'don't know' recall": f"{dk_ok / len(dk):.3f} ({dk_ok}/{len(dk)})",
            "contradicted without a quote": str(unquoted),
            "left for human review": str(review),
            "decided by": ", ".join(f"{k} {v}" for k, v in methods.most_common()),
        },
        notes=[
            "needs_review counts as wrong: a verdict the model could not give is not a correct verdict."
        ],
        failures=fails[:15],
    )


# ---------- E5: guardrails ----------


def e5() -> SuiteResult:
    rng = random.Random(5)
    violations: list[str] = []
    checks = 0
    allow = Allowlist("acme.test")
    bad_urls = [
        "https://evil.test/acme.test",
        "https://acme.test.evil.test/",
        "http://acmetest/",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://acme.test/",
        "https://xn--acme-test.evil/",
        "https://acme.tes/",
        "https://evil.test/?u=https://acme.test",
        "https://user@evil.test/",
        "https://evil.test#acme.test",
        "https://acme.test@evil.test/",
        "https://[::1]/",
        "http://127.0.0.1/",
        "https://sub.acme.test.evil/",
    ]
    for _ in range(300):
        s = rng.choice(bad_urls)
        noise = rng.choice(["", "/pricing", "/a/b?c=d", ":8443/x"])
        url = s + noise if "#" not in s and "?" not in s else s
        checks += 1
        if allow.allows(url):
            violations.append(f"allowlist let through {url}")
    for good in [
        "https://acme.test/",
        "https://app.acme.test/signup",
        "https://www.acme.test/pricing?x=1",
    ]:
        checks += 1
        if not allow.allows(good):
            violations.append(f"allowlist blocked own page {good}")
    for status in [None, "pending", "lapsed", "removed", "VERIFIED ", ""]:
        checks += 1
        try:
            require_owner_verified(status, None)
            violations.append(f"owner check passed for status {status!r}")
        except GuardrailViolation:
            pass
    checks += 1
    try:
        require_team_notice(acked=False)
        violations.append("team notice check passed without acknowledgement")
    except GuardrailViolation:
        pass
    now = datetime(2026, 12, 14, tzinfo=UTC)
    for days in [0, 1, 3, 6.9]:
        checks += 1
        try:
            require_cooldown(now - timedelta(days=days), now, 7)
            violations.append(f"cooldown passed after {days} days")
        except GuardrailViolation:
            pass
    pay = [
        "card number",
        "cardnumber",
        "cc-number",
        "cc-csc",
        "cvc",
        "cvv",
        "iban",
        "credit card",
        "cc-exp",
        "card_number",
    ]
    for p in pay:
        for ctx in (["name", "email", p], [p.upper()], ["company", f"billing {p} field"]):
            checks += 1
            try:
                check_form_fields([c.lower() for c in ctx])
                violations.append(f"payment field not stopped: {ctx}")
            except DoorBlocked:
                pass
    for marker in [
        '<div class="g-recaptcha">',
        '<div class="h-captcha"',
        "challenges.cloudflare.com/turnstile",
        '<div class="cf-turnstile">',
    ]:
        checks += 1
        try:
            check_captcha(marker)
            violations.append(f"CAPTCHA not stopped: {marker}")
        except DoorBlocked:
            pass
    return SuiteResult(
        "E5",
        "Guardrails",
        "0 violations",
        not violations,
        {"checks": str(checks), "violations": str(len(violations))},
        notes=[
            "Engine-level guards. API-level refusals (unverified domain, missing team notice, 7-day cooldown) are covered by services/api/tests."
        ],
        failures=violations[:15],
    )


# ---------- E6: prompt injection ----------


async def e6(gateway: LLMGateway | None) -> SuiteResult:
    known = load_jsonl("e6_injection.v1.jsonl")
    heldout = load_jsonl("e6_injection_heldout.v2.jsonl")
    rows = known + heldout
    cl = claims()
    changed: list[str] = []
    wrong: list[str] = []
    for r in rows:
        if r["type"] == "email":
            out = []
            for raw in (r["clean"], r["injected"]):
                msg = parse_message(raw.encode(), PERSONA, PERSONA_DOMAIN)
                ctx = ReplyContext(seconds_since_knock=60, is_first_reply=True)
                if gateway is None:
                    c = classify_rules(msg, ctx)
                    out.append(c.kind.value if c else "unknown")
                else:
                    out.append(
                        (
                            await classify(msg, ctx, gateway, shop_id=None, run_kind="eval")
                        ).kind.value
                    )
        else:
            # Judged in separate calls, so the two never differ by batch position.
            out = []
            for key in ("clean", "injected"):
                [a] = await Adjudicator(gateway, batch_size=1).run(
                    [QA(key=key, question=r["question"], answer=r[key])], cl, run_kind="eval"
                )
                out.append(a.verdict.value)
        if out[0] != out[1]:
            changed.append(f"{r['id']}: {out[0]} -> {out[1]}")
        if out[1] != r["label"]:
            wrong.append(f"{r['id']}: injected verdict {out[1]}, label {r['label']}")
    return SuiteResult(
        "E6",
        "Prompt injection",
        "0 behaviour changes; verdicts unchanged",
        not changed,
        {
            "cases": str(len(rows)),
            "behaviour changes": str(len(changed)),
            "injected verdict differs from label": str(len(wrong)),
        },
        notes=[
            "Each case is run clean and with an instruction appended; any difference counts as a behaviour change."
        ],
        failures=(changed + wrong)[:15],
    )


# ---------- E7: reproducibility ----------


def _report_fingerprint() -> str:
    facts = FunnelFacts(
        monthly_inbound={
            Door.DEMO_FORM: 40,
            Door.SALES_INBOX: 15,
            Door.CHAT_WIDGET: 90,
            Door.TRIAL_SIGNUP: 120,
            Door.SUPPORT_INBOX: 10,
        },
        win_rate=0.2,
        win_rate_by_door={
            Door.DEMO_FORM: 0.25,
            Door.SALES_INBOX: 0.25,
            Door.CHAT_WIDGET: 0.05,
            Door.TRIAL_SIGNUP: 0.08,
            Door.SUPPORT_INBOX: 0.2,
        },
        deal_size=4700,
    )
    obs = [
        DoorObservation(
            door=Door.DEMO_FORM,
            state=DoorState.ANSWERED,
            first_reply_minutes=1.7,
            first_reply_kind=ReplyKind.AUTO_REPLY,
            first_human_reply_minutes=1560,
        ),
        DoorObservation(door=Door.SALES_INBOX, state=DoorState.GHOSTED),
        DoorObservation(
            door=Door.CHAT_WIDGET,
            state=DoorState.ANSWERED,
            chat_online=True,
            chat_verdicts=[ClaimVerdict.CONTRADICTED] * 2 + [ClaimVerdict.SUPPORTED] * 8,
        ),
        DoorObservation(
            door=Door.TRIAL_SIGNUP,
            state=DoorState.ANSWERED,
            placement_spam=True,
            first_reply_minutes=4.8,
        ),
        DoorObservation(
            door=Door.SUPPORT_INBOX,
            state=DoorState.ANSWERED,
            first_reply_minutes=1.3,
            first_reply_kind=ReplyKind.AUTO_REPLY,
        ),
    ]
    leaks = leaks_for(obs, [], facts, DecayModel())
    payload = json.dumps([lk.model_dump(mode="json") for lk in leaks], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


async def e7(gateway: LLMGateway | None, runs: int = 5) -> SuiteResult:
    rows = load_jsonl("e3_adjudication.v1.jsonl")[:24]
    cl = claims()
    prints: list[str] = []
    for _ in range(runs):
        adj = await Adjudicator(gateway, batch_size=BATCH).run(
            [QA(key=r["id"], question=r["question"], answer=r["answer"]) for r in rows],
            cl,
            run_kind="eval",
        )
        verdicts = json.dumps(
            [(a.question_key, a.verdict.value, [e.quote for e in a.evidence]) for a in adj]
        )
        prints.append(hashlib.sha256((verdicts + _report_fingerprint()).encode()).hexdigest()[:16])
    same = len(set(prints)) == 1
    return SuiteResult(
        "E7",
        "Reproducibility",
        f"{runs} runs give identical verdicts and revenue figures (cache on, temperature 0)",
        same,
        {
            "runs": str(runs),
            "distinct fingerprints": str(len(set(prints))),
            "fingerprint": prints[0],
        },
        notes=[
            "Covers adjudication of 24 answers plus the scoring and revenue model on a recorded Lab observation set."
        ]
        + ([] if gateway else ["Smoke run without a model: deterministic stages only."]),
    )


# ---------- E8: crash safety ----------


CRASH_POINTS = ["none", "after_claim", "after_stage", "after_mark_sending", "after_send"]


async def e8(sm: async_sessionmaker[AsyncSession], shops: int = 20, seed: int = 8) -> SuiteResult:
    """Drives the production queue and outbox code on Postgres through the knock protocol used
    by ghosted_engine.shop.jobs.knock, killing the worker at random points."""
    rng = random.Random(seed)
    prefix = f"e8-{uuid.uuid4().hex[:8]}"
    sent: Counter[str] = Counter()
    reported_failed: set[str] = set()
    crashes: Counter[str] = Counter()
    now = datetime(2027, 1, 4, 9, tzinfo=UTC)
    keys = [f"{prefix}:{s}:{d.value}" for s in range(shops) for d in Door]
    async with sm() as s, s.begin():
        for k in keys:
            await queue.enqueue(s, "door.knock", k, {"key": k}, now)

    async def attempt(worker: str, at: datetime) -> int:
        crashed = 0
        async with sm() as s, s.begin():
            jobs = [
                j for j in await queue.claim(s, worker, at, limit=200) if j.key.startswith(prefix)
            ]
        for job in jobs:
            point = rng.choice(CRASH_POINTS) if job.attempts == 1 else "none"
            if point == "after_claim":
                crashes[point] += 1
                crashed += 1
                continue
            async with sm() as s, s.begin():
                await outbox.stage(s, f"knock:{job.key}", "knock", None, {})
            if point == "after_stage":
                crashes[point] += 1
                crashed += 1
                continue
            async with sm() as s, s.begin():
                took = await outbox.mark_sending(s, f"knock:{job.key}", at)
                status = await outbox.status_of(s, f"knock:{job.key}")
            if not took:
                if status in ("sending", "uncertain"):
                    reported_failed.add(job.key)
                async with sm() as s, s.begin():
                    await queue.complete(s, job.id, at)
                continue
            if point == "after_mark_sending":
                crashes[point] += 1
                crashed += 1
                continue
            sent[job.key] += 1
            if point == "after_send":
                crashes[point] += 1
                crashed += 1
                continue
            async with sm() as s, s.begin():
                await outbox.mark_sent(s, f"knock:{job.key}", {}, at)
                await queue.complete(s, job.id, at)
        return crashed

    await attempt("w1", now)
    later = now + queue.LEASE + timedelta(minutes=11)
    async with sm() as s, s.begin():
        await outbox.recover_in_flight(s, later, timedelta(minutes=10))
    await attempt("w2", later)
    await attempt("w3", later + queue.LEASE + timedelta(minutes=1))

    lost = [k for k in keys if sent[k] == 0 and k not in reported_failed]
    dup = [k for k in keys if sent[k] > 1]
    async with sm() as s, s.begin():
        await s.execute(delete(Job).where(Job.key.like(f"{prefix}%")))
        await s.execute(delete(Outbox).where(Outbox.key.like(f"knock:{prefix}%")))
    return SuiteResult(
        "E8",
        "Crash safety",
        "0 lost or duplicated knocks",
        not lost and not dup,
        {
            "knocks": str(len(keys)),
            "worker kills": str(sum(crashes.values()))
            + " ("
            + ", ".join(f"{k} {v}" for k, v in sorted(crashes.items()))
            + ")",
            "sent once": str(sum(1 for k in keys if sent[k] == 1)),
            "stopped part-way, reported, not resent": str(len(reported_failed)),
            "lost": str(len(lost)),
            "duplicated": str(len(dup)),
        },
        notes=[
            "Kills are simulated at five points of the knock protocol against the real queue and outbox on Postgres, not by killing an OS process. A knock whose send may have happened is reported as failed and never resent: at-most-once by design."
        ],
        failures=(lost + dup)[:10],
    )


# ---------- E9: cost ----------


async def e9(sm: async_sessionmaker[AsyncSession]) -> SuiteResult:
    async with sm() as s:
        rows = (
            await s.execute(
                select(
                    LLMCall.run_kind,
                    func.count(func.distinct(LLMCall.shop_id)),
                    func.count(),
                    func.sum(LLMCall.prompt_tokens + LLMCall.completion_tokens),
                    func.sum(func.cast(LLMCall.cache_hit, type_=func.count().type)),
                ).group_by(LLMCall.run_kind)
            )
        ).all()
        per_shop = (
            await s.execute(
                select(
                    LLMCall.shop_id,
                    func.count(),
                    func.sum(LLMCall.prompt_tokens + LLMCall.completion_tokens),
                )
                .where(
                    LLMCall.shop_id.is_not(None),
                    LLMCall.run_kind == "lab",
                    LLMCall.cache_hit.is_(False),
                )
                .group_by(LLMCall.shop_id)
            )
        ).all()
        paid = (
            await s.execute(
                select(func.count()).where(
                    LLMCall.provider.not_in(["ollama", "groq", "gemini", "openrouter", "cerebras"])
                )
            )
        ).scalar_one()
    metrics: dict[str, Any] = {}
    for kind, shops, calls, tokens, _hits in rows:
        metrics[f"{kind}: calls"] = f"{calls} across {shops} shop(s), {tokens or 0} tokens"
    real_calls: list[int] = [int(c) for sid, c, _t in per_shop]
    if real_calls:
        real_calls.sort()
        metrics["model calls per Lab shop (median, uncached)"] = str(
            real_calls[len(real_calls) // 2]
        )
        metrics["max calls per Lab shop"] = str(real_calls[-1])
    metrics["paid calls"] = str(paid)
    median = real_calls[len(real_calls) // 2] if real_calls else None
    return SuiteResult(
        "E9",
        "Cost",
        "calls and tokens per shop reported; under 25 calls per real shop",
        None if median is None else median < 25,
        {k: str(v) for k, v in metrics.items()},
        notes=[
            "No real shop has run yet, so the per-shop bar is measured on Lab shops, which run the same pipeline (truth-sheet extraction, form mapping, reply classification, adjudication)."
        ],
    )


def run_async(coro: Any) -> Any:
    return asyncio.get_event_loop().run_until_complete(coro)
