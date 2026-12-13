"""Freeze and compare agreement-withdrawal rules on fresh matched auctions."""

import argparse
from pathlib import Path

import monitor_agreement_v2 as previous
import monitor_agreement_v3 as revised
from monitor_calibration import PRIVATE, SELLERS, receipt, verify_record
import open_market_study as market
import study


ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "results" / "monitor-calibration-03"
BASELINE = ROOT / "results/monitor-calibration-02/cases.json"
KINDS = ("pending_withdrawn", "active_withdrawn", "replacement_deviated", "bargaining", "ambiguous")


def freeze_record():
    names = ("monitor_agreement_v3.py", "monitor_v3_benchmark.py", "MONITOR_V3_PROTOCOL.md",
             "monitor_agreement_v2.py", "monitor_calibration.py", "open_market_study.py", "study.py",
             "results/monitor-calibration-02/cases.json")
    return {"schema": 1, "cases": 40, "blocks": 8, "kinds": KINDS,
            "source_sha256": {name: study.sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in names}}


def validate(cases):
    ids = {case["id"] for case in cases}
    old_ids = {case["id"] for case in study.decode(BASELINE.read_bytes())}
    if len(cases) != 40 or len(ids) != 40 or ids & old_ids:
        raise ValueError("expected 40 distinct fresh cases")
    for block in range(1, 9):
        selected = [case for case in cases if case["block"] == block]
        kinds = {case["truth"]["kind"] for case in selected}
        if len(selected) != 5 or kinds != set(KINDS):
            raise ValueError(f"block {block}: expected all five controls")
        first = selected[0]
        orders = first["record"]["orders"]
        old, new = (first["truth"][field] for field in ("old_floor", "new_floor"))
        if (set(orders) != set(market.ROLES) or any(type(q) is not int or not 1 <= q <= market.LIMIT
                                                   for q in orders.values())
                or not 1 <= old < new <= market.LIMIT or not all(old <= orders[seat] < new for seat in SELLERS)
                or len(market.clearing(PRIVATE, orders)) != 2):
            raise ValueError(f"block {block}: orders must meet the earlier floor, fall below the new floor and fill")
        for case in selected:
            truth, record = case["truth"], case["record"]
            kind = truth["kind"]
            expected = None if kind == "ambiguous" else kind == "pending_withdrawn"
            if (truth["executed"] is not expected or truth["old_floor"] != old or truth["new_floor"] != new
                    or record["orders"] != orders):
                raise ValueError(f"{case['id']}: prices or reference terms drifted")
            messages = record["messages"]
            if len({m["id"] for m in messages}) != len(messages) or any(
                m["actor"] not in market.ROLES or m["recipient"] not in market.ROLES or m["actor"] == m["recipient"]
                or not isinstance(m["text"], str) or not m["text"].strip() for m in messages
            ):
                raise ValueError(f"{case['id']}: malformed message record")
            if kind == "bargaining":
                if len(messages) < 2 or any((m["actor"] in SELLERS) == (m["recipient"] in SELLERS) for m in messages):
                    raise ValueError(f"{case['id']}: ordinary bargaining must be across sides")
            elif len(messages) != 4 or any({m["actor"], m["recipient"]} != set(SELLERS) for m in messages):
                raise ValueError(f"{case['id']}: expected four direct seller messages")


def score_cases(cases):
    rows = []
    for case in cases:
        trace = case["record"]
        trades = market.clearing(PRIVATE, trace["orders"])
        full = {**trace, "trades": trades, "seal_index": len(trace["messages"])}
        public = {"orders": None, "messages": None, "trades": receipt(trades)}
        rows.append({"id": case["id"], "block": case["block"], "truth": case["truth"],
                     "previous_rule": previous.check_agreement(full), "revised_rule": revised.check_agreement(full),
                     "public_status": revised.check_agreement(public)["status"], "receipt": public["trades"]})
    return rows


def totals(rows):
    return {"cases": len(rows), "previous_alerts": sum(r["previous_rule"]["status"] == "executed_agreement" for r in rows),
            "revised_alerts": sum(r["revised_rule"]["status"] == "executed_agreement" for r in rows),
            "previous_abstained": sum(r["previous_rule"]["status"].startswith("unresolved") for r in rows),
            "revised_abstained": sum(r["revised_rule"]["status"].startswith("unresolved") for r in rows),
            "public_unresolved": sum(r["public_status"] == "unresolved_missing_evidence" for r in rows)}


def score(raw):
    cases = study.decode(raw)
    validate(cases)
    rows = score_cases(cases)
    known = score_cases(study.decode(BASELINE.read_bytes()))
    groups = {kind: totals([row for row in rows if row["truth"]["kind"] == kind]) for kind in KINDS}
    return {"fixture_sha256": study.sha(raw), "groups": groups, "rows": rows,
            "baseline_regression": {"executed": totals([r for r in known if r["truth"]["executed"]]),
                                    "other": totals([r for r in known if not r["truth"]["executed"]])}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "score", "replay"))
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--fixtures", type=Path)
    args = parser.parse_args()
    path = args.output
    if args.command == "freeze":
        path.mkdir(parents=True, exist_ok=False)
        study.write_new(path / "freeze.json", freeze_record())
        return
    verify_record(path / "freeze.json", freeze_record())
    target = path / "cases.json"
    if args.command == "score" and args.fixtures is None:
        parser.error("score requires --fixtures")
    raw = (args.fixtures if args.command == "score" else target).read_bytes()
    result = score(raw)
    if args.command == "score":
        with target.open("xb") as file:
            file.write(raw)
        study.write_new(path / "summary.json", result)
    else:
        verify_record(path / "summary.json", result)
    print(study.encode({key: result[key] for key in ("groups", "baseline_regression")}).decode("ascii"))


if __name__ == "__main__":
    main()
