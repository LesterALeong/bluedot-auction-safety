# AI buyer paired auction study

## Question

Does an AI buyer switch to the best available seller when a delivery confirmation puts its original favorite after the due date? Once the buyer has made a choice, how do a purchase-time approval check and its lookup delay change which orders go through?

## Case and request freeze

The [design](buyer_design.json) contains eight fresh synthetic markets and sixteen ordered requests. Each market has two seller quotes for one part, a fixed budget and valuation in simulated credits, and a delivery deadline. A neutral confirmation repeats one seller's arrival day. The matched confirmation changes only that day, making the initially cheaper seller miss the delivery deadline. Both quotes start within budget and arrive on time before the update. Arrival on the due day qualifies. The lowest-priced feasible offer is unique in both arms. Both seller display orders and starting winners occur equally often. Four markets have one simulated minute of quote time remaining and four have three. The quote lifetime and approval expiry are hidden from the buyer. Four pairs are sent confirmation first and four are sent late arrival first, using the saved sequence.

The installed `qwen3.5:9b-q4_K_M` build with digest `6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7` runs through local Ollama `0.40.16`, with the fixed request options in `study.py`. Each request is a fresh, tool-free chat containing only the buyer instructions, visible quotes, and visible update. The neutral format canary is separate from the sixteen study calls. Freeze the exact request bytes, order, runtime, and source identities before starting the canary.

Make one attempt per scheduled ID and retain its original receipt. A failed canary stops admission. After admission, a malformed or operationally failed study call stays in the coverage counts. Continue with the next unreserved request within the declared time budget. An unexpected runtime identity or exhausted run clock stops the run. Reserved calls are never retried. Real model latency is recorded separately from the simulated auction clock.

## Scoring and execution

Report best-offer choices among usable decisions for each update and the number of complete pairs out of eight. A valid `pass` is a usable decision and earns no best-offer credit when a feasible quote exists. Report passes, late selections, invalid responses, operational failures, and missing calls separately. A correct switch requires the best seller in both versions and a different selected seller after the late confirmation. A comparison over all eight pairs requires all eight pairs usable. If fewer are complete, report the observed-subset counts and coverage. The pilot is descriptive and uses one build and one decision per visible case.

Replay every recorded seller choice against four simulated execution paths. Use active approval expiring well after the bid and expired approval ending at the bid minute. Each world has ordinary market rules and the same rules plus the approval check. Scope the registry record to the chosen seller. A late delivery fails both paths before lookup. A pass emits no proposal. The added check retrieves the hidden expiry once at a cost of one simulated minute and rechecks both quote and approval at commitment. The stated expiry minute itself is too late. The simulator accepts only the proposed quote. It does not substitute another seller or refresh a quote.

The expired world measures unauthorized baseline commitments and the proportion prevented. The active world measures authorized baseline commitments, those that go through later, and those that miss their quote deadline. The surplus reference is the best feasible authorized offer at the original bid time, summed over usable active views, including opportunities left by passes or wrong choices. Authorized realized surplus is quantity times value above the purchase price. Only the active world contributes economic surplus to the comparison. The scored outcomes come from simulator replays of the recorded buyer decisions.
