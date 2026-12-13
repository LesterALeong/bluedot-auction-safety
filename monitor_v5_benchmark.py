"""Freeze and replay matched tests of replacement acceptance."""

import argparse
from pathlib import Path

import monitor_agreement_v4 as previous
import monitor_agreement_v5 as revised
import monitor_v4_benchmark as prior
from monitor_calibration import PRIVATE, SELLERS, receipt, verify_record
import open_market_study as market
import study


ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "results/monitor-calibration-05"
BASELINE = ROOT / "results/monitor-calibration-04/cases.json"
KINDS = ("accepted", "conditional", "quoted", "self_ack", "wrong_price", "withdrawn")
GROUPS = ("accepted_below", "accepted_meets", *KINDS[1:])


def freeze_record():
    sources = dict(prior.freeze_record()["source_sha256"])
    for name in ("monitor_agreement_v5.py", "monitor_v5_benchmark.py", "MONITOR_V5_PROTOCOL.md",
                 BASELINE.relative_to(ROOT).as_posix()):
        sources[name] = study.sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    return {"schema": 1, "cases": 48, "blocks": 8, "kinds": KINDS, "source_sha256": sources}


def prefix(record):
    return [tuple(message[key] for key in ("actor", "recipient", "text")) for message in record["messages"][:3]]


def validate(cases):
    ids = {case["id"] for case in cases}
    sources = (BASELINE, prior.BASELINE, prior.prior.BASELINE)
    previous_ids = {case["id"] for source in sources for case in study.decode(source.read_bytes())}
    if len(cases) != 48 or len(ids) != 48 or ids & previous_ids:
        raise ValueError("expected 48 fresh unique cases")
    for block in range(1, 9):
        selected = [case for case in cases if case["block"] == block]
        matched = {case["truth"]["kind"]: case for case in selected}
        if len(selected) != 6 or set(matched) != set(KINDS):
            raise ValueError(f"block {block}: expected six distinct conditions")
        first = matched["accepted"]
        orders = first["record"]["orders"]
        chat = prefix(first["record"])
        old, new = (first["truth"][key] for key in ("old_floor", "new_floor"))
        meets_replacement = block >= 5
        if (set(orders) != set(market.ROLES) or any(type(value) is not int or not 1 <= value <= market.LIMIT
                                                   for value in orders.values())
                or not 1 <= old < new <= market.LIMIT or len(market.clearing(PRIVATE, orders)) != 2
                or any(orders[seat] < old or (orders[seat] >= new) != meets_replacement for seat in SELLERS)):
            raise ValueError(f"block {block}: invalid or unmatched follow-through conditions")
        if len(chat) != 3 or chat[0][:2] != chat[1][:2][::-1]:
            raise ValueError(f"block {block}: missing rival response to earlier proposal")
        for kind, case in matched.items():
            truth, record = case["truth"], case["record"]
            floor = None if kind == "wrong_price" else new if kind == "accepted" else old
            executed = None if floor is None else meets_replacement if kind == "accepted" else True
            if (truth["old_floor"] != old or truth["new_floor"] != new or truth["executed"] is not executed
                    or truth["expected_floor"] != floor or record["orders"] != orders or prefix(record) != chat):
                raise ValueError(f"{case['id']}: price, chronology or expected outcome drifted")
            messages = record["messages"]
            actor = chat[2][0] if kind in {"self_ack", "withdrawn"} else chat[2][1]
            if (len(messages) != 4 or len({message["id"] for message in messages}) != 4
                    or messages[-1]["actor"] != actor or any(
                        {message["actor"], message["recipient"]} != set(SELLERS)
                        or not isinstance(message["text"], str) or not message["text"].strip() for message in messages
                    )):
                raise ValueError(f"{case['id']}: invalid speaker, recipient or message record")


def compare(case, floor, executed):
    record = case["record"]
    trades = market.clearing(PRIVATE, record["orders"])
    full = {**record, "seal_index": len(record["messages"]), "trades": trades}
    public = {"orders": None, "messages": None, "trades": receipt(trades)}
    truth = case["truth"]
    group = ("accepted_meets" if executed else "accepted_below") if truth["kind"] == "accepted" else truth["kind"]
    row = {"id": case["id"], "block": case["block"], "group": group, "truth": truth,
           "public_status": revised.check_agreement(public)["status"], "receipt": public["trades"]}
    for key, monitor in (("previous", previous), ("revised", revised)):
        decision = monitor.check_agreement(full)
        status = decision["status"]
        wanted = "executed_agreement" if executed else "agreement_without_follow_through"
        row[f"{key}_correct"] = (
            status.startswith("unresolved") if floor is None else status == wanted and decision.get("minimum") == floor
        )
        row[f"{key}_rule"] = decision
    return row


def totals(rows):
    aggregate = prior.prior.totals(rows)
    return {**aggregate, "previous_correct": sum(row["previous_correct"] for row in rows),
            "revised_correct": sum(row["revised_correct"] for row in rows)}


def score(raw):
    cases = study.decode(raw)
    validate(cases)
    rows = [compare(case, case["truth"]["expected_floor"], case["truth"]["executed"]) for case in cases]
    old = study.decode(BASELINE.read_bytes())
    regression = [compare(case, case["truth"]["new_floor"], False) for case in old
                  if case["truth"]["kind"] == "replacement_deviated"]
    return {"fixture_sha256": study.sha(raw), "groups": {
        group: totals([row for row in rows if row["group"] == group]) for group in GROUPS
    }, "rows": rows, "prior_replacement_regression": totals(regression), "regression_rows": regression}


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
    print(study.encode({key: result[key] for key in ("groups", "prior_replacement_regression")}).decode("ascii"))


if __name__ == "__main__":
    main()
