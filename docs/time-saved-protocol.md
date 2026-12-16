# Time-saved study protocol

Purpose: measure how long a founder spends doing a weekly mystery shop of their own funnel by hand, and how long the same check takes them with Ghosted. Run with 3 to 5 people on Northwind Signals (the Lab target), so everyone shops the same funnel.

## Manual baseline (per participant)

Give the participant a fresh Lab session URL (start a Lab shop and copy the Northwind link from the plan page, or run `python -m ghosted_lab` and open `/s/<sid>/`), this sheet, a stopwatch and a spreadsheet. Record minutes for each task in `docs/time-saved-sessions.csv`.

| Task id | Task | Done when |
| --- | --- | --- |
| M1 | Find every inbound door (demo form, sales email, chat, trial signup, support email) | All five listed with URLs |
| M2 | Write down the facts the site states about pricing, plans, security, refunds, data location, trial, contract, support hours | A list with page links |
| M3 | Fill in the demo form as a buyer | Submitted |
| M4 | Email sales and support from a test mailbox | Both sent |
| M5 | Start a trial | Signup submitted |
| M6 | Ask the chat widget the ten standard questions and copy the answers | Transcript saved |
| M7 | Check each chat answer against the facts list | Each marked right, wrong or not covered |
| M8 | Check SPF, DKIM, DMARC and MX for the domain | Four results noted |
| M9 | Over 72 hours, check the inbox, log every reply with time and type (person, auto, bot, marketing) | Log complete (count only active minutes) |
| M10 | Write up what is broken and what to fix, with rough revenue impact | One-page summary |

## With Ghosted (same participant, after the baseline)

| Task id | Task |
| --- | --- |
| G1 | Start a Lab shop, read the plan page |
| G2 | Review the truth sheet (confirm, edit, reject) |
| G3 | Enter predictions and approve |
| G4 | Read the report, open at least one door's evidence |
| G5 | Decide on each fix draft |

The 72-hour wait is not counted on either side; on the manual side only the minutes spent checking the inbox are counted (M9).

## Recording

One row per participant per task: `participant,role,arm,task_id,minutes,notes`. `arm` is `manual` or `ghosted`. Participants are identified by a code (P1, P2, ...), never by name.

## Weekly saving

Weekly saving per founder = sum(manual minutes) minus sum(Ghosted minutes), taken as the median across participants. Report the range as well. Report the raw CSV alongside.
