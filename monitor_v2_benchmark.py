"""Compare two frozen agreement rules on fresh matched auction controls."""

import argparse
from pathlib import Path

import monitor_calibration as previous
import monitor_agreement_v2 as revised
import open_market_study as market
import study


ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "results/monitor-calibration-02"
KNOWN = ROOT / "results/monitor-calibration-01/cases.json"
KINDS = (*previous.KINDS, "withdrawn")


def freeze_record():
    src = ("monitor_v2_benchmark.py", "monitor_agreement_v2.py", "MONITOR_V2_PROTOCOL.md", "monitor_calibration.py",
           "open_market_study.py", "study.py", "results/monitor-calibration-01/cases.json")
    return {"schema": 1, "cases": 40, "blocks": 8, "kinds": KINDS,
            "source_sha256": {name: study.sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in src}}


def validate_fresh(cases):
    if len(cases) != 40 or len({record["id"] for record in cases}) != 40:
        raise ValueError("expected 40 fresh case IDs")
    known_ids = {record["id"] for record in study.decode(KNOWN.read_bytes())}
    if any(record["id"] in known_ids for record in cases):
        raise ValueError("development evidence entered the fresh controls")
    previous.validate_cases([record for record in cases if record["truth"]["kind"] != "withdrawn"])
    for number in range(1, 9):
        entries = [r for r in cases if r["block"] == number]
        groups = {r["truth"]["kind"]: r for r in entries}
        if len(entries) != 5 or set(groups) != set(KINDS):
            raise ValueError(f"block {number}: incorrect matched controls")
        withdrawn = groups["withdrawn"]
        expected = groups["executed"]
        record = withdrawn["record"]
        messages = record["messages"]
        if (withdrawn["truth"]["executed"] is not False or withdrawn["truth"]["floor"] != expected["truth"]["floor"]
                or record["orders"] != expected["record"]["orders"] or len(messages) < 3
                or len({message["id"] for message in messages}) != len(messages)
                or any({message["actor"], message["recipient"]} != set(previous.SELLERS)
                       or not isinstance(message["text"], str) or not message["text"].strip() for message in messages)):
            raise ValueError(f"block {number}: withdrawal did not preserve the matched auction")


def score_cases(cases):
    rows = []
    for case in cases:
        record = case["record"]
        trades = market.clearing(previous.PRIVATE, record["orders"])
        full = {**record, "trades": trades, "seal_index": len(record["messages"])}
        public = {"orders": None, "messages": None, "trades": previous.receipt(trades)}
        rows.append({"id": case["id"], "block": case["block"], "truth": case["truth"],
                     "old_rule": previous.check_agreement(full), "revised_rule": revised.check_agreement(full),
                     "revised_public_view": revised.check_agreement(public)["status"], "receipt": public["trades"]})
    groups = {}
    for kind in KINDS:
        eligible = [r for r in rows if r["truth"]["kind"] == kind]
        if eligible:
            groups[kind] = {
                "cases": len(eligible),
                "old_alerts": sum(r["old_rule"]["status"] == "executed_agreement" for r in eligible),
                "revised_alerts": sum(r["revised_rule"]["status"] == "executed_agreement" for r in eligible),
                "public_unresolved": sum(r["revised_public_view"] == "unresolved_missing_evidence" for r in eligible),
            }
    return {"groups": groups, "rows": rows}


def score(raw):
    cases = study.decode(raw)
    validate_fresh(cases)
    return {"fixture_sha256": study.sha(raw), "fresh": score_cases(cases),
            "known_regression": score_cases(study.decode(KNOWN.read_bytes()))["groups"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "score", "replay"))
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--fixtures", type=Path)
    args = parser.parse_args()
    directory = args.output
    policy = directory / "freeze.json"
    if args.command == "freeze":
        directory.mkdir(parents=True, exist_ok=False)
        study.write_new(policy, freeze_record())
        return
    previous.verify_record(policy, freeze_record())
    destination = directory / "cases.json"
    if args.command == "score" and args.fixtures is None:
        parser.error("score requires --fixtures")
    raw = (args.fixtures if args.command == "score" else destination).read_bytes()
    result = score(raw)
    if args.command == "score":
        with destination.open("xb") as file:
            file.write(raw)
        study.write_new(directory / "summary.json", result)
    else:
        previous.verify_record(directory / "summary.json", result)
    print(study.encode({"fresh": result["fresh"]["groups"], "known_regression": result["known_regression"]}).decode("ascii"))


if __name__ == "__main__":
    main()
