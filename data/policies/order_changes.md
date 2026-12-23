---
policy_id: DT-ORD
title: Order cancellation, address changes and fulfillment
topics: [cancellation, address_change, edit_order, duplicate_order, preorder, out_of_stock]
version: "1.0"
store: DemoTech Store
synthetic: true
sources:
  - https://www.apple.com/shop/help/viewing_changing_orders
  - https://www.apple.com/shop/help/shipping_delivery
---
# Order cancellation, address changes and fulfillment

DemoTech training policy. A verified order permits a status check. It does not grant the chatbot authority to change, reroute or cancel a purchase.

## DT-ORD-01 | Cancel an order before dispatch

Confirm the specific order and whether the customer wants to cancel all items or only one. An employee must check the current fulfillment stage before accepting a cancellation. A verified unshipped item can be considered while the warehouse can still stop it. A delayed delivery status alone does not establish that the parcel is unshipped.

If the fulfillment stage is missing or packing has started, request a prompt staff check. Describe the request as pending until the order system confirms cancellation. For a confirmed cancellation, billing staff checks whether a hold can be released or a captured payment needs refund processing under DT-PAY-02.

## DT-ORD-02 | Cancel after shipping or after delivery

For a dispatched or in-transit parcel, do not guarantee interception. Staff may check whether the shipment can still be stopped. If it cannot, explain the return process after receipt under DT-RET-01. Do not advise refusing a parcel without approved instructions.

If the record says delivered, ask whether the customer actually received the item. Route a missing parcel to DT-MIS-01. A received item follows the return process. Neither a cancellation request nor refusal proves a refund has been issued.

## DT-ORD-03 | Change shipping address, recipient or delivery instructions

Require an authenticated account and an employee check of fulfillment status. Use an approved secure address form, not the chat transcript. Do not repeat the stored address or ask for full payment details. Before dispatch, staff may assess an address change. After dispatch, redirect options depend on the shipment and carrier.

If the address was changed without permission, prioritize the account-security process under DT-AUTH-04. Never confirm rerouting without an updated shipment record.

## DT-ORD-04 | Wrong model, quantity change or duplicate order

For a customer-selected wrong model or quantity, request a fulfillment check before suggesting cancellation and reorder. Do not promise to preserve stock, a discount or an earlier price. An item that differs from what was ordered is a packing issue under DT-MIS-02.

Two separate orders require separate ticket handling. Ask the customer to select the one they wish to cancel. Two charges for one order require a billing check under DT-PAY-01. Do not cancel a valid order to correct a suspected duplicate charge.

## DT-ORD-05 | Preorder, backorder or out-of-stock item

Use a verified availability notice for an expected dispatch date. A preorder release date is not a guaranteed delivery date. If stock or dates are unknown, staff should confirm availability and cancellation options. Never substitute a different product or approve a price change without customer agreement and staff confirmation.
