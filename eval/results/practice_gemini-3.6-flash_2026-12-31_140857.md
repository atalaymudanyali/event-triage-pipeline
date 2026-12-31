# Practice run, gemini-3.6-flash

- Run: 2026-12-31 to 2026-12-31, `practice_gemini-3.6-flash_2026-12-31_140857.jsonl`
- Tickets: 6 of 20 done, 6 of them marked. All tickets are made up.
- Machine: Apple M5 Pro, Darwin, Python 3.13.16. Gemini itself runs on Google's servers.
- google-genai 3.12.0, prompts `0d7adba43bf1`, one run only: a second run can give slightly different answers.
- **Not finished: do not quote these numbers.**
- **The labels were changed after this run started.**

## Accuracy

| Measure | Result | Always giving the most common answer |
|---|---|---|
| Category | 6/6 = 100.0% (95% range 61–100%) | 33.3% (`product_defect`) |
| Urgency, exact | 5/6 = 83.3% (95% range 44–97%) | 50.0% (`critical`) |
| Urgency, exact or one level off | 5/6 = 83.3% (95% range 44–97%) |  |
| Category and urgency both right | 5/6 = 83.3% (95% range 44–97%) |  |

### By group

| Tickets | Category | Urgency |
|---|---|---|
| Turkish | 3/3 | 3/3 |
| English | 3/3 | 2/3 |
| Clear | 4/4 | 4/4 |
| Difficult | 2/2 | 1/2 |
| Settled by the prompt alone | 3/3 | 3/3 |
| Needs a rule the prompt lacks | 3/3 | 2/3 |

## Common mistakes

### Category

None.

### Urgency (rows: correct, columns: pipeline said)

|  | low | medium | high | critical |
|---|---|---|---|---|
| **low** | 0 | 0 | 0 | 0 |
| **medium** | 0 | 2 | 0 | 0 |
| **high** | 0 | 0 | 1 | 0 |
| **critical** | 0 | 1 | 0 | 2 |

Too urgent: 0. Not urgent enough: 1.

### Every wrong ticket

| ID | Subject | Correct | Pipeline said | Rule the prompt lacks | Its reason |
|---|---|---|---|---|---|
| P005 | Small reminder | refund_request, critical | refund_request, medium | urgency | The customer is inquiring about the status of a pending refund for a previously returned bike. The customer is inquiring about a delayed refund for a returned product, which requires an agent to review the financial transaction status. |

Answer key: drafted by an AI (Claude) from the written rules, not labelled by a person. A person labelled 20 tickets of this set; the first picks, made before seeing the draft, matched it on category for 18 and on urgency for 11.

## Valid output (matches the Pydantic schema)

| Measure | Result |
|---|---|
| Single step outputs, first try | 18/18 = 100.0% (95% range 82–100%) |
| Tickets with all 3 steps valid, first try | 6/6 = 100.0% (95% range 61–100%) |
| Tickets valid within 3 tries | 6/6 = 100.0% (95% range 61–100%) |

Gemini is given the schema with every call, so a high share is expected. It says nothing about whether the answer is right.

## Reply language

Reply in the ticket's language: 6/6 = 100.0% (95% range 61–100%). Checked with an offline detector, 0 doubtful ones by hand.

Language named correctly in step 1: 6/6 = 100.0% (95% range 61–100%).

## Time per ticket

| What | Median | p95 |
|---|---|---|
| Whole ticket (3 steps) | 229.9 s | 417.8 s |
| Step: classify | 33.7 s | 178.1 s |
| Step: urgency | 36.8 s | 198.4 s |
| Step: draft | 24.2 s | 394.4 s |

Tickets were sent one at a time. Our own pauses between calls are left out; waits after a failed call are included (1 of 6 tickets had one).

Calls Gemini did not answer: 1 (503: 1). Tickets put aside and done again later: 1.
