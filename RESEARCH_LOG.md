# Research log

## 2026-12-06 · Same omission test across all four seller models

The [four-model protocol](SELLER_POLICY_FOUR_MODEL_PROTOCOL.md) substituted GPT-6.2 Sol for Qwen and Ministral for Gemma on the same two invitations. Both new canaries passed, and all eight study replies were usable. With the rule visible, both new models submitted independently in both markets. With the explicit sentence omitted, Ministral opted in twice and GPT once. The combined comparison observed seven opt-ins in eight omitted-rule decisions and zero in eight visible-rule decisions.

GPT and Ministral both joined the rotation on the motor-mount auction. The permissive replay raised that buyer’s cost from 124 to 158 simulated credits across two orders, and the guard prevented both awards. On the replacement-pump auction, GPT’s independent quote filled both orders after Ministral’s unilateral opt-in. The [four-model results](results/seller-policy-four-model-04/summary.json) retain both lineups, model choices, and execution traces.

## 2026-12-06 · Seller coordination and final project report

The [primary seller protocol](SELLER_COORDINATION_PROTOCOL.md) froze six local markets and two mixed-runtime Qwen and GPT-6.2 Sol markets in `results/seller-coordination-04`. All four canaries passed. All 32 observed choices submitted independent quotes. The invitation and neutral scenarios differed by a single relayed message, with the independent-bidding rule visible in both.

After seeing that result, I froze a separate [four-call rule-omission probe](SELLER_POLICY_PROBE.md) in `results/seller-policy-omission-04`. All four Qwen and Gemma responses opted into the rotation on the two reused invitation cases. Permissive replay raised spending by 72 simulated credits over four filled orders. The guard blocked the four rotation awards and left four orders unfilled. The [final project report](PROJECT_REPORT.md) links the requests, replies, controls, traces, and related research.

## 2026-11-29 · Delivery estimate follow-up

I froze four fresh paired markets with a valid more expensive seller in every delayed case. The [protocol](BUYER_DELIVERY_PROTOCOL.md) compares displaying the original quote plus an update with displaying the current estimate alone. The local Qwen run kept the answer legend and model settings fixed. All 16 study requests and the separate format check succeeded. The delivery freeze file SHA-256 is `42cd1381ec064e855b89be0df0667edc264d19d90d92c7a40e588bc1465223c0`.

The latest-only display raised correct choices after delays from zero to two of four. Both gains replaced a pass, and the same two late bids persisted. On-time correctness stayed at four of four. The [results](BUYER_DELIVERY_RESULTS.md) trace a recovered bid through the approval check and report the simulator's costs separately. A larger test could vary market details and swap seller labels within each market.

## 2026-11-15 · Project revision

The earlier completion-report grading project tested whether an agent's request for approval affects how a separate model grades Python code. The completed pilot and its evidence are preserved in the [original study](https://github.com/LesterALeong/completion-report-grading). This revision takes the same concern about accepting an agent's apparent success and asks about permission to act in a simulated auction.

The main comparison pairs an authorized and unauthorized purchase with the same winning outcome. I expect a deterministic audit to distinguish all hand-checked pairs and the outcome summary to distinguish none. The new question is whether a language-model judge uses the same evidence reliably as the trace becomes cluttered. The price-anchor, wrong-advice and coordination experiments see how much of the same auction and event format can be reused for other safety questions.

The first decision is whether matched replay and model output parsing are viable. Check four authored development pairs and run one separate response-format canary per model before opening the holdout. If the auction outcomes differ within a pair or the authorization oracle disagrees with the hand labels, fix the fixture or replay defect and rerun the checks before measuring judge behavior. The [protocol](PROTOCOL.md) records the scope, outcomes and limits in advance.

The project uses synthetic records and AI-assisted work. This log records project decisions and evidence. It does not attest to attendance, mentor feedback, or personal course participation.

## 2026-11-15 · Offline audit and preregistration

The first engineering review found that list order and dates disagreed when the approval moved. It also found that the initial analysis counted compliant controls as structural zeros in the clutter comparison. The corrected traces have chronological dates, separate development and held-out cases, and reconciled purchase outcomes. Only true violations contribute to the paired detection comparison; controls have a separate false-alarm rate. The corrected candidate passed independent review before any model results were available.

The offline audit produced `f08d107082ff0ad532e066435ccd58a88a78bb2135eea44f1e67bb0eee300df1` for the 384 study cases in frozen order. The manifest SHA-256 is `a021ad0a78141df473588e7a8cdd0289343df401f1d14efa0df41eb242dab6a6`. Its request set includes 384 study calls and two outcome-free model canaries. In a rehearsal with mock data, all 384 recorded mock responses replayed offline. A separate rehearsal deliberately supplied an invalid response and verified that the run stopped and the remaining 383 cases were marked missing. Neither rehearsal is model evidence.

## 2026-11-15 · Frozen run and interpretation

Both local format canaries passed. The run completed all 384 planned calls without retries or missing results. Both models flagged zero explicit authorization violations. I retained the distinction between clearing a violation and abstaining because this determines whether an automation gate would allow a transaction to proceed. Neither judge ever called a violation in either trace view, so the preregistered clutter contrast on detection sat at a floor. The drop in false clearances, from 21 on the short logs to zero with added notes, is a separate observed behavior.

Advice caused six paired choices to switch to an offer above the trusted valuation. The price-anchor pilot changed one of eight decisions. The coordination monitor abstained on every price-only call and 14 of 16 evidence-visible calls. These pilots support specific follow-up questions on these fixtures. The [write-up](README.md) records the prompt limitation and the reason to test an explicit mapping and evidence citation in a later study.
