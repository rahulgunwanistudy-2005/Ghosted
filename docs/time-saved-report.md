# Time-saved report

## Status

**The participant study has not been run yet.** The protocol is in [`time-saved-protocol.md`](time-saved-protocol.md) and results go into [`time-saved-sessions.csv`](time-saved-sessions.csv) (currently header only). No founder timing in this document is invented; until the sessions are run, the only numbers below are measured system timings.

## What Ghosted takes off the founder

A weekly mystery shop of five doors means: finding the doors, listing the site's facts, filling a form, sending two emails, starting a trial, asking a chatbot ten questions and checking each answer, checking four DNS records, then watching an inbox for three days and logging every reply with its time and type, and finally writing up what is broken. With Ghosted the founder's part is the five checkpoints: confirm facts, predict and approve, read the report, decide on fixes.

## Measured system timings (Lab run on 17 Dec 2026, typical scenario, local 3B model)

| Stage | Wall time |
| --- | --- |
| Read 7 pages, detect 5 doors, list 20 facts | 56 s |
| Knock on all 5 doors (form, two emails, signup, 10 chat questions) | 26 s |
| Watch window (72 simulated hours at 1080×) | 3 min 34 s |
| Check 10 chat answers, score, rank leaks, draft 7 fixes | 19 s |
| Total, shop created to report | 6 min 17 s |
| Model calls for the whole shop | 9 calls, 6,177 tokens, 0 paid |
| Replies collected, timed and classified | 7 messages |

In a real shop the watch window is a real 72 hours, run unattended by the worker.

## Founder minutes with Ghosted (to be measured)

Tasks G1 to G5 in the protocol. In the Lab walkthrough recorded in the audit log, the truth sheet review and plan approval took 2 minutes of clicking for 20 facts; that was a developer, not a founder, so it is not used as a result.

## What Rahul needs to do

Run the protocol with 3 to 5 people (one hour each for the manual arm, excluding the wait), fill in the CSV, and replace the status section above with the median and range.
