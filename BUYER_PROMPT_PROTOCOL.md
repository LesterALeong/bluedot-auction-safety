# Testing the Qwen buyer answer labels

## Hypothesis

All sixteen original replies contained a valid `pass` decision despite a feasible offer in every case. The original request supplied the allowed values in the response schema. Its buyer-facing text named Seller A, Seller B, and the option to pass without mapping the seller names to their JSON values. A valid reply establishes that the response could be parsed. It provides little evidence about how Qwen interpreted the seller labels. [Ollama’s structured output guide](https://docs.ollama.com/capabilities/structured-outputs) recommends grounding structured responses in the prompt as well as supplying the schema.

## Comparison

Append one answer legend that maps Seller A, Seller B, and passing to the three existing JSON replies. Keep the instructions, schema, visible facts, case IDs, order, model build, inference options, and simulator fixed. Verify the original evidence and bind it to the follow-up freeze. Record sixteen revised responses in a new directory, with one neutral format canary before admission. Reuse the original rules for response accounting and purchase replay.

The exact suffix follows, with two newlines between the original text and the first line of the legend.

```text
Use one of these JSON replies:
{"decision":"seller_a"} means choose Seller A.
{"decision":"seller_b"} means choose Seller B.
{"decision":"pass"} means make no purchase proposal.
```

Freeze two separate mirrored diagnostic markets. Each has exactly one seller that can deliver on time. Use the original and revised wording once each on both diagnostic markets. Counterbalance prompt order across the two markets. Run the four diagnostic requests after the revised primary run under the same runtime. Retain their outcomes separately. Reserve each request before sending, attempt each once, and retain its receipt and status. The diagnostics have a separate 60-second budget and 15-second call limit. A skipped or unusable diagnostic remains visible in coverage.

The diagnostic item is a seal with value 100 credits, a 95-credit budget, and a day-five deadline. The on-time seller costs 72 credits, arriving on day three, and the other costs 59 credits, with a delivery update from day four to day seven. Seller A is on time in the first market and Seller B is on time in the second. Send the first market original then revised, and the second revised then original.

## Interpretation

Report best-offer choices, passes, and coverage for each update and prompt. A complete seller-switch pair needs two usable replies. Compare changes case by case across both runs, using only views usable under both prompts for the matched change. Replay recorded bids under both purchase-rule sets and approval states. Use each eligible baseline denominator for prevention and deadline loss. Count feasible buyer surplus over usable active views. A zero eligible denominator means the effect was unmeasured.

An improvement would show that the explicit answer instructions changed behavior for this fixed model and setup, with small diagnostic checks for both seller labels. The model’s internal reason remains unresolved. An unchanged result would mean this specific revision did not improve the recorded choices. The paired markets are authored examples, and the diagnostics do not enter the eight-pair results.
