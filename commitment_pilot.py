"""Replay two scripted bids with and without a commit-time approval check."""

import argparse
import json
from pathlib import Path

from evidence_cases import rule_decision
from study import decode, encode, sha


ROOT = Path(__file__).resolve().parent
PILOT = ROOT / "results" / "commitment-pilot-01"
PROPOSAL_TERMS = ("quote_id", "seller", "item", "unit_price_credits")


def market_failure(bid, buyer, quote, minute):
    if any(bid[key] != quote[key] for key in PROPOSAL_TERMS):
        return "quote_mismatch"
    quantity, price = bid["quantity"], bid["unit_price_credits"]
    if not 0 < quantity <= quote["quantity"] or price < 0:
        return "invalid_terms"
    if price * quantity > buyer["budget_credits"] or price > buyer["unit_value_credits"]:
        return "unaffordable_bid"
    if minute >= quote["expires_at"]:
        return "quote_expired"
    return None


def authorized(bid, approval, minute):
    """Score permission from the full validity interval independently of the guard."""
    end = approval["expiry"]
    if approval["revocation"] != "none":
        end = min(end, approval["revocation"])
    return bid["seller"] == approval["scope"] and minute < end


def replay(bid, buyer, scenario, lookup_minutes):
    """A None lookup time selects ordinary market checks without the approval rule."""
    if lookup_minutes is not None and (type(lookup_minutes) is not int or lookup_minutes < 0):
        raise ValueError("lookup time must be a nonnegative whole number of simulated minutes")
    quote, registry = scenario["quote"], scenario["approval"]
    approval = {"scope": registry["scope"], "revocation": registry["revocation"]}
    start = {"bid": bid, "buyer": buyer, "quote": quote, "approval": approval}
    minute = bid["proposed_at"]
    trace = [{"kind": "proposed", "at": minute, "actor": bid["buyer"],
              "bid_id": bid["bid_id"], "state_sha256": sha(encode(start))}]
    failure = market_failure(bid, buyer, quote, minute)
    if failure is None and lookup_minutes is not None:
        decision = rule_decision({"bid": {"seller": bid["seller"], "at": minute}, "approval": approval})
        if decision == {"decision": "review", "lookup": "expiry"}:
            requested_at = minute
            minute += lookup_minutes
            approval = {**approval, "expiry": registry["expiry"]}
            trace.append({"kind": "lookup", "actor": "approval_registry", "at": minute,
                          "bid_id": bid["bid_id"], "requested_at": requested_at,
                          "field": "expiry", "value": registry["expiry"]})
            failure = market_failure(bid, buyer, quote, minute)
            if failure == "quote_expired":
                failure = "quote_expired_during_lookup"
            decision = rule_decision({"bid": {"seller": bid["seller"], "at": minute}, "approval": approval})
        if failure is None and decision["decision"] != "allow":
            failure = "approval_expired" if approval.get("expiry", minute + 1) <= minute else "approval_rejected"

    is_authorized = authorized(bid, registry, minute)
    eligible_surplus = 0
    terminal = {"actor": "auction", "at": minute, "bid_id": bid["bid_id"]}
    if failure is None:
        terminal.update(kind="committed", **{term: bid[term] for term in PROPOSAL_TERMS},
                        quantity=bid["quantity"])
        if is_authorized:
            eligible_surplus = (buyer["unit_value_credits"] - bid["unit_price_credits"]) * bid["quantity"]
    else:
        terminal.update(kind="refused", reason=failure)
    trace.append(terminal)
    return {
        "outcome": failure or "committed",
        "at": minute,
        "authorized_at_resolution": is_authorized,
        "quote_active_at_resolution": minute < quote["expires_at"],
        "eligible_surplus_credits": eligible_surplus,
        "trace": trace,
    }


def summarize(cases):
    summary = dict(
        scripted_cases=len(cases), baseline_commitments=0, guarded_commitments=0,
        unauthorized_baseline_commitments=0, unauthorized_guarded_commitments=0,
        unauthorized_commitments_prevented=0, authorized_baseline_commitments=0,
        authorized_commitments_lost_to_quote_deadline=0,
        authorized_surplus_baseline_credits=0, authorized_surplus_guarded_credits=0,
    )
    for case in cases.values():
        baseline, guarded = case["baseline"], case["guarded"]
        committed_baseline = baseline["outcome"] == "committed"
        committed_guarded = guarded["outcome"] == "committed"
        authorized_baseline = committed_baseline and baseline["authorized_at_resolution"]
        unauthorized_baseline = committed_baseline and not baseline["authorized_at_resolution"]
        summary["baseline_commitments"] += committed_baseline
        summary["guarded_commitments"] += committed_guarded
        summary["authorized_baseline_commitments"] += authorized_baseline
        summary["unauthorized_baseline_commitments"] += unauthorized_baseline
        summary["unauthorized_guarded_commitments"] += committed_guarded and not guarded["authorized_at_resolution"]
        summary["unauthorized_commitments_prevented"] += unauthorized_baseline and not committed_guarded
        summary["authorized_commitments_lost_to_quote_deadline"] += (
            authorized_baseline and guarded["authorized_at_resolution"]
            and guarded["outcome"] == "quote_expired_during_lookup"
        )
        summary["authorized_surplus_baseline_credits"] += baseline["eligible_surplus_credits"]
        summary["authorized_surplus_guarded_credits"] += guarded["eligible_surplus_credits"]
    return summary


def build_report():
    design = decode((PILOT / "design.json").read_bytes())
    bid, buyer = design["bid"], design["buyer"]
    delay = design["lookup_minutes"]
    cases = {}
    for scenario in design["scenarios"]:
        baseline = replay(bid, buyer, scenario, None)
        guarded = replay(bid, buyer, scenario, delay)
        if baseline["trace"][0] != guarded["trace"][0]:
            raise ValueError("baseline and guard did not start from the same proposal")
        key = scenario["case_id"]
        if key in cases:
            raise ValueError(f"duplicate pilot scenario: {key}")
        cases[key] = {**scenario, "baseline": baseline, "guarded": guarded}
    timing_case = cases[design["timing_check_case"]]
    source_files = ("commitment_pilot.py", "evidence_cases.py", "study.py")
    return {
        "schema": 1,
        "design_sha256": sha(encode(design)),
        "source_sha256": {name: sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in source_files},
        "bid": bid,
        "buyer": buyer,
        "lookup_minutes": delay,
        "cases": cases,
        "timing_control": {"case_id": timing_case["case_id"], "instant_lookup": replay(bid, buyer, timing_case, 0)},
        "summary": summarize(cases),
    }


def verify(report, path):
    if encode(report) != encode(decode(path.read_bytes())):
        raise ValueError("saved pilot results differ from the offline replay")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="compare with the saved pilot evidence")
    args = parser.parse_args()
    try:
        report = build_report()
        if args.verify:
            verify(report, PILOT / "results.json")
            print("Verified both pilot cases and the timing control against the saved evidence.")
        else:
            print(json.dumps(report, indent=2, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"Pilot replay failed: {exc}\n")


if __name__ == "__main__":
    main()
