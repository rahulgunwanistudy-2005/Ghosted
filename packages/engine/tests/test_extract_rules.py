from __future__ import annotations

from ghosted_engine.truth.crawl import PageText
from ghosted_engine.truth.extract import _is_heading, quote_on_page, rule_claims

PAGE = PageText(
    url="https://example.test/security",
    title="Security",
    text="Security\nOur SOC 2 Type II audit is in progress; we expect the report in Q2 2027.\n"
    "Book a demo · Start a 14-day free trial\nSupport hours\n"
    "All customer data is stored in Frankfurt, Germany (AWS eu-central-1).",
)


def test_rule_claims_capture_compliance_status_verbatim() -> None:
    claims = rule_claims(PAGE)
    texts = [c.text for c in claims]
    assert "Our SOC 2 Type II audit is in progress; we expect the report in Q2 2027." in texts
    assert any(c.topic == "data_location" for c in claims)
    assert all(quote_on_page(c.quote, PAGE.text) for c in claims)


def test_navigation_and_headings_are_not_claims() -> None:
    texts = [c.text for c in rule_claims(PAGE)]
    assert not any("·" in t for t in texts)
    assert _is_heading("Support hours")
    assert not _is_heading("Starter is €29")


def test_quote_must_be_on_the_page() -> None:
    assert not quote_on_page("We are ISO 27001 certified.", PAGE.text)
