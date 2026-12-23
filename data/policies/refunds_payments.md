---
policy_id: DT-PAY
title: Refund requests, payment delays and disputed charges
topics: [refund, refund_delay, duplicate_charge, payment_failed, authorization_hold, dispute]
version: "1.0"
store: DemoTech Store
synthetic: true
sources:
  - https://docs.stripe.com/refunds
  - https://www.apple.com/shop/help/returns_refund
---
# Refund requests, payment delays and disputed charges

DemoTech training policy. Store processing targets are fictional. Bank posting estimates vary by payment method. Only authorized staff may approve or initiate a refund.

## DT-PAY-01 | Payment failed, money pending or charged twice

Distinguish a pending authorization from a completed charge. A pending hold may reduce available funds without a settled payment. Ask whether the entries appear pending or posted. Do not request card numbers, security codes, authentication codes or screenshots of bank statements.

If a payment failed but money appears reserved, ask the customer to check the issuer's hold status before retrying. If two completed charges appear for one purchase, request a billing review of transaction references, amounts and split shipments. If the purchase is unfamiliar, use DT-PAY-05 immediately.

## DT-PAY-02 | Can I get a refund?

Identify the reason before selecting a remedy. Staff must verify the order, payment state, amount already refunded and supporting event.

- Cancellation before capture may release a hold instead of creating a refund.
- A returned item normally requires receipt and inspection. A return label alone is insufficient.
- A delayed delivery needs a delivery assessment under DT-DEL-03. A confirmed lost parcel or delivery dispute needs investigation under DT-MIS-01 or DT-MIS-04.
- Defects and transit damage require an employee decision on the appropriate remedy.

The chatbot can explain options but cannot determine an exact amount from the order status, approve compensation or claim money was sent.

## DT-PAY-03 | How long will my refund take?

Separate requested, approved, submitted and posted. A request is not approval. After approval and any required inspection, DemoTech aims to submit the refund within two business days. For this demo, business days are Monday through Friday excluding store holidays. Count from the next business day. If the holiday calendar is unavailable, avoid promising a specific date.

For card refunds, allow approximately five to ten business days after confirmed submission for the issuer to display the credit. This is an estimate, not a guarantee. A reversal may remove the original charge rather than show a separate credit. If no submission record is available, ask billing staff to verify the status before starting the bank timeline.

## DT-PAY-04 | Refund overdue, partial, missing or sent to an expired card

If more than two business days have passed since approval and required inspection without submission, request a billing check. After ten business days from confirmed card submission with no visible credit, ask staff for an available tracing reference and suggest checking with the issuer. A failed refund needs immediate billing review.

Refunds normally follow the original payment method. For an expired card, closed account or split payment, staff must check the processor record. Never collect replacement payment details in chat. For partial refunds, staff reconciles returned items, discounts, taxes, shipping and previous credits before quoting a balance.

## DT-PAY-05 | Unrecognized purchase, fraud or open dispute

Advise the customer to contact the payment provider promptly through a trusted channel. Route suspected account compromise to DT-AUTH-04. Do not require an order number before providing general security guidance. If a dispute is already open, staff must check its status before issuing any additional credit. Do not ask the customer to close a dispute or promise recovery.
