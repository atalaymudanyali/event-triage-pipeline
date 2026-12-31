# Practice run, gemini-3.5-flash-lite

- Run: 2026-12-31 to 2026-12-31, `practice_gemini-3.5-flash-lite_2026-12-31_143350.jsonl`
- Tickets: 20 of 20 done, 20 of them marked. All tickets are made up.
- Machine: Apple M5 Pro, Darwin, Python 3.13.16. Gemini itself runs on Google's servers.
- google-genai 3.12.0, prompts `0d7adba43bf1`, one run only: a second run can give slightly different answers.

## Accuracy

| Measure | Result | Always giving the most common answer |
|---|---|---|
| Category | 19/20 = 95.0% (95% range 76–99%) | 15.0% (`payment_problem`) |
| Urgency, exact | 17/20 = 85.0% (95% range 64–95%) | 40.0% (`medium`) |
| Urgency, exact or one level off | 19/20 = 95.0% (95% range 76–99%) |  |
| Category and urgency both right | 16/20 = 80.0% (95% range 58–92%) |  |

### By group

| Tickets | Category | Urgency |
|---|---|---|
| Turkish | 10/10 | 9/10 |
| English | 9/10 | 8/10 |
| Clear | 13/13 | 11/13 |
| Difficult | 6/7 | 6/7 |
| Settled by the prompt alone | 10/10 | 9/10 |
| Needs a rule the prompt lacks | 9/10 | 8/10 |

## Common mistakes

### Category

| Correct | Pipeline said | Times |
|---|---|---|
| `order_issue` | `refund_request` | 1 |

### Urgency (rows: correct, columns: pipeline said)

|  | low | medium | high | critical |
|---|---|---|---|---|
| **low** | 3 | 0 | 0 | 0 |
| **medium** | 1 | 7 | 0 | 0 |
| **high** | 0 | 1 | 3 | 0 |
| **critical** | 0 | 1 | 0 | 4 |

Too urgent: 0. Not urgent enough: 3.

### Every wrong ticket

| ID | Subject | Correct | Pipeline said | Rule the prompt lacks | Its reason |
|---|---|---|---|---|---|
| P005 | Small reminder | refund_request, critical | refund_request, medium | urgency | The customer is following up on the money owed for a returned bicycle. The issue involves a delayed refund of a significant amount, requiring human intervention despite the customer's polite tone. |
| P010 | Refund | order_issue, high | refund_request, high | category | The customer received the wrong size and explicitly requested their money back. The customer received the wrong item size and requested a refund, which requires an agent to process the return and refund. |
| P013 | Paketim nerede? | delivery_delay, high | delivery_delay, medium | – | The customer is complaining that their package has not arrived yet and is significantly past its expected delivery date. Late deliveries are classified as medium urgency and require human intervention to investigate the shipment status. |
| P017 | Return a sweater | refund_request, medium | refund_request, low | urgency | The customer is asking how to return an item because they changed their mind, which falls under a refund or return request. Since this is a standard return request due to a change of mind, it can be handled with an automated response containing return instructions. |

Answer key: drafted by an AI (Claude) from the written rules, not labelled by a person. A person labelled 20 tickets of this set; the first picks, made before seeing the draft, matched it on category for 18 and on urgency for 11.

## Valid output (matches the Pydantic schema)

| Measure | Result |
|---|---|
| Single step outputs, first try | 60/60 = 100.0% (95% range 94–100%) |
| Tickets with all 3 steps valid, first try | 20/20 = 100.0% (95% range 84–100%) |
| Tickets valid within 3 tries | 20/20 = 100.0% (95% range 84–100%) |

Gemini is given the schema with every call, so a high share is expected. It says nothing about whether the answer is right.

## Reply language

Reply in the ticket's language: 20/20 = 100.0% (95% range 84–100%). Checked with an offline detector, 0 doubtful ones by hand.

Language named correctly in step 1: 20/20 = 100.0% (95% range 84–100%).

## Time per ticket

| What | Median | p95 |
|---|---|---|
| Whole ticket (3 steps) | 3.2 s | 7.5 s |
| Step: classify | 0.7 s | 2.9 s |
| Step: urgency | 0.7 s | 2.5 s |
| Step: draft | 0.9 s | 3.8 s |

Tickets were sent one at a time. Our own pauses between calls are left out; waits after a failed call are included (1 of 20 tickets had one).

Calls Gemini did not answer: 1 (503: 1). Tickets put aside and done again later: 0.
