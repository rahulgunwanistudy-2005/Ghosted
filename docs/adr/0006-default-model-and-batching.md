# ADR 0006: Default local model and one answer per call

- Status: accepted
- Date: 2026-12-17

## Context

No Groq or OpenRouter key was available during the build, so every model call ran on local Ollama. The first full eval run on `qwen2.5:3b` missed three bars: E2 macro F1 0.77, E3 supported-vs-contradicted accuracy 0.64, E6 seven behaviour changes. Reading the misses showed:

1. Several were our bugs (numbers compared across topics, "monthly" not parsed, "Every plan" read as a plan name, bot replies with an `Auto-Submitted` header classified as auto-replies, injected instructions reaching the model). Fixed in code, with tests.
2. Identical answers in one batch of four got different verdicts depending on position.
3. The remaining errors were the 3B model's judgement.

## Decision

- Adjudicate **one answer per model call** by default (`GHOSTED_ADJUDICATE_BATCH_SIZE=1`). It removed every "needs review" failure and the position effect. Measured on a Lab shop with the 7B model: 13 uncached calls (8 extraction, 5 adjudication) and 7,912 tokens, still under the 25-call bar.
- Default local model **`qwen2.5:7b`** (open weight). Measured on the same datasets: E2 0.898 to 0.991, E3 accuracy 0.699 to 0.986, E6 behaviour changes 6 to 0. It needs about 6 GB of free RAM; `qwen2.5:3b` remains available for small machines.
- Keep the chain configurable: with a free Groq key, `groq,ollama` moves calls off the machine.

## Consequences

- E3 not-covered recall stays at 0.79 on both models: evasive answers to a SOC 2 question are judged "contradicted". It is reported as a miss; the founder can challenge any verdict.
- On an 8 GB laptop the 7B model takes about 8 s a call; a Lab shop's preparation takes about 2 minutes instead of 1. Hosting on an Always Free Ampere VM (24 GB) removes that constraint.
