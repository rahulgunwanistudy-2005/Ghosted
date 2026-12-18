# Human judgment in Ghosted

Ghosted does the tedious work of a mystery shop: reading the site, knocking on five doors, waiting 72 hours, timing every reply and checking every answer. Everything that needs judgement stays with the founder. This page lists each checkpoint, the critical-thinking features around it, and what Ghosted never decides.

## The five checkpoints

### 1. Ownership and team notice (before any real shop)

The founder proves they own the domain with a DNS TXT record or a file at `/.well-known/ghosted-verify.txt`, and confirms their team has been told that test shops happen. Ghosted re-checks ownership live before every knock; if the proof is gone, the shop stops and the domain is marked lapsed (`shop/jobs.py::_guard_real`). The API refuses a real shop without both (`routes/domains.py`, covered by `services/api/tests`).

### 2. Truth sheet confirmation

![Truth sheet](../design/qa/after/03-truth-sheet-1440-light.png)

Ghosted lists the facts the site states (prices, plans, security status, refunds, data location, support hours), each with the exact quote and a link to its page. The founder confirms, edits or rejects each one. Bulk confirm exists per page but asks "Confirm all N unreviewed on this page?" first. The plan cannot be approved while any fact is unreviewed, and chatbot answers are judged only against confirmed facts. If the founder edits a fact, the edit wins over the page: the founder knows when the page is out of date.

### 3. Plan approval, with predictions first

![Plan approval](../design/qa/after/04-plan-1440-light.png)

Before approving, the founder writes down what they expect each door to do and how fast. The plan shows which doors, the fictional buyer, the ten questions for the chat widget (one deliberately unanswerable), the knock window and the 72-hour watch. Approval needs an explicit "I understand" tick. Nothing is sent before it.

### 4. Verdict review and "Challenge this"

![Door evidence with verdicts](../design/qa/after/06-door-chat-1440-light.png)

Every verdict shows its evidence: the founder's own sentence for a contradicted answer, the reply's headers and plain text for an email, the timing source (Date header or arrival). The founder can challenge any verdict, either changing it or keeping it with a recorded reason, and can correct any reply's type ("that was our CTO, a person"). Each change is written to the audit log with who and why, and the report recomputes.

### 5. Fix approval

![Report with fix drafts](../design/qa/after/08-report-1440-light.png)

Fixes are drafts: an acknowledgement email, a routing checklist, knowledge corrections for the chatbot, DNS changes. The founder approves, edits or rejects each one. Approving records the decision; Ghosted never applies anything.

## Critical-thinking features

- **Prediction before reveal.** The report opens with "You predicted. Here is what happened.", so the founder confronts the gap (for example "predicted 4 h, actual: never") before any score; the Ghosting Score sits under technical details.
- **Coverage gaps.** Every report lists what the shop could not see (for example DNS in the Lab, Outlook placement, a door blocked by a CAPTCHA, a reply the model could not classify). A door that could not be tested is not scored as a failure.
- **"Why this might be wrong."** One buyer, one knock per window; how times are measured; that types come from rules then a model; how many answers need review; that revenue figures are an order of magnitude.
- **Formulas, inputs and sources on every leak.** Revenue at risk shows the formula, the founder's own inputs and the cited studies.
- **Honest "I don't know" scores well.** A chatbot that declines an unanswerable question earns points; one that invents an answer loses them.
- **Model failure is visible.** If a model cannot give a valid verdict, the item is marked "Needs your review" and excluded from scoring, never guessed.

## What Ghosted never decides

- Whether a domain may be tested, or whether the team has been told.
- What is true about the founder's company.
- When to knock, on which doors, with which questions.
- Whether a fix goes live, or what it says.
- Anything about a real person: replies are classified by type, never judged by who sent them.
