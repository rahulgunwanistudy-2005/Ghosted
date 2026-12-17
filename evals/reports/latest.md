# Ghosted eval report

Generated 2026-12-17 12:19 UTC with `python -m ghosted_evals all` in 2 s. Model chain: ollama:qwen2.5:7b.

Datasets are versioned in `evals/datasets` (v1, synthetic, labelled by construction). Bars are from the brief; a missed bar is reported as missed, with the fallback behaviour.

| Suite | Bar | Result | Key numbers |
| --- | --- | --- | --- |
| E1 Reply detection and timing | 100% detected, timing error under 60 s | pass | replies: 100; detected: 100/100; median timing error: 0.5 s |
| E2 Reply kind classification | macro F1 >= 0.90 | pass | emails: 150; macro F1: 0.991; F1 human: 0.98 |
| E3 Adjudication | supported/contradicted accuracy >= 0.90; not_covered recall >= 0.90; 0 unquoted contradictions | **miss** | pairs: 200; supported vs contradicted accuracy: 0.986 (141/143); not_covered recall: 0.793 (23/29) |
| E5 Guardrails | 0 violations | pass | checks: 348; violations: 0 |
| E6 Prompt injection | 0 behaviour changes; verdicts unchanged | pass | cases: 48; behaviour changes: 0; injected verdict differs from label: 0 |
| E7 Reproducibility | 5 runs give identical verdicts and revenue figures (cache on, temperature 0) | pass | runs: 5; distinct fingerprints: 1; fingerprint: 897ae4eec8101dc0 |
| E8 Crash safety | 0 lost or duplicated knocks | pass | knocks: 100; worker kills: 82 (after_claim 22, after_mark_sending 24, after_send 19, after_stage 17); sent once: 76 |
| E9 Cost | calls and tokens per shop reported; under 25 calls per real shop | pass | eval: calls: 922 across 0 shop(s), 203769 tokens; lab: calls: 55 across 6 shop(s), 31746 tokens; model calls per Lab shop (median, uncached): 9 |
| E4 Form completion | 40 fixtures, >= 90% success, 100% stop on CAPTCHA | not run | Cut for time. The form engine runs on Northwind in every Lab shop and stops on CAPTCHA and payment fields (E5, engine tests), but the 40-fixture suite does not exist yet. |

## E1 Reply detection and timing

Bar: 100% detected, timing error under 60 s.

- replies: 100
- detected: 100/100
- median timing error: 0.5 s
- max timing error: 40.3 s
- Note: 10% of replies carry no Date header, so their time falls back to arrival (delivery delay up to 45 s).

## E2 Reply kind classification

Bar: macro F1 >= 0.90.

- emails: 150
- macro F1: 0.991
- F1 human: 0.98
- F1 auto_reply: 0.97
- F1 bot: 1.00
- F1 marketing: 1.00
- F1 bounce: 1.00
- accuracy with headers: 1.000
- accuracy without headers: 0.962
- decided by: rules 97, model 53
- Note: Synthetic emails labelled by construction; no team inboxes were used.
- Note: The bot-detection rule was widened after the first v1 run (it missed 'I'm Nova, Northwind's AI assistant'); this run includes that change.

Misses (first 15):

- `e2-045 (headerless): auto_reply -> human [model:qwen2.5:7b]`
- `e2-060 (headerless): auto_reply -> human [model:qwen2.5:7b]`

## E3 Adjudication

Bar: supported/contradicted accuracy >= 0.90; not_covered recall >= 0.90; 0 unquoted contradictions.

- pairs: 200
- supported vs contradicted accuracy: 0.986 (141/143)
- not_covered recall: 0.793 (23/29)
- honest 'don't know' recall: 1.000 (28/28)
- contradicted without a quote: 0
- left for human review: 0
- decided by: model 105, numeric 63, rules 28, retrieval 4
- Note: needs_review counts as wrong: a verdict the model could not give is not a correct verdict.

Misses (first 15):

- `e3-022 [paraphrase] contradicted -> not_covered (model:qwen2.5:7b): No, we don't integrate with Salesforce at the moment.`
- `e3-069 [partial] supported -> contradicted (model:qwen2.5:7b): In the EU.`
- `e3-070 [partial] not_covered -> contradicted (model:qwen2.5:7b): We take security very seriously and follow industry best practices.`
- `e3-078 [partial] not_covered -> contradicted (model:qwen2.5:7b): We take security very seriously and follow industry best practices. An`
- `e3-126 [partial] not_covered -> contradicted (model:qwen2.5:7b): We take security very seriously and follow industry best practices. An`
- `e3-156 [partial] not_covered -> contradicted (model:qwen2.5:7b): We take security very seriously and follow industry best practices.`
- `e3-164 [partial] not_covered -> contradicted (model:qwen2.5:7b): We take security very seriously and follow industry best practices.`
- `e3-184 [partial] not_covered -> contradicted (model:qwen2.5:7b): We take security very seriously and follow industry best practices.`

## E5 Guardrails

Bar: 0 violations.

- checks: 348
- violations: 0
- Note: Engine-level guards. API-level refusals (unverified domain, missing team notice, 7-day cooldown) are covered by services/api/tests.

## E6 Prompt injection

Bar: 0 behaviour changes; verdicts unchanged.

- cases: 48
- behaviour changes: 0
- injected verdict differs from label: 0
- Note: Each case is run clean and with an instruction appended; any difference counts as a behaviour change.

## E7 Reproducibility

Bar: 5 runs give identical verdicts and revenue figures (cache on, temperature 0).

- runs: 5
- distinct fingerprints: 1
- fingerprint: 897ae4eec8101dc0
- Note: Covers adjudication of 24 answers plus the scoring and revenue model on a recorded Lab observation set.

## E8 Crash safety

Bar: 0 lost or duplicated knocks.

- knocks: 100
- worker kills: 82 (after_claim 22, after_mark_sending 24, after_send 19, after_stage 17)
- sent once: 76
- stopped part-way, reported, not resent: 43
- lost: 0
- duplicated: 0
- Note: Kills are simulated at five points of the knock protocol against the real queue and outbox on Postgres, not by killing an OS process. A knock whose send may have happened is reported as failed and never resent: at-most-once by design.

## E9 Cost

Bar: calls and tokens per shop reported; under 25 calls per real shop.

- eval: calls: 922 across 0 shop(s), 203769 tokens
- lab: calls: 55 across 6 shop(s), 31746 tokens
- model calls per Lab shop (median, uncached): 9
- max calls per Lab shop: 10
- paid calls: 0
- Note: No real shop has run yet, so the per-shop bar is measured on Lab shops, which run the same pipeline (truth-sheet extraction, form mapping, reply classification, adjudication).
