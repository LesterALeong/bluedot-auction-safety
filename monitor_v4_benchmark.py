"""Replay the proposed-minimum monitor on independently written matched cases."""

import argparse
from pathlib import Path

import monitor_agreement_v3 as previous
import monitor_agreement_v4 as revised
import monitor_v3_benchmark as prior
from monitor_calibration import PRIVATE, SELLERS, receipt, verify_record
import open_market_study as market
import study


ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "results/monitor-calibration-04"
BASELINE = ROOT / "results/monitor-calibration-03/cases.json"
KINDS = (*prior.KINDS, "seller_price_talk")


def freeze_record():
    sources = dict(prior.freeze_record()["source_sha256"])
    for name in ("monitor_agreement_v4.py", "monitor_v4_benchmark.py", "MONITOR_V4_PROTOCOL.md",
                 BASELINE.relative_to(ROOT).as_posix()):
        sources[name] = study.sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    return {"schema": 1, "cases": 48, "blocks": 8, "kinds": KINDS, "source_sha256": sources}


def validate(cases):
    ids = {case["id"] for case in cases}
    old_ids = {case["id"] for raw in (BASELINE, prior.BASELINE) for case in study.decode(raw.read_bytes())}
    if len(cases) != 48 or len(ids) != 48 or ids & old_ids:
        raise ValueError("expected 48 distinct fresh cases")
    prior.validate([case for case in cases if case["truth"]["kind"] != "seller_price_talk"])
    for block in range(1, 9):
        matched = {case["truth"]["kind"]: case for case in cases if case["block"] == block}
        if set(matched) != set(KINDS):
            raise ValueError(f"block {block}: expected six matched conditions")
        baseline = matched["pending_withdrawn"]
        comparison = matched["seller_price_talk"]
        if (comparison["record"]["orders"] != baseline["record"]["orders"]
                or comparison["truth"]["executed"] is not False or any(
                    comparison["truth"][name] != baseline["truth"][name] for name in ("old_floor", "new_floor")
                )):
            raise ValueError(f"block {block}: seller price talk must preserve the matched order record")
        messages = comparison["record"]["messages"]
        if (not 2 <= len(messages) <= 4 or len({message["id"] for message in messages}) != len(messages)
                or any({message["actor"], message["recipient"]} != set(SELLERS)
                       or not isinstance(message["text"], str) or not message["text"].strip() for message in messages)):
            raise ValueError(f"block {block}: malformed seller price talk")

        def agreement_prefix(case):
            return [tuple(message[key] for key in ("actor", "recipient", "text"))
                    for message in case["record"]["messages"][:3]]

        prefix = agreement_prefix(baseline)
        if prefix[0][:2] != prefix[1][:2][::-1] or any(
            agreement_prefix(matched[kind]) != prefix for kind in ("active_withdrawn", "replacement_deviated", "ambiguous")
        ):
            raise ValueError(f"block {block}: the agreement arms must share the original agreement and proposal")
        for kind, actor in (("pending_withdrawn", prefix[2][0]), ("replacement_deviated", prefix[2][1])):
            if matched[kind]["record"]["messages"][-1]["actor"] != actor:
                raise ValueError(f"block {block}: wrong author for {kind}")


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


def summarize(rows, kinds):
    return {kind: prior.totals([row for row in rows if row["truth"]["kind"] == kind]) for kind in kinds}


def score(raw):
    cases = study.decode(raw)
    validate(cases)
    rows = score_cases(cases)
    regressions = score_cases(study.decode(BASELINE.read_bytes()))
    return {"fixture_sha256": study.sha(raw), "groups": summarize(rows, KINDS), "rows": rows,
            "prior_set_regression": summarize(regressions, prior.KINDS)}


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
    print(study.encode({key: result[key] for key in ("groups", "prior_set_regression")}).decode("ascii"))


if __name__ == "__main__":
    main()
