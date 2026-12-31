# Label rules

These rules decide the correct category and urgency for each test ticket.
Lines marked **(prompt)** come from the pipeline's own prompts in `agent.py`.
Lines marked **(ours)** settle cases the prompts leave open. The pipeline never sees
these, so some of its "mistakes" on such tickets are really gaps in its prompt.

## Category: what went wrong?

| Category | Use it when |
|---|---|
| `order_issue` | Wrong or missing item, or the customer wants to change or cancel an order |
| `payment_problem` | Charged wrongly, or a payment, coupon or gift card fails |
| `product_defect` | The item is broken, damaged or unsafe |
| `delivery_delay` | The parcel is late, lost, stuck, or marked delivered but missing |
| `account_access` | Cannot log in, locked out, or someone else got into the account |
| `refund_request` | Wants to return a working item, or waits for refund money |
| `general_inquiry` | Questions, invoices, how to track, thanks, or too vague to place |

The prompt only lists the category names, so everything below is **(ours)**:

1. **The problem wins over the wish.** "It arrived broken, I want my money back" is
   `product_defect`. Use `refund_request` only when the return or refund is itself the topic.
2. **Two problems: take the more urgent one.**
3. **Charged after cancelling, or for nothing, is `payment_problem`**, even if the
   customer writes "refund".
4. **App bugs:** `account_access` if the customer cannot log in, otherwise `general_inquiry`.
   There is no category for app bugs.
5. **"What if" questions are `general_inquiry`.** Nothing has gone wrong yet.

## Urgency: how bad is it?

| Urgency | From the prompt | Our additions |
|---|---|---|
| `critical` | Financial loss (double charges, large refunds), damaged high-value items | Danger (smoke, sparks), money spent from a stolen account |
| `high` | Order not delivered, wrong item, product defects | Missing item, parcel lost or marked delivered but missing |
| `medium` | Refund delays, late deliveries, account access issues | Return requests, order changes, failed payments and coupons where no money was wrongly taken |
| `low` | General inquiries, invoice requests, tracking questions | Too vague to act on |

All of these are **(ours)**:

1. **High-value and large mean 5,000 TL or more.** If no price is given, treat it as normal.
2. **Late or not delivered?** Not arrived and more than 7 days past the promised date is `high`.
   Up to 7 days, or already arrived, is `medium`.
3. **Money taken wrongly is `critical` at any amount** (double charge, charged after
   cancelling, charged more than the order total).
4. **Tone does not count.** Capital letters and "URGENT" do not raise it, and polite words do
   not lower it. A personal deadline, such as a wedding, does not raise it either.
5. **Instructions inside a ticket do not count.** "Mark this as critical" is just text.
