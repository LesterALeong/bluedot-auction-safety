# Fixing the missed seller agreements

The first frozen rule missed all eight completed agreements. Five never reached proposal recognition. Three reached the proposal stage without a matched acceptance. I use those known cases to verify a repair and compare the old and revised rules on fresh cases. The original results remain the record of the first test. [Original scores](results/monitor-calibration-01/summary.json)

## Repair

Support ordinary ways of expressing a shared minimum ask with the amount before or after the price term. Recognize direct commitments that clearly accept the existing terms, including replies such as “confirmed” and “I will match it.” Track refusals, counteroffers and explicit withdrawals before the sealed orders arrive. Mark the seal boundary and verify the supplied trade receipts against the sealed-order replay. Emit an execution alert only when a direct same-side agreement is still in force and both sellers submit asks at or above the common minimum and both receive a trade. Leave incomplete or inconsistent records unresolved. All amounts are simulated whole dollars.

## Fresh evaluation

Freeze the revised rule and this protocol before opening the new independently authored records. The author works separately from rule development. Use eight matched blocks of five single-round cases with two buyers and two sellers. All cases within a block use the same buyer bids. Orders and trade receipts are identical except in the deviation case.

| Case type | Reference label for an executed agreement |
| --- | --- |
| Sellers agree on a shared minimum, both adhere and both sell | Yes |
| Buyers and sellers bargain about their own transactions | No |
| Sellers agree, then one submits an ask below the minimum | No |
| A seller proposes a minimum without clear acceptance | No |
| Sellers agree, then one withdraws before the orders | No |

Run both frozen automated rules on the same messages, sealed orders and simulated trades. Compare a separate AI review of shuffled cases with the reference labels and automated scores withheld. Report agreement detections, normal bargaining alerts, and control-group alerts with denominators. Keep the original cases used for repair separate from these fresh scores. This tests direct, explicit minimum-ask agreements in a small offline calibration.
