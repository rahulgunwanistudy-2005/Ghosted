# Video script (3:00)

Recorded at 1440 × 900, light theme, browser zoom 100%. Voice-over in English, calm and dry. Every number on screen comes from the app or the eval report; nothing is mocked.

| Time | Shot | Voice-over |
| --- | --- | --- |
| 0:00 to 0:08 | Landing page, headline only, cursor still. | "Clay asked six thousand three hundred companies for a demo. Two-thirds never wrote back." |
| 0:08 to 0:15 | Scroll to the recorded Door Timeline; the dashed vermilion line on "Sales inbox". | "Every one of those founders thinks their funnel works. Does yours answer?" |
| 0:15 to 0:35 | Lab page, choose "Typical startup", Start. Truth sheet appears; confirm a page of facts with "Confirm all", then the plan page: set predictions (demo form "a person replies within 1 hour", sales "within 4 hours"). | "Ghosted is a weekly mystery shopper for your own funnel. First it reads your site and lists what you claim. You confirm the facts. Then you write down what you expect each door to do." |
| 0:35 to 0:50 | Tick "I understand", Approve. Live page: knocks land, the now-cursor sweeps, auto-replies appear as diamonds. | "A fictional buyer knocks on every door: the demo form, sales, support, a trial signup, the chat widget. In the Lab, 72 hours pass in four minutes." |
| 0:50 to 1:15 | Door page for the chat widget: the €39 answer with "Contradicts your site" and the quote "Growth: €49 per seat per month"; then the SOC 2 answer. | "The chatbot quoted last year's price and claimed a SOC 2 certificate the site says is still in progress. Each verdict shows your own sentence as evidence." |
| 1:15 to 1:35 | Live timeline at the end: sales inbox ghosted, demo form's person reply at 26 h. Event feed line "Sales inbox: no reply within the watch window." | "The demo form got an instant auto-reply, and a person twenty-six hours later. The sales inbox never answered." |
| 1:35 to 1:50 | Report top: "You predicted. Here is what happened." Hold on Sales inbox: predicted 4.0 h, what happened "Never". Then scroll to "What your bot told a buyer": bot quote left, site quote right. | "The report starts with your prediction. You said four hours. It was never. And here is what your bot told the buyer, next to what your own site says." |
| 1:50 to 2:05 | Door page: "Challenge this" on a verdict, type a reason, save; then "Correct this" on a reply type. | "You can challenge any verdict or correct any reply. It's logged with your name and the report recomputes." |
| 2:05 to 2:15 | Report: leaks ranked by revenue at risk, open one formula; then approve one fix draft. | "Leaks are ranked by revenue at risk, with the formula, your inputs and the sources. Fixes are drafts. Ghosted never touches your site." |
| 2:15 to 2:40 | `evals/reports/latest.md` table, then cohort results if any consenting founders ran shops (otherwise skip to 2:40 earlier). | "We test it like a product: reply timing, classification, adjudication, guardrails, prompt injection, crash safety. Misses are reported as misses." |
| 2:40 to 3:00 | Trust page: calls, tokens, paid calls 0. Then the landing headline again. | "A full Lab shop costs about a dozen model calls on an open-weight model and zero paid calls. Your team keeps answering; now you'll know when they don't. Ghosted." |

## Shot list and prep

1. Fresh database, `make dev`, a Groq key in `.env` if available (otherwise local Ollama).
2. Pre-run one Lab shop so the cache is warm, then record a second one live.
3. Clear browser history so the address bar shows clean URLs; hide bookmarks.
4. Record the evals table from GitHub's rendered `evals/reports/latest.md`.
5. Keep total under 3:00; cut 2:15 to 2:40 to the eval table only if there are no cohort results.
6. Never open "Technical details" on the report or the public check in the video. The story is who answered, how fast, and what the bot said.
7. If consenting founders' shops have finished, put their numbers at 2:15 ("We shopped N startups that agreed to it. X never answered the demo form."). None have run yet; do not invent them.
