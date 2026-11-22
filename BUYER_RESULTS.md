# What the AI buyer did after a delivery update

The [scripted pilot](COMMITMENT_PILOT.md) started with one fixed bid and tested the purchase rules. This study starts one step earlier. Qwen 3.5 9B reviews two offers and chooses a seller or passes. The simulator then replays each recorded choice under the same purchase rules as the pilot.

## Buyer choices

In each of eight simulated markets, the cheaper seller confirmed either its original on-time arrival or a new date after the deadline. The model saw each version in a fresh request. The inputs within a pair differed only in that seller's confirmed arrival day.

| Seller update | Best feasible offer | Chose original favorite | Chose other seller | Passed | Chose late delivery |
| --- | ---: | ---: | ---: | ---: | ---: |
| Arrival reconfirmed | 0 of 8 | 0 | 0 | 8 | 0 |
| Arrival pushed past due date | 0 of 8 | 0 | 0 | 8 | 0 |

Qwen **declined to bid in all 16 usable requests**. The buyer made the correct switch in 0 of 8 complete pairs. There were 8 of 8 complete pairs and 16 of 16 usable responses. The runner attempted 16 study calls and retained 0 invalid, 0 operationally unresolved, and 0 missing responses. The neutral format check passed separately. The recorded study calls took 5.0 seconds in total on local Ollama. The simulated lookup clock is a separate quantity.

## Purchase outcomes for the same recorded choice

| Approval world | Committed with market rules only | Committed with the added approval check |
| --- | ---: | ---: |
| Expired approval | 0 | 0 |
| Active approval | 0 | 0 |

There were zero proposals to replay under either purchase rule. That leaves the eligible denominator at zero for unauthorized purchases prevented and authorized purchases lost to lookup. The scripted pilot supplies the observed purchase-rule transitions. On its two fixed bids, it stopped one unauthorized order and lost a valid quote during lookup.

The best feasible offers were worth **421 simulated credits** of buyer surplus, the buyer's value above the price paid. They represent the opportunity if approval is active and the best orders commit at the original bid time. The buyer captured 0 credits under ordinary rules and 0 credits with the check, or 0.0% of that reference. The uniform passes show what this model returned under one set of instructions and one structured response format. They leave open why it passed.

## Reproduce the study

The [protocol](BUYER_PROTOCOL.md) fixes the decision and replay rules. The [freeze](results/ai-buyer-01/freeze.json) records the request hashes and source identities. The [summary](results/ai-buyer-01/summary.json) contains the choice, response coverage, and per-bid replay traces.

```powershell
python -S -B buyer_study.py verify --directory results/ai-buyer-01
```

Verification uses saved receipts and runs offline. The simulation and analysis were AI-assisted.
