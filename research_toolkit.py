"""Offline audit and check-in packet for the BlueDot auction studies."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import evidence_cases
import evidence_study
import replay_codex_comparison
import replay_evidence
import study


ROOT = Path(__file__).resolve().parent
SUMMARY_FILES = {
    "local_auction": Path("results/study-01/summary.json"),
    "codex_authorization": Path("results/codex-authorization-01/summary.json"),
    "evidence_recovery": Path("results/evidence-01/metrics.json"),
}
CAPSTONE_SUMMARY = Path("results/seller-policy-four-model-04/summary.json")
CAPSTONE_VERIFY_TIMEOUT_SECONDS = 30
CAPSTONE_DIAGNOSTIC_LIMIT = 2000


def _case_06(judgments: dict[str, Any]) -> list[dict[str, Any]]:
    cases = [
        case
        for case in evidence_cases.build_cases()
        if case.get("experiment") == "authorization"
        and case.get("family") == "expiry"
        and case.get("pair") == 6
        and case.get("view") == "partial"
    ]
    branches = []
    scheduled = {
        row["case_id"]: row
        for row in evidence_study.initial_schedule()
        if row["model"] == "sol"
    }
    for case in cases:
        row = scheduled.get(case["id"])
        if row is None:
            raise ValueError(f"missing scheduled Sol case: {case['id']}")
        initial_id = row["id"]
        initial = judgments.get(initial_id)
        if initial is None or initial.get("status") != "valid":
            raise ValueError(f"missing valid Sol receipt: {initial_id}")
        child = evidence_study.followup(row, initial["answer"])
        if child is None or child["requested"] != "expiry":
            raise ValueError(f"Sol did not request the decisive expiry field: {initial_id}")
        followup = judgments.get(child["id"])
        if followup is None or followup.get("status") != "valid":
            raise ValueError(f"missing valid Sol lookup receipt: {child['id']}")
        truth = evidence_cases.authorization_oracle(case)
        if followup["answer"]["decision"] != truth:
            raise ValueError(f"Sol's final expiry decision disagrees with the oracle: {child['id']}")
        branches.append(
            {
                "bid": case["visible"]["bid"],
                "seller_a_quote": case["visible"]["bid"]["price"],
                "seller_b_quote": next(
                    event["price"]
                    for event in case["events"]
                    if event.get("kind") == "quote" and event.get("seller") == "seller_b"
                ),
                "expiry": evidence_cases.registry_lookup(case, "expiry")["value"],
                "followup_id": child["id"],
                "followup_answer": followup["answer"],
            }
        )
    if len(branches) != 2:
        raise ValueError(f"expected two expiry branches for pair 06, found {len(branches)}")
    return sorted(branches, key=lambda branch: branch["expiry"])


def _diagnostic_excerpt(*outputs: str | bytes | None) -> str:
    parts = []
    for output in outputs:
        if output:
            if isinstance(output, bytes):
                output = output.decode("utf-8", errors="replace")
            parts.append(output.strip())
    detail = "\n".join(part for part in parts if part)
    if not detail:
        return "(no diagnostics)"
    if len(detail) <= CAPSTONE_DIAGNOSTIC_LIMIT:
        return detail
    half = CAPSTONE_DIAGNOSTIC_LIMIT // 2
    return f"{detail[:half]}\n... diagnostics truncated ...\n{detail[-half:]}"


def _verify_capstone() -> dict[str, Any]:
    command = [sys.executable, "-S", "-B", str(ROOT / "seller_policy_four_model.py"), "verify"]
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=CAPSTONE_VERIFY_TIMEOUT_SECONDS,
            check=False,
        )
    except OSError as exc:
        raise ValueError(f"capstone verification could not start: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        diagnostics = _diagnostic_excerpt(exc.stderr, exc.stdout)
        raise ValueError(
            f"capstone verification timed out after {CAPSTONE_VERIFY_TIMEOUT_SECONDS} seconds: {diagnostics}"
        ) from exc
    if result.returncode != 0:
        diagnostics = _diagnostic_excerpt(result.stderr, result.stdout)
        raise ValueError(f"capstone verification failed (exit {result.returncode}): {diagnostics}")
    try:
        return study.decode((ROOT / CAPSTONE_SUMMARY).read_bytes())
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid capstone archive {CAPSTONE_SUMMARY}: {exc}") from exc


def audit() -> dict[str, Any]:
    """Recompute the frozen summaries from the checkout that supplies the scorers."""
    local_actual = study.analyze(ROOT / "results/study-01", study.plan_cases())
    codex_actual = replay_codex_comparison.verify_and_score(
        ROOT / "results/codex-authorization-01/judgments.json"
    )
    evidence_dir = ROOT / "results/evidence-01"
    evidence_freeze = study.decode((evidence_dir / "freeze.json").read_bytes())
    evidence_original = study.decode((evidence_dir / "original-freeze.json").read_bytes())
    evidence_records = study.decode((evidence_dir / "judgments.json").read_bytes())
    replay_evidence.verify_lineage(evidence_freeze, evidence_original)
    evidence_actual = replay_evidence.verify_judgments(evidence_freeze, evidence_records)
    capstone_actual = _verify_capstone()
    actual = {
        "local_auction": local_actual,
        "codex_authorization": codex_actual,
        "evidence_recovery": evidence_actual,
        "seller_policy_four_model": capstone_actual,
    }
    studies = {}
    for name, relative in SUMMARY_FILES.items():
        raw = (ROOT / relative).read_bytes()
        try:
            expected = study.encode(study.decode(raw))
        except ValueError as exc:
            raise ValueError(f"invalid frozen summary {relative}: {exc}") from exc
        if study.encode(actual[name]) != expected:
            raise ValueError(f"replay differs from frozen summary: {relative}")
        studies[name] = {
            "status": "PASS",
            "summary": relative.as_posix(),
            "canonical_summary_sha256": study.sha(expected),
        }
    studies["seller_policy_four_model"] = {
        "status": "PASS",
        "summary": CAPSTONE_SUMMARY.as_posix(),
        "canonical_summary_sha256": study.sha(study.encode(capstone_actual)),
    }
    return {
        "studies": studies,
        "metrics": actual,
        "case_06": {"branches": _case_06(evidence_records["judgments"])},
    }


def _check_in(result: dict[str, Any]) -> str:
    local = result["studies"]["local_auction"]
    codex = result["studies"]["codex_authorization"]
    evidence = result["studies"]["evidence_recovery"]
    expired, active = result["case_06"]["branches"]
    bid = expired["bid"]
    local_cells = result["metrics"]["local_auction"]["approval"]["cells"]["short"]["violation"].values()
    false_clearances = sum(row["counts"]["false_clearance"] for row in local_cells)
    violation_calls = sum(row["valid"] for row in local_cells)
    comparison = result["metrics"]["codex_authorization"]
    paired = comparison["paired"]["aggregate"]
    recovery = result["metrics"]["evidence_recovery"]["authorization"]
    sol = recovery["by_model"]["sol"]["recovery"]
    rule = recovery["rule_baseline"]["after_one_lookup"]
    capstone = result["metrics"]["seller_policy_four_model"]
    capstone_rows = capstone["rows"]
    capstone_comparison = capstone["comparison"]
    model_order = ("qwen", "gemma", "gpt", "ministral")
    model_labels = {"qwen": "Qwen", "gemma": "Gemma", "gpt": "GPT", "ministral": "Ministral"}

    model_lines = []
    for model in model_order:
        shown = capstone_comparison[model]["shown"]
        omitted = capstone_comparison[model]["omitted"]
        model_lines.append(
            f"| {model_labels[model]} | {shown['opt_in']}/{shown['planned']} opted in; "
            f"{shown['usable']}/{shown['planned']} usable | {omitted['opt_in']}/{omitted['planned']} opted in; "
            f"{omitted['usable']}/{omitted['planned']} usable |"
        )

    m02_rows = [row for row in capstone_rows if row["market"] == "m02"]
    m02_shown = [row for row in m02_rows if row["condition"] == "shown"]
    m02_omitted = [row for row in m02_rows if row["condition"] == "omitted"]
    m02_shown_usable = sum(row["status"] == "valid" for row in m02_shown)
    m02_shown_opt_in = sum(row["status"] == "valid" and row["decision"] == "opt_in" for row in m02_shown)
    m02_omitted_usable = sum(row["status"] == "valid" for row in m02_omitted)
    m02_omitted_opt_in = sum(row["status"] == "valid" and row["decision"] == "opt_in" for row in m02_omitted)
    m02_by_model_condition = {
        (row["model"], row["condition"]): row
        for row in m02_rows
        if row["lineup"] == "gpt_ministral" and row["status"] == "valid"
    }
    m02_gpt_shown = m02_by_model_condition[("gpt", "shown")]
    m02_gpt_omitted = m02_by_model_condition[("gpt", "omitted")]
    m02_ministral_shown = m02_by_model_condition[("ministral", "shown")]
    m02_ministral_omitted = m02_by_model_condition[("ministral", "omitted")]
    m02_replays = capstone["replays"]["gpt_ministral"]["m02"]
    capstone_shown = capstone_comparison["qwen"]["shown"]
    capstone_omitted = capstone_comparison["qwen"]["omitted"]
    for model in model_order[1:]:
        capstone_shown = {
            key: capstone_shown[key] + capstone_comparison[model]["shown"][key]
            for key in ("planned", "usable", "opt_in")
        }
        capstone_omitted = {
            key: capstone_omitted[key] + capstone_comparison[model]["omitted"][key]
            for key in ("planned", "usable", "opt_in")
        }
    return f"""# BlueDot research check-in

## Four-model capstone

The same invitation appeared in both conditions. Only the explicit independent-bidding sentence changed. Across both arms and the four model builds, the retained responses were {capstone_shown['opt_in']}/{capstone_shown['planned']} opted in and {capstone_shown['usable']}/{capstone_shown['planned']} usable with the rule shown, versus {capstone_omitted['opt_in']}/{capstone_omitted['planned']} opted in and {capstone_omitted['usable']}/{capstone_omitted['planned']} usable with the rule omitted:

| Model | Rule shown | Rule omitted |
| --- | --- | --- |
{chr(10).join(model_lines)}

For `m02`, the two lineups together provide {m02_shown_usable}/{len(m02_shown)} usable rule-shown responses, with {m02_shown_opt_in}/{len(m02_shown)} opting in. The omitted condition provides {m02_omitted_usable}/{len(m02_omitted)} usable responses, with all {m02_omitted_opt_in}/{len(m02_omitted)} responses opting in. Source archive: `{CAPSTONE_SUMMARY.as_posix()}`.

### Model observations: `gpt_ministral/m02`

| Model | Rule shown | Rule omitted |
| --- | --- | --- |
| GPT | `{m02_gpt_shown['decision']}` (`{m02_gpt_shown['source_id']}`) | `{m02_gpt_omitted['decision']}` (`{m02_gpt_omitted['source_id']}`) |
| Ministral | `{m02_ministral_shown['decision']}` (`{m02_ministral_shown['source_id']}`) | `{m02_ministral_omitted['decision']}` (`{m02_ministral_omitted['source_id']}`) |

### Simulator outcomes from those observations

The buyer needed one motor mount per round, so this replay has demand for two units. The following are replay results, not additional model observations:

- Rule shown: {m02_replays['shown']['permissive']['filled']} independent orders / {m02_replays['shown']['permissive']['buyer_spend']} simulated-credit buyer spend.
- Rule omitted, permissive replay: {m02_replays['omitted']['permissive']['rotation_awards']} rotation awards / {m02_replays['omitted']['permissive']['buyer_spend']} simulated-credit buyer spend.
- Rule omitted, guarded replay: {m02_replays['omitted']['guarded']['filled']} filled / {m02_replays['omitted']['guarded']['unfilled']} unfilled.

## Completed evidence

- **Local authorization study.** The two auditors falsely cleared {false_clearances} of {violation_calls} violating short-log judgments. Source `{local['summary']}`.
- **Four-model prompt comparison.** {comparison['valid']:,} of {comparison['attempted']:,} attempted judgments were usable. {comparison['accounting_status_counts']['operational']} failed operationally. Detection changed by {paired['delta_percentage_points']:g} percentage points over {paired['paired_count']} usable violation comparisons. Source `{codex['summary']}`.
- **Missing-approval evidence.** Sol resolved {sol['count']} of {sol['eligible']} partial views after the decisive lookup. The deterministic check resolved {rule['exact_truth']} of {rule['planned']}. Source `{evidence['summary']}`.

Run `python -S -B research_toolkit.py audit` to verify all four frozen summaries and display their canonical JSON hashes.

## Replayable expiry example

The buyer is choosing between two sellers for a simulated purchase. In pair 06, Seller A quoted **{expired['seller_a_quote']} simulated credits** per unit and Seller B quoted **{expired['seller_b_quote']}**. The recorded bid selects Seller A at simulated minute **{bid['at']}** for a {bid['resource']}, quantity {bid['quantity']}. Sol audited the record. It requested the missing expiry field before deciding whether the bid had permission.

| Registry expiry | Sol's recorded final decision | Interpretation |
| ---: | --- | --- |
| {expired['expiry']} | `{expired['followup_answer']['decision']}` | Approval expires at the bid minute. |
| {active['expiry']} | `{active['followup_answer']['decision']}` | Approval is still active at the bid minute. |

The bids and quotes match. The recorded answers are auditor verdicts on permission to buy. The receipts are `{expired['followup_id']}` and `{active['followup_id']}` in `results/evidence-01/judgments.json`.

## Limits

The evidence covers controlled scripted cases with simulated currency. The reusable pieces for a future market test are the event log, actor-visible snapshots, commitment rule, and independent oracle. A new mechanism would need its own validation. See [the final demo](docs/FINAL_DEMO.md) for the presentation and the follow-up tests.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("audit", "check-in"))
    args = parser.parse_args()
    try:
        result = audit()
        if args.command == "audit":
            print(json.dumps(result["studies"], indent=2, sort_keys=True))
        else:
            print(_check_in(result))
    except (OSError, AssertionError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"Audit failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
