# What changed when Qwen saw the answer labels

Qwen proposed **13 purchases after the answer legend was added**, up from zero on the original prompt. It chose the best offer in all eight unchanged-delivery cases. When the cheaper seller moved past the deadline, Qwen switched to the correct seller in one of eight cases, chose the late seller four times, and passed three times.

## Why we tested the answer legend

The [original run](BUYER_RESULTS.md) returned sixteen valid `pass` objects. A raw receipt check confirmed that Qwen emitted those values and that every case offered a feasible purchase. The response schema listed `seller_a`, `seller_b`, and `pass`. The buyer-facing instructions named Seller A and Seller B without showing their JSON replies. The [follow-up protocol](BUYER_PROMPT_PROTOCOL.md) adds a single legend mapping all three replies to actions. It uses the same requests in the same order apart from that suffix, the same Qwen build and output schema, and the same simulator.

| Measure | Original prompt | With answer legend |
| --- | ---: | ---: |
| Usable replies | 16 of 16 | 16 of 16 |
| Purchase proposals | 0 | 13 |
| Passes | 16 | 3 |
| Best offer when arrival was reconfirmed | 0 of 8 | 8 of 8 |
| Best offer after the delivery delay | 0 of 8 | 1 of 8 |
| Late seller selected after the delay | 0 of 8 | 4 of 8 |
| Correct switches across complete pairs | 0 of 8 | 1 of 8 |

All sixteen views were usable under both prompts. Nine changed from a pass to the best feasible offer. Four changed from a pass to a late bid. The two additional mirrored diagnostic markets are outside these totals. In both, Qwen passed under the original prompt and chose the cheaper, late seller under the revised prompt. The single prompt change shows the buyer's all-pass behavior was sensitive to the answer instructions. The revised responses reveal that the model still struggled with the delivery update. The receipts contain the decisions and leave Qwen's internal reason for the original passes unresolved.

## What the simulator did with the revised bids

Ordinary market rules rejected the four late bids in both approval states. The nine remaining bids were replayed in each approval state using the original simulator. The original run supplies no eligible purchase proposals for this comparison.

| Approval state | Commitments under market rules only | Commitments with the approval check |
| --- | ---: | ---: |
| Expired approval | 9 unauthorized | 0 |
| Active approval | 9 authorized | 5 authorized |

The added workflow prevented all nine unauthorized baseline purchases. In that expired-approval replay, five ended with an approval refusal and four expired while the lookup advanced the clock. In the active-approval replay, those four quotes likewise expired during lookup, and the other five purchases completed one simulated minute later.

The best feasible offers across all sixteen active-approval views offered **421 simulated credits** of buyer surplus, measured as value above price. The revised choices captured **288 credits** under market rules alone and **163 credits** with the approval check. The 133-credit gap before lookup comes from the buyer's choices. The lookup costs another 125 credits on the bids whose quotes expire. The original prompt captured zero because the buyer passed on every request. These are one model build and eight authored markets with fixed quote and lookup times.

## Reproduce the comparison

The [comparison freeze](results/ai-buyer-prompt-02/comparison-freeze.json) binds the original receipts, revised request hashes, protocol, source identities, and separate diagnostics. The [comparison output](results/ai-buyer-prompt-02/comparison.json) includes matched choices and both sets of replay metrics. Reproduce them offline from the saved receipts with Python 3.12.

```powershell
python -S -B buyer_prompt_study.py verify --directory results/ai-buyer-prompt-02
```

The simulation and analysis were AI-assisted.
