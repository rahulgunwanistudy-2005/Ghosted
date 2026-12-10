# ADR 0005: Lab shops need no sign-in; transport is fixed by path

- Status: accepted
- Date: 2026-12-11

## Decisions

1. **Lab shops are open.** Anyone can start one without an account; it is reachable by its random UUID. Lab data is fictional (Northwind Signals, persona Maya at Fernhollow Analytics), so the only cost of a leaked link is someone seeing a fictional report. Per-IP limits (10 Lab shops/hour) and a 200-session cap on Northwind bound abuse. Real shops require sign-in and are visible only to the owning organisation.
2. **Inbound transport is chosen by URL, not by header.** `/api/inbound/lab` is the only path whose `X-Ghosted-Placement` (inbox or spam) is believed. The Cloudflare path never claims placement; without a Gmail seed inbox, placement is reported as unknown, not as inbox.
3. **The Lab crawler stays on Northwind's host.** The fictional `northwind-signals.example` appears only in addresses, which are accepted as the Lab's email domain. DNS email checks are skipped in the Lab and the report says so.
