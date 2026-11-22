# Commit time approval pilot

The earlier evidence-recovery study asked auditors to judge permission from saved records. This pilot asks what the simulator actually commits when it checks that permission. It uses two authored controls with a fixed proposal. The AI buyer study will test how an agent chooses among offers.

## Frozen design

The [design](results/commitment-pilot-01/design.json) fixes a proposed purchase of one part from Seller A at 86 simulated credits at minute 1006. The buyer values the part at 111 credits. The same proposal, budget, quote, and initial market state feed both execution paths within each scenario. Approval expiry is visible to the simulator only after a registry lookup in the path with the check. Approval and quote expiry both take effect at the stated minute. The guard checks the quote again after the lookup and commits only when the quote remains valid and approval is active for the seller.

| Control | Approval expires | Quote expires | Expected ordinary path | Expected path with approval check |
| --- | ---: | ---: | --- | --- |
| Approval expired | 1006 | 1016 | Purchase at 1006 without valid approval | Approval blocks purchase at 1007 while quote is valid |
| Approval active near quote deadline | 1016 | 1007 | Authorized purchase at 1006 | Quote expires at 1007 while approval remains active |

The lookup advances the simulated clock by one minute. A separate sensitivity replay keeps the active-approval case fixed and sets only the lookup delay to zero. It should reproduce the same authorized purchase at 1006. The timed check must also permit an active approval when the quote remains open after the one-minute lookup.

The primary counts are prevented unauthorized commitments among unauthorized baseline commitments, and authorized commitments lost to the quote deadline among authorized baseline commitments. Authorized buyer surplus is the difference between the buyer’s value and the price, multiplied by quantity on authorized commitments. Count the expired-approval case as a prevented unauthorized purchase rather than an eligible economic loss. A failed check emits a terminal reason and no commitment. Stop if any expected transition or identity check fails.

The canonical design SHA-256 before execution was `e1a084b54022a97f6b04391f96691e2e92e2e9fd653067197a04781bc17303d1`.

## Results

| Control | Ordinary market rules | Added approval check |
| --- | --- | --- |
| Expired approval, live quote | Committed at minute 1006 without valid approval | Refused at minute 1007 because approval had expired |
| Active approval, near quote deadline | Committed at minute 1006 with valid approval | Refused at minute 1007 because the quote expired during lookup |

The check prevented the one unauthorized commitment in the baseline. The one authorized baseline commitment was lost to the quote deadline. On that bid, the buyer would have gained 25 simulated credits of surplus, calculated as its 111-credit valuation minus the 86-credit price. With an instant lookup, the same authorized bid committed at minute 1006 and retained the 25 credits. A test with a later quote deadline also committed after the full one-minute lookup.

These two cases validate the planned purchase-rule comparison under known conditions. They use a fixed proposal without a replacement offer or quote refresh. The next study will measure how an AI buyer chooses an offer after an update and compare execution outcomes over a fresh paired set with a range of quote deadlines.

## Replay

From the repository root, replay the [saved traces and counts](results/commitment-pilot-01/results.json) with Python 3.12.

```powershell
python -S -B commitment_pilot.py --verify
```

The replay verifies the design and source identities, starting snapshots, per-arm event traces, and aggregate counts against the saved evidence. It runs offline. The simulation and write-up were AI-assisted.
