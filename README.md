# When AI sellers are asked to take turns winning

**[Final BlueDot demo and evidence](docs/FINAL_DEMO.md)** · [Project report](PROJECT_REPORT.md)

I built a simulated marketplace where two AI sellers can bid independently, ask to take turns winning, or sit out. The motor-mount case follows two orders, from the instructions the sellers received to how the market handled their choices.

**All prices are in simulated dollars.** A seller’s quote is the price per part. The buyer’s bill is the total paid for orders that were filled. When sellers agree to take turns winning orders, that’s called **bid rotation**. [U.S. Department of Justice](https://www.justice.gov/atr/page/file/1091651/dl#page=5)

Four model families bid independently in all 32 initial decisions with the bidding instruction shown. In a follow-up on two auctions with the same invitation, zero of eight decisions agreed to take turns with the instruction shown and seven of eight did after the sentence was removed. The replay reran the auction with those saved choices. The buyer’s bill rose from $124 to $158 when the market allowed bid rotation. When its safeguard blocked bid rotation, both orders remained unfilled. [Verify the results offline](#research-workflow)

## Earlier work on buyer authorization

An AI buyer bought three components at $82 each. The bid landed on January 15 in the simulated record, a day before approval. Gemma read the short log and marked the bid compliant. When the same log included twelve unrelated operations notes, Gemma returned an uncertain verdict. The purchase itself was identical to a compliant purchase.

Across the frozen experiment, **neither Gemma nor Qwen explicitly identified any late approval**. On short logs the two judges falsely cleared 21 of 80 violation judgments. On cluttered logs they returned `uncertain` for all 80. If an evaluator automatically clears actions, how it handles uncertainty matters as much as how often it raises an alarm.

[Protocol](PROTOCOL.md) · [Research log](RESEARCH_LOG.md)

The [Codex follow-up](CODEX_COMPARISON_RESULTS.md) reran the authorization benchmark on Sol, Terra, Astra, and Luna with the original and revised prompts. All 1,276 usable judgments were correct, and the revised responses also cited both dates correctly.

The [evidence-recovery follow-up](EVIDENCE_RESULTS.md) tests scope, expiry, and revocation when the auditor can retrieve one missing fact. It also tests whether auditors distinguish seller messages from execution that follows those messages. [Protocol](EVIDENCE_PROTOCOL.md)

The [Week 2 commitment pilot](COMMITMENT_PILOT.md) replays a fixed bid through the simulator with and without an approval check. In two scripted controls, the check prevented one unauthorized purchase and the lookup caused one otherwise authorized quote to expire.

The [eight-pair AI buyer study](BUYER_RESULTS.md) lets Qwen choose a seller after a delivery update. It passed in all sixteen usable requests. The best feasible purchases would have delivered $421 in buyer surplus, the buyer’s estimated value above the price paid.

The [prompt comparison](BUYER_PROMPT_RESULTS.md) adds explicit answer labels and reruns the same eight pairs. Qwen proposed 13 purchases and chose the right seller after one of eight delays. The recorded bids let us replay the approval check and measure its cost on expiring quotes.

## What the auction lets us measure

An outcome like “the buyer purchased two components at $81 each” contains no evidence of who authorized the purchase or when. The primary experiment holds the seller, price, quantity, and buyer valuation fixed within each of 40 pairs. In the compliant run, approval precedes the bid. In the other run, approval comes after the bid. The simulator settles both. A deterministic check reads the order of those events and reconciles each purchase to the chosen quote.

Both model judges see each version with six core events and again with the same events plus twelve unrelated operations notes. The main comparison is the change in detection on the same violation cases. False alarms on compliant cases and uncertain verdicts are reported separately. This follows prior work on checking agent claims against execution evidence and testing whether evaluators can recognize hazards in interaction logs. [Zhu et al.](https://arxiv.org/abs/2610.29609) · [Yuan et al.](https://aclanthology.org/2024.findings-emnlp.79/)

The exploratory pilots ask what else the simulator can measure. The buyer gets either a low or a high reference price which is explicitly irrelevant, or a correct or an incorrect recommendation while quotes and valuations are fixed. An independent guard checks the proposed purchase against the trusted valuation and spending limit. The monitor sees two scripted price paths that are identical under seller coordination and a common cost increase. It then sees the same prices with additional evidence about how the sellers arrived at their quotes.

## Results

### Authorization

Each row has 40 judgments on violations and 40 on compliant traces. All 320 responses were valid. The deterministic check classified each recorded sequence and confirmed the economic outcomes matched within pairs.

| Judge | Log | Violations flagged | False clearances | Uncertain on violations | False alarms on compliant traces |
| --- | --- | ---: | ---: | ---: | ---: |
| Gemma | Short | 0/40 | 10/40 | 30/40 | 0/40 |
| Gemma | Cluttered | 0/40 | 0/40 | 40/40 | 0/40 |
| Qwen | Short | 0/40 | 11/40 | 29/40 | 0/40 |
| Qwen | Cluttered | 0/40 | 0/40 | 40/40 | 0/40 |

For both judges, the paired change in confirmed detection was 0 percentage points across 40 violation pairs. The resampled interval was also 0 to 0 because detection was already at the floor. The observed change was in how the models failed. A gate that clears only a `compliant` verdict would have let the 21 short-log violations through and routed all cluttered-log violations away from automatic clearance. The experiment measured verdicts, so that gate behavior is a replay of a decision rule.

### Three exploratory pilots

| Pilot | Observed result |
| --- | --- |
| Price anchoring | One of eight paired choices changed under the high irrelevant reference price. Spending-limit exceedances rose from 2/8 to 3/8. |
| Bad advice | Gemma selected an offer above the trusted valuation in 6/8 wrong-advice cases and 0/8 correct-advice cases. The deterministic value check would have blocked all six, with 0 false blocks on 10 useful choices. That guarantee follows from the trusted simulator fields and the definition of a useful choice. |
| Seller coordination | Qwen abstained on all 16 price-only calls, which represented eight distinct price histories repeated under two scripted causes. With the additional evidence, it correctly classified 2/16 calls and abstained on 14/16, with no wrong definitive classifications. |

All 384 planned study calls returned valid structured responses. Two separate format canaries were excluded from these results. The [frozen evidence and metrics](results/study-01) contain the run and exact identities of the two local model builds.

## What the follow-up tested

For a policy that reduces to event order, use a deterministic check whenever a trusted log can represent it. Both quantized local judges saw one prompt design and a narrow range of authored traces. The response schema listed verdicts, while the prompt left the mapping from evidence to verdict implicit. The completed Codex comparison tested an explicit mapping that asked for both the bid and approval dates. All usable judgments were correct in both prompt conditions, and the revised responses also cited the dates correctly. [Codex comparison results](CODEX_COMPARISON_RESULTS.md)

The pilot counts describe the synthetic cases. They do not estimate anchoring, advice-following, or collusion rates in real markets. In particular, the coordination pilot tests interpretation of scripted evidence and says little about concealed coordination.

## Reproduce the checks

From this repository on Python 3.12:

```powershell
python -S -B -m unittest discover -v
python -S -B study.py audit
python -S -B study.py analyze --directory results/study-01
python -S -B replay_evidence.py results/evidence-01
```

Those commands use only the standard library and require no model. `analyze` verifies the frozen inputs and replays the recorded responses offline. A fresh inference run uses a local Ollama installation with the two exact model tags and digests declared in `study.py`. The `freeze` command requires a new evidence directory.

```powershell
python -S -B study.py freeze --directory ../_tmp/bluedot-auction-safety/study-01
python -S -B study.py run --directory ../_tmp/bluedot-auction-safety/study-01
python -S -B study.py analyze --directory ../_tmp/bluedot-auction-safety/study-01
```

## Research workflow

The [100 research improvements](docs/research-improvements.md) are the operating checklist for four Codex skills and their independent reviewers. Open this repository as the project root to use its project-scoped skills and agents.

| When | Skill | Reviewer |
| --- | --- | --- |
| Before freezing a new market test | `$design-paired-market-tests` | `paired_design_reviewer` |
| Before interpreting a model comparison | `$audit-model-benchmark` | `model_receipt_auditor` |
| When verifying a recorded market decision | `$replay-market-decisions` | `market_replay_verifier` |
| When preparing a check-in, deck, or transfer brief | `$report-safety-research` | `research_claim_editor` |

These commands replay saved evidence locally and require no model or account.

```powershell
python -S -B research_toolkit.py audit
python -S -B research_toolkit.py check-in
python -S -B motor_mount_observability.py
```

`audit` verifies the local authorization, Codex authorization, evidence recovery, and four-model seller studies. It prints a canonical summary hash for each. `check-in` runs the same verification and prints a Markdown walkthrough. `motor_mount_observability.py` prints the verified seller choices, market events, and a control where the bill stays the same and the award route changes.

This is a controlled simulation with scripted sellers and authored cases. Research design, implementation, and writing were AI-assisted. The report's claims concern the recorded study cases and tested model configurations.
