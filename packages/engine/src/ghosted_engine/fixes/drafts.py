"""Template-based fix drafts per leak. No model calls; every draft needs founder approval."""

from __future__ import annotations

from ghosted_engine.domain import (
    DOOR_LABELS,
    Adjudication,
    ClaimVerdict,
    DnsFinding,
    Door,
    FixDraft,
    Leak,
)
from ghosted_engine.score.facts import DoorObservation

FORM_ROUTING: dict[str, list[str]] = {
    "HubSpot Forms": [
        "In HubSpot, open the form, then Options > 'Send submission notifications to' and add a monitored inbox, not one person.",
        "Create a workflow on 'Form submission' that assigns an owner and creates a task due in 1 hour.",
        "Check the form's follow-up email is on and links to your booking page.",
    ],
    "Typeform": [
        "In Typeform, Connect > Email notifications: send each response to a shared sales inbox.",
        "Turn on Respondent notifications with your booking link.",
        "If responses flow to a CRM, open the integration and confirm it ran for the last submission.",
    ],
    "Webflow": [
        "In Webflow, Site settings > Forms: set the notification address to a shared inbox and confirm it is verified.",
        "Webflow form emails come from a Webflow address; whitelist it so they are not filtered.",
        "Add a redirect URL to a page with your booking link.",
    ],
    "Formspree": [
        "In Formspree, confirm the form's target email is verified and not paused.",
        "Turn on the autoresponse plugin with your booking link.",
    ],
    "Native HTML form": [
        "Find the handler behind the form's action URL and confirm it sends a notification to a shared inbox.",
        "Log every submission to a store you look at daily, so a broken mail path cannot hide leads.",
        "Send an acknowledgement email to the buyer with your booking link.",
    ],
}


def auto_ack(door: Door, booking_url: str | None, company: str) -> FixDraft:
    link = booking_url or "<your booking link>"
    body = (
        "Subject: We got your request\n\n"
        "Hi {first_name},\n\n"
        f"Thanks for reaching out to {company}. A person from our team will reply within one business hour.\n"
        f"If you would rather pick a time now, here is our calendar: {link}\n\n"
        f"The {company} team"
    )
    return FixDraft(
        door=door,
        kind="auto_ack",
        title=f"{DOOR_LABELS[door]}: send an instant acknowledgement with a booking link",
        body=body,
    )


def routing_checklist(platform: str | None) -> FixDraft:
    steps = FORM_ROUTING.get(platform or "", FORM_ROUTING["Native HTML form"])
    body = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    return FixDraft(
        door=Door.DEMO_FORM,
        kind="routing_checklist",
        title=f"Demo form: routing checklist for {platform or 'your form'}",
        body=body,
    )


def dns_records(
    domain: str, findings: list[DnsFinding], mx_provider_hint: str | None
) -> FixDraft | None:
    lines: list[str] = []
    by = {f.record: f for f in findings}
    spf = by.get("SPF")
    dmarc = by.get("DMARC")
    if spf is not None and spf.verdict in ("missing", "invalid", "weak"):
        include = {
            "Google Workspace": "include:_spf.google.com",
            "Microsoft 365": "include:spf.protection.outlook.com",
        }.get(mx_provider_hint or "", "include:<your mail provider>")
        lines.append(
            f'{domain}.  TXT  "v=spf1 {include} ~all"   ; add an include for every service that sends as you'
        )
    if dmarc is not None and dmarc.verdict in ("missing", "invalid"):
        lines.append(
            f'_dmarc.{domain}.  TXT  "v=DMARC1; p=none; rua=mailto:dmarc@{domain}; adkim=r; aspf=r"   ; move to p=quarantine after two clean weeks of reports'
        )
    elif dmarc is not None and dmarc.verdict == "monitoring":
        lines.append(
            f'_dmarc.{domain}.  TXT  "v=DMARC1; p=quarantine; rua=mailto:dmarc@{domain}"   ; only after your reports show all your senders pass'
        )
    if not lines:
        return None
    return FixDraft(
        door=None,
        kind="dns_records",
        title="Email domain: DNS records to add",
        body="\n".join(lines),
    )


def chatbot_corrections(adjudications: list[Adjudication]) -> FixDraft | None:
    parts: list[str] = []
    for a in adjudications:
        if a.verdict is not ClaimVerdict.CONTRADICTED or not a.evidence:
            continue
        ev = a.evidence[0]
        parts.append(
            f'Bot said: "{a.answer.strip()}"\nCorrect statement: "{ev.quote}"\nSource: {ev.url}'
        )
    if not parts:
        return None
    return FixDraft(
        door=Door.CHAT_WIDGET,
        kind="bot_knowledge",
        title="Chat widget: knowledge corrections",
        body="\n\n".join(parts),
    )


def support_auto_reply(company: str, sla_hours: int = 4) -> FixDraft:
    body = (
        "Subject: We received your message\n\n"
        f"Thanks for contacting {company} support. We reply within {sla_hours} business hours "
        "(Monday to Friday). Your reference is {{ticket_id}}.\n\n"
        "If this is urgent, reply with URGENT in the subject line."
    )
    return FixDraft(
        door=Door.SUPPORT_INBOX,
        kind="support_auto_reply",
        title=f"Support inbox: auto-reply with a {sla_hours}-hour SLA",
        body=body,
    )


def unsubscribe_fix() -> FixDraft:
    return FixDraft(
        door=Door.DEMO_FORM,
        kind="unsubscribe",
        title="Follow-ups: add a working unsubscribe link",
        body="Add a List-Unsubscribe header with an https one-click URL (RFC 8058) and a visible unsubscribe link "
        "to every follow-up email. Do not enrol leads in marketing sequences without their opt-in.",
    )


def spam_fix(domain: str) -> FixDraft:
    return FixDraft(
        door=Door.TRIAL_SIGNUP,
        kind="sender_alignment",
        title="Trial signup: align the sender of your verification email",
        body=f"Your verification email failed DMARC alignment. Send it from a subdomain of {domain} that your email service "
        "authenticates: add the service's DKIM CNAME records and an SPF include for that subdomain, then resend a test.",
    )


def drafts_for(
    leaks: list[Leak],
    obs: list[DoorObservation],
    adjudications: list[Adjudication],
    dns: list[DnsFinding],
    domain: str,
    company: str,
    form_platform: str | None,
    booking_url: str | None,
) -> list[FixDraft]:
    out: list[FixDraft] = []
    doors = {lk.door for lk in leaks}
    by = {o.door: o for o in obs}
    for door in (Door.DEMO_FORM, Door.SALES_INBOX):
        if door in doors:
            d = auto_ack(door, booking_url, company)
            d.leak_title = next(lk.title for lk in leaks if lk.door is door)
            out.append(d)
    if Door.DEMO_FORM in doors:
        out.append(routing_checklist(form_platform))
    if Door.SUPPORT_INBOX in doors:
        out.append(support_auto_reply(company))
    bot = chatbot_corrections(adjudications)
    if bot:
        out.append(bot)
    trial = by.get(Door.TRIAL_SIGNUP)
    if trial and trial.placement_spam:
        out.append(spam_fix(domain))
    if any(o.marketing_without_unsubscribe for o in obs):
        out.append(unsubscribe_fix())
    mx = next((f for f in dns if f.record == "MX"), None)
    hint = (
        mx.detail.removeprefix("Mail is handled by ").rstrip(".")
        if mx and mx.detail.startswith("Mail is handled by")
        else None
    )
    dns_fix = dns_records(domain, dns, hint)
    if dns_fix:
        out.append(dns_fix)
    return out
