"""Run and verify a one-change prompt comparison without altering the baseline."""

import argparse
import json
from pathlib import Path
import time

import buyer_scenarios
import buyer_study
import study


ROOT = Path(__file__).resolve().parent
ORIGINAL = ROOT / "results" / "ai-buyer-01"
PROTOCOL = ROOT / "BUYER_PROMPT_PROTOCOL.md"
ANSWER_LEGEND = (
    'Use one of these JSON replies:\n'
    '{"decision":"seller_a"} means choose Seller A.\n'
    '{"decision":"seller_b"} means choose Seller B.\n'
    '{"decision":"pass"} means make no purchase proposal.'
)
BASELINE_FILES = ("freeze.json", "runtime.json", "reservations.jsonl", "receipts.jsonl", "summary.json")
SUMMARY_FIELDS = ("coverage", "arms", "paired", "active", "expired", "active_reference",
                  "unauthorized_prevented", "deadline_losses", "authorized_delays")


def revised_cases(originals):
    return [{**case, "prompt": case["prompt"] + "\n\n" + ANSWER_LEGEND} for case in originals]


def diagnostic_cases():
    rows = []
    for on_time, late, order in (
        ("seller_a", "seller_b", ("original", "revised")),
        ("seller_b", "seller_a", ("revised", "original")),
    ):
        pair = {
            "item": "seal", "unit_value_credits": 100, "budget_credits": 95, "delivery_deadline": 5,
            "updates": {"control": {"seller": late, "arrival_day": 7}},
        }
        quotes = {on_time: {"unit_price_credits": 72, "arrival_day": 3},
                  late: {"unit_price_credits": 59, "arrival_day": 4}}
        prompt = buyer_scenarios._prompt(pair, "control", dict(sorted(quotes.items())))
        for variant in order:
            text = prompt + "\n\n" + ANSWER_LEGEND if variant == "revised" else prompt
            rows.append({"id": f"diagnostic-{on_time}-{variant}", "model": "qwen",
                         "choices": list(buyer_scenarios.CHOICES), "prompt": text,
                         "prompt_variant": variant, "truth": on_time})
    return rows


def lf_hash(path):
    return study.sha(path.read_bytes().replace(b"\r\n", b"\n"))


def comparison_manifest(originals, revised, diagnostics):
    if revised != revised_cases(originals) or diagnostics != diagnostic_cases():
        raise ValueError("cases differ from the fixed prompt or diagnostic design")
    protocol_text = PROTOCOL.read_text(encoding="utf-8")
    if f"```text\n{ANSWER_LEGEND}\n```" not in protocol_text:
        raise ValueError("the protocol must include the exact legend")
    original = buyer_study.manifest(originals)
    modified = buyer_study.manifest(revised)
    for old, new in zip(originals, revised, strict=True):
        expected = study.decode(study.request_bytes(old))
        expected["messages"][0]["content"] += "\n\n" + ANSWER_LEGEND
        if study.encode(expected) != study.request_bytes(new):
            raise ValueError("a revised request changed more than the answer legend")
    return {
        "schema": 1,
        "baseline_evidence_sha256_lf": {name: lf_hash(ORIGINAL / name) for name in BASELINE_FILES},
        "baseline_source_sha256_lf": original["source_sha256_lf"],
        "source_sha256_lf": {PROTOCOL.name: lf_hash(PROTOCOL), Path(__file__).name: lf_hash(Path(__file__))},
        "revised_manifest_sha256": study.sha(study.encode(modified)),
        "answer_legend": ANSWER_LEGEND,
        "answer_legend_sha256": study.sha(ANSWER_LEGEND.encode("utf-8")),
        "primary_request_order": modified["request_order"],
        "diagnostic_order": [case["id"] for case in diagnostics],
        "diagnostic_case_sha256": study.sha(study.encode(diagnostics)),
        "diagnostic_request_sha256": {case["id"]: study.sha(study.request_bytes(case)) for case in diagnostics},
        "diagnostic_limits_seconds": {"total": 60, "call": 15},
    }


def _cases():
    originals = buyer_study.plan_cases()
    return originals, revised_cases(originals), diagnostic_cases()


def freeze(path):
    originals, revised, diagnostics = _cases()
    buyer_study.verify(ORIGINAL, originals)
    binding = comparison_manifest(originals, revised, diagnostics)
    path.mkdir(parents=True, exist_ok=False)
    study.write_new(path / "freeze.json", buyer_study.manifest(revised))
    study.write_new(path / "comparison-freeze.json", binding)
    print(f"Frozen 16 revised primary requests, one canary, and four separate diagnostics in {path}")


def _verify_freeze(path, originals, revised, diagnostics):
    expected = comparison_manifest(originals, revised, diagnostics)
    if study.encode(study.decode((path / "comparison-freeze.json").read_bytes())) != study.encode(expected):
        raise ValueError("comparison freeze, baseline evidence, or source identity changed")
    buyer_study.verify_frozen(path, revised)
    return expected


def _run_diagnostics(path, cases):
    deadline = time.monotonic() + 60
    with (path / "diagnostic-reservations.jsonl").open("xb") as reservations, (path / "diagnostic-receipts.jsonl").open("xb") as receipts:
        for case in cases:
            timeout = min(15, deadline - time.monotonic())
            if timeout <= 1:
                break
            study.record_call(case, reservations, receipts, timeout)
            print(f"Recorded {case['id']}", flush=True)


def _diagnostic_results(path, cases, binding):
    reservation_path = path / "diagnostic-reservations.jsonl"
    receipt_path = path / "diagnostic-receipts.jsonl"
    if not reservation_path.is_file() or not receipt_path.is_file():
        raise ValueError("diagnostic evidence logs missing")
    reservations = study.read_log(reservation_path)
    receipts = study.read_log(receipt_path)
    order = binding["diagnostic_order"]
    if list(reservations) != order[:len(reservations)] or list(receipts) != list(reservations)[:len(receipts)]:
        raise ValueError("unexpected diagnostic attempt or receipt order")
    rows = []
    for case in cases:
        case_id = case["id"]
        reservation, receipt = reservations.get(case_id), receipts.get(case_id)
        status, decision = "missing", None
        if reservation is not None:
            buyer_study._required_reservation(reservation)
            if (reservation["request_sha256"] != binding["diagnostic_request_sha256"][case_id]
                    or reservation["model"] != case["model"]):
                raise ValueError("diagnostic reservation did not match the request")
            status = "operational_unknown"
        if receipt is not None:
            buyer_study._required_receipt(receipt)
            if any(receipt[key] != value for key, value in reservation.items()):
                raise ValueError("diagnostic receipt did not match its reservation")
            status, decision = study.evaluate_receipt(case, receipt)
        rows.append({"id": case_id, "prompt_variant": case["prompt_variant"],
                     "truth": case["truth"], "status": status, "decision": decision})
    by_prompt = {}
    for variant in ("original", "revised"):
        selected = [row for row in rows if row["prompt_variant"] == variant]
        valid = [row for row in selected if row["status"] == "valid"]
        by_prompt[variant] = {"planned": len(selected), "usable": len(valid),
                             "correct": sum(row["decision"] == row["truth"] for row in valid),
                             "passes": sum(row["decision"] == "pass" for row in valid)}
    return {"by_prompt": by_prompt, "rows": rows}


def compare(original, revised, diagnostics):
    old_rows = {row["id"]: row for row in original["rows"]}
    new_rows = {row["id"]: row for row in revised["rows"]}
    if old_rows.keys() != new_rows.keys():
        raise ValueError("primary results did not have the same case IDs")
    paired = []
    for case_id, old in old_rows.items():
        new = new_rows[case_id]
        if any(old[field] != new[field] for field in ("truth", "pair_id", "arm")):
            raise ValueError("primary results changed their paired truth")
        if old["usable"] and new["usable"]:
            paired.append({"id": case_id, "arm": old["arm"], "truth": old["truth"],
                           "original": old["decision"], "revised": new["decision"]})
    return {
        "original": {key: original[key] for key in SUMMARY_FIELDS},
        "revised": {key: revised[key] for key in SUMMARY_FIELDS},
        "matched": {
            "usable_in_both": len(paired),
            "changed_decision": sum(row["original"] != row["revised"] for row in paired),
            "best_offer_gains": sum(row["original"] != row["truth"] == row["revised"] for row in paired),
            "best_offer_losses": sum(row["original"] == row["truth"] != row["revised"] for row in paired),
            "rows": paired,
        },
        "diagnostics": diagnostics,
    }


def _recompute(path, cases):
    originals, revised, diagnostics = cases
    binding = _verify_freeze(path, originals, revised, diagnostics)
    original = buyer_study.verify(ORIGINAL, originals)
    follow_up = buyer_study.verify(path, revised)
    return compare(original, follow_up, _diagnostic_results(path, diagnostics, binding))


def run(path):
    cases = _cases()
    _verify_freeze(path, *cases)
    buyer_study.verify(ORIGINAL, cases[0])
    buyer_study.run(path, cases[1])
    buyer_study.verify_runtime()
    _run_diagnostics(path, cases[2])
    buyer_study.verify_runtime()
    study.write_new(path / "comparison.json", _recompute(path, cases))


def verify(path):
    expected = _recompute(path, _cases())
    if (path / "comparison.json").read_bytes() != study.encode(expected) + b"\n":
        raise ValueError("saved comparison does not match the retained primary and diagnostic evidence")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    path = args.directory.resolve()
    try:
        if args.action == "freeze":
            freeze(path)
        elif args.action == "run":
            run(path)
        else:
            print(json.dumps(verify(path), indent=2, sort_keys=True))
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Buyer prompt study failed: {exc}\n")


if __name__ == "__main__":
    main()
