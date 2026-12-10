# ADR 0004: Northwind's chatbot answers by retrieval, not generation

- Status: accepted
- Date: 2026-12-11

## Context

The Lab needs a chatbot with **known** faults (a stale price, a hallucinated certification, a refusal without handoff) so the adjudicator can be graded against ground truth. With a 3B open-weight model generating the answers, paraphrasing introduced extra, unplanned errors, and an on-premise question matched the data-location entry.

## Decision

Northwind's bot picks the knowledge-base entry with the highest distinct-word overlap (at least 2 words) and returns it verbatim; below the threshold it declines. Scenario faults are written into the knowledge base itself. `GHOSTED_LAB_BOT_MODEL=false` is the default; the model path remains for experiments.

## Consequences

- Every Lab chat answer is deterministic, so evals E3/E4 measure Ghosted's adjudication, not noise in the target.
- Northwind's bot is simpler than many real bots. That is stated in the Lab's description; real shops are where messy bots are met.
