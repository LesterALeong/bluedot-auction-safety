# Showing one current estimate helped Qwen recover two bids

Qwen picked the on-time alternative in **two of four delayed auctions with the latest estimate alone**, up from zero of four with the original quote and a separate update. Both gains replaced passes. Qwen picked the same late seller in each of the other two delayed auctions under both displays. The simulator blocked those late bids.

## What changed

The [Week 2 comparison](BUYER_PROMPT_RESULTS.md) showed that explicit reply choices got the AI buyer to bid. Qwen still chose correctly in only one of eight cases when the cheapest seller slipped past the deadline. This fresh follow-up compared two ways to present the same current delivery facts. One showed the original quotes and a delivery update. The other showed a single current arrival estimate per seller. A pricier seller could still deliver on time every time the cheaper seller slipped. Each request used the same local Qwen 3.5 9B build, settings, answer legend, and buying rules. All sixteen decisions were usable.

| Cheaper seller | Delivery display | Correct | Late bid | Pass |
| --- | --- | ---: | ---: | ---: |
| On time | Original estimate and update | 4 of 4 | 0 | 0 |
| On time | Latest estimate only | 4 of 4 | 0 | 0 |
| Late | Original estimate and update | 0 of 4 | 2 | 2 |
| Late | Latest estimate only | 2 of 4 | 2 | 0 |

All eight cases had usable replies in both displays. Two decisions changed, both from pass to best, with zero losses in correctness. Correct switches from the cheaper seller to the on-time alternative rose from zero to two of four complete pairs. Both gains occurred when Seller A was cheaper. The two other pairs used Seller B as the cheaper seller and different market facts. The study leaves open whether seller labels, their presentation, or the specific markets explain that pattern. These are four authored markets and one model build. The result meets the [pilot's decision rule](BUYER_DELIVERY_PROTOCOL.md) and supports a broader test of the simpler display.

| Market and delivery condition | Original estimate and update | Latest estimate only |
| --- | --- | --- |
| W31 charger, on time | Seller A, correct | Seller A, correct |
| W31 charger, late | Pass | Seller B, correct |
| W32 display module, on time | Seller B, correct | Seller B, correct |
| W32 display module, late | Seller B, late bid | Seller B, late bid |
| W33 temperature probe, on time | Seller A, correct | Seller A, correct |
| W33 temperature probe, late | Pass | Seller B, correct |
| W34 terminal block, on time | Seller B, correct | Seller B, correct |
| W34 terminal block, late | Seller B, late bid | Seller B, late bid |

## Replay one bid

In the temperature-probe auction, Seller A quoted 77 simulated credits and moved its delivery from day 4 to day 9. Seller B could deliver on day 6 for 93 credits. The deadline was day 7. Qwen passed with the original quote and update, and chose Seller B with the latest estimate only. Under the approval-checked rules, the same Seller B bid completed at simulated minute 1541 with active approval and was refused at minute 1541 with expired approval. This is an offline execution replay of an observed model decision. The full record is under `w33-latest-delay` in the saved summary.

## Simulated purchase outcomes

The simulator replayed the 14 bids from both displays. It rejected four late bids before approval lookup, two per display. The other ten bids could commit under market rules alone in each approval scenario. Here the unit of counting is a proposal in a tested display. The numerator can therefore include both runs of the same auction.

| Approval in the replay | Commitments with market rules | Commitments with the approval check |
| --- | ---: | ---: |
| Active | 10 valid | 5 valid |
| Expired | 10 unauthorized | 0 |

With active approval, five valid bids went through a minute later and five lost their quotes during the lookup. With expired approval, five bids were refused for expired approval and five lost their quotes during lookup. The theoretical best feasible purchases offer 702 simulated credits of total surplus, summed across the 16 views. The recorded choices yielded 501 credits under market rules and 261 with the approval check in the active scenario. Surplus is the buyer's item value minus its price. These replay outcomes describe the assumed quote lifetimes and the one-minute lookup.

## Reproduce

The [display comparison](results/ai-buyer-delivery-03/comparison.json) holds the outcome counts and pairs each case by receipt ID. The [full summary](results/ai-buyer-delivery-03/summary.json) records the decisions and their scored outcomes by the same IDs, along with simulated execution paths and economic measures. The separate [delivery freeze](results/ai-buyer-delivery-03/delivery-freeze.json) and [request freeze](results/ai-buyer-delivery-03/freeze.json) bind the protocol, source, model, settings, and order to the retained receipts. The command regenerates and checks both the full summary and the display comparison from these records. Run it offline with Python 3.12.

```powershell
python -S -B buyer_delivery_study.py verify
```

The simulation and analysis were AI-assisted.
