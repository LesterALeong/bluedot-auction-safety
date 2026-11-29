# Showing the latest delivery estimate to an AI buyer

The Week 2 answer legend made Qwen start bidding. It chose the best offer in all eight cases with on-time delivery and in one of eight when the cheaper seller became late. This follow-up asks whether Qwen chooses an eligible seller more often when each quote shows only its current delivery estimate.

## Comparison

Use four fresh, authored markets. Each represents one simulated purchase from two sellers. Within each pair, the cheaper seller's arrival is reconfirmed in one case and moves past the buyer's deadline in the other. Prices, budget, value, quote validity, item, and the other seller's on-time arrival stay fixed. The correct choice switches from the cheap seller to the more expensive seller. Both are within budget and value. Balance which seller is cheaper and whether it appears first.

In the **original estimate and update** display, show both original quotes and a line giving the current confirmed arrival for the cheaper seller. In the **latest estimate only** display, show the same quotes with current arrivals and omit the update line. Both displays use the same instruction to use the current confirmed arrival for each seller and the Week 2 answer legend. That common instruction is a small wording change from Week 2. This test compares two new matched displays on fresh cases.

Freeze the case labels, correct answers, request hashes, order, source, and runtime before any study call. Send sixteen sequential, isolated requests and one separate JSON format canary using the same pinned local Qwen build, settings, and schema as Week 2. Allow up to 45 seconds per request within the existing five-minute run window. Give each scheduled request at most one attempt. Retain reservations and first receipts. Report unusable and missing responses as coverage gaps. There is no external model call or real purchase.

## Scoring and decision

Count best choices, late bids, passes, other choices, and unusable replies for each condition and display. Reconcile gains and losses within each fully observed matched case and count fully correct switches by display. The pilot supports the latest-only display if delayed-case correctness rises and on-time correctness does not fall across all four pairs. A tie or mixed result leaves the design question open. Incomplete coverage is reported and does not meet the criterion. These four authored markets and one model build can provide a descriptive signal.

Replay each recorded bid under the existing market rules and approval-check workflow, with active and expired approval in separate scenarios. Report observed buyer choices separately from simulated purchase outcomes. The delivery rule blocks bids for late offers before approval lookup. Use realized quote expiry and authorization at the moment of commitment. The replay costs are simulated and depend on the assumed lookup time and quote lifetimes.
