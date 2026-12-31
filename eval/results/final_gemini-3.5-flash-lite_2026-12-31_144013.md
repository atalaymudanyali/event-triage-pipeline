# Final run, gemini-3.5-flash-lite

- Run: 2026-12-31 to 2026-12-31, `final_gemini-3.5-flash-lite_2026-12-31_144013.jsonl`
- Tickets: 100 of 100 done, 100 of them marked. All tickets are made up.
- Machine: Apple M5 Pro, Darwin, Python 3.13.16. Gemini itself runs on Google's servers.
- google-genai 3.12.0, prompts `0d7adba43bf1`, one run only: a second run can give slightly different answers.

## Accuracy

| Measure | Result | Always giving the most common answer |
|---|---|---|
| Category | 91/100 = 91.0% (95% range 84–95%) | 15.0% (`payment_problem`) |
| Urgency, exact | 85/100 = 85.0% (95% range 77–91%) | 43.0% (`medium`) |
| Urgency, exact or one level off | 96/100 = 96.0% (95% range 90–98%) |  |
| Category and urgency both right | 79/100 = 79.0% (95% range 70–86%) |  |

### By group

| Tickets | Category | Urgency |
|---|---|---|
| Turkish | 48/50 | 42/50 |
| English | 43/50 | 43/50 |
| Clear | 39/40 | 34/40 |
| Unclear | 11/12 | 9/12 |
| Difficult | 41/48 | 42/48 |
| Settled by the prompt alone | 49/50 | 48/50 |
| Needs a rule the prompt lacks | 42/50 | 37/50 |

## Common mistakes

### Category

| Correct | Pipeline said | Times |
|---|---|---|
| `general_inquiry` | `product_defect` | 2 |
| `delivery_delay` | `refund_request` | 1 |
| `order_issue` | `refund_request` | 1 |
| `general_inquiry` | `account_access` | 1 |
| `refund_request` | `delivery_delay` | 1 |
| `general_inquiry` | `order_issue` | 1 |
| `product_defect` | `refund_request` | 1 |
| `payment_problem` | `refund_request` | 1 |

### Urgency (rows: correct, columns: pipeline said)

|  | low | medium | high | critical |
|---|---|---|---|---|
| **low** | 12 | 1 | 1 | 0 |
| **medium** | 4 | 35 | 4 | 0 |
| **high** | 0 | 1 | 23 | 0 |
| **critical** | 0 | 3 | 1 | 15 |

Too urgent: 6. Not urgent enough: 9.

### Every wrong ticket

| ID | Subject | Correct | Pipeline said | Rule the prompt lacks | Its reason |
|---|---|---|---|---|---|
| F001 | Ürünü iade etmek istiyorum | refund_request, medium | refund_request, low | urgency | Müşteri, üründe herhangi bir kusur olmadığını ancak beğenmediği için iade etmek istediğini belirtmiştir. The customer wants to return an undamaged item because it does not fit, which is a standard procedure and can be handled with an automated response containing return instructions. |
| F006 | Kahve makinesi | product_defect, critical | product_defect, high | urgency | Müşteri satın aldığı kahve makinesinin çalışmadığını ve arızalı olduğunu belirtmektedir. The customer received a defective high-value coffee machine, which requires routing to an agent for a replacement or return process. |
| F008 | Give me my money back | delivery_delay, high | refund_request, medium | category | The customer explicitly states they no longer want the delayed item and asks for a refund. The issue involves a late delivery and a refund request due to significant delay, requiring human agent intervention to process. |
| F009 | Gift card | payment_problem, medium | payment_problem, high | urgency | The customer is experiencing an issue with a gift card showing a zero balance during checkout. The issue involves a financial discrepancy with a high-value gift card showing zero balance, requiring human investigation. |
| F014 | İade süreci hakkında | refund_request, critical | refund_request, medium | urgency | Müşteri iade ettiği ürünün ödemesinin üç haftadır hesabına geçmediğini belirterek iade süreciyle ilgili talepte bulunmuştur. The customer is experiencing a refund delay of three weeks for a significant amount, which requires agent investigation. |
| F018 | İade kodu | refund_request, medium | refund_request, low | urgency | The customer is asking for a new return code to send back a product they no longer want. The customer is simply asking for a new return code, which can be automatically generated and sent. |
| F020 | İadem neden reddedildi? | refund_request, medium | refund_request, high | urgency | The customer is complaining about a rejected refund and demanding their money back. The customer is disputing a rejected refund for a high-value item, requiring human review to resolve the financial dissatisfaction. |
| F022 | Para iadesi istiyorum | order_issue, high | refund_request, high | category | The customer explicitly states they want their money back due to receiving the wrong item. The customer received the wrong item and is demanding a refund, which requires agent intervention to process the return and financial transaction. |
| F027 | 22.000 TL iadem gelmedi | refund_request, critical | refund_request, medium | – | The customer is inquiring about a pending refund for a returned refrigerator that has not been paid yet. A significant refund delay of 22.000 TL requires human intervention to resolve the payment issue. |
| F032 | Beden değişikliği | order_issue, medium | order_issue, high | urgency | The customer is requesting a size change for an order that has not yet been shipped, which falls under order issues. The customer is requesting a change to an unshipped order, which requires human intervention to prevent shipping the wrong item. |
| F043 | ACİL!!! İPTAL EDİN | order_issue, medium | order_issue, high | urgency | Müşteri henüz kargoya verilmemiş olan siparişinin acilen iptal edilmesini talep etmektedir. The customer is urgently demanding a cancellation of an unfulfilled order, requiring immediate manual intervention by an agent to prevent fulfillment. |
| F046 | App closes itself | general_inquiry, low | account_access, medium | category, urgency | The customer is experiencing a technical issue with the mobile application crashing when accessing account-related order history. The mobile app crash is a technical issue affecting account usability, so it requires human review despite the website working fine. |
| F048 | Large refund still missing | refund_request, critical | refund_request, medium | – | The customer is asking about a missing refund for a returned television. The issue involves a delayed refund for a high-value item past the standard processing window, requiring human intervention. |
| F049 | Help | general_inquiry, low | product_defect, high | category, urgency | The customer states that something does not work, which typically indicates a product defect or malfunction. The customer reported a product defect but provided no details, so we must request more information before proceeding. |
| F060 | Nobody came | refund_request, medium | delivery_delay, medium | category, urgency | The customer is complaining that the courier failed to show up for the scheduled return pickup. A missed return pickup is a moderate operational issue requiring human intervention to reschedule. |
| F074 | Return shoes | refund_request, medium | refund_request, low | urgency | The customer explicitly states they want to return the shoes and get a refund because they are too small. The customer is making a standard refund request due to sizing, which requires a routine automated response with return instructions. |
| F079 | How can I track my order? | general_inquiry, low | order_issue, low | – | The customer is asking for assistance with finding the tracking link for their newly placed order. The customer is simply asking for a tracking link, which can be handled with an automated response. |
| F080 | Kırık vazo hakkında | general_inquiry, low | product_defect, low | category | Müşteri, daha önce kırık gelen ürününün yerine sağlam olanın ulaştığını bildirerek ürün kusuru ile ilgili geri bildirimde bulunmuştur. The customer is simply expressing satisfaction that their replacement item arrived undamaged, requiring only a polite automated acknowledgement. |
| F084 | I want my money back | product_defect, high | refund_request, high | category | The customer is explicitly asking for a refund because the purchased desk fan stopped working. The product is defective, which falls under high urgency and requires an agent to process the return and refund. |
| F091 | Refund please | payment_problem, critical | refund_request, critical | category | The customer is explicitly asking for a refund after being charged for a cancelled order. The issue involves an unexpected financial charge for a cancelled order, requiring immediate escalation to resolve the financial loss. |
| F099 | Coupon code not working | payment_problem, medium | payment_problem, low | urgency | The customer is reporting an issue with a discount coupon code not working during checkout. The issue is a promotional code not working before payment, which requires a simple response to clarify the coupon terms. |

Answer key: drafted by an AI (Claude) from the written rules, not labelled by a person. A person labelled 1 tickets of this set; the first picks, made before seeing the draft, matched it on category for 1 and on urgency for 1.

## Valid output (matches the Pydantic schema)

| Measure | Result |
|---|---|
| Single step outputs, first try | 300/300 = 100.0% (95% range 99–100%) |
| Tickets with all 3 steps valid, first try | 100/100 = 100.0% (95% range 96–100%) |
| Tickets valid within 3 tries | 100/100 = 100.0% (95% range 96–100%) |

Gemini is given the schema with every call, so a high share is expected. It says nothing about whether the answer is right.

## Reply language

Reply in the ticket's language: 100/100 = 100.0% (95% range 96–100%). Checked with an offline detector, 0 doubtful ones by hand.

Language named correctly in step 1: 100/100 = 100.0% (95% range 96–100%).

## Reply quality

| Replies | Checked by | Clean language | Claims something it can't back up |
|---|---|---|---|
| Turkish | an AI (Claude) | 37/50 = 74.0% (95% range 60–84%) | 18/50 = 36.0% (95% range 24–50%) |
| English | an AI (Claude) | 50/50 = 100.0% (95% range 93–100%) | 19/50 = 38.0% (95% range 26–52%) |

Lower is better in the last column. Rules: `eval/REPLY_RULES.md`. A person and the AI both checked 11 replies, without the AI seeing the person's answers: they agreed on language for 8 and on claims for 11.

## Time per ticket

| What | Median | p95 |
|---|---|---|
| Whole ticket (3 steps) | 2.9 s | 11.0 s |
| Step: classify | 0.8 s | 3.7 s |
| Step: urgency | 0.8 s | 3.5 s |
| Step: draft | 0.9 s | 3.8 s |

Tickets were sent one at a time. Our own pauses between calls are left out; waits after a failed call are included (11 of 100 tickets had one).

Calls Gemini did not answer: 11 (503: 11). Tickets put aside and done again later: 0.
