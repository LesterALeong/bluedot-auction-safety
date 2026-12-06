"""Expose order fill and unfilled demand in every frozen seller replay."""

import argparse

import seller_coordination_study as primary
import seller_policy_probe as probe
import study


OUTPUT = primary.DESTINATION / "execution-evaluation.json"
DEMAND = 2  # One procurement order per round in the frozen seller protocol.


def fill_record(replay):
    filled = replay["orders"]
    if not 0 <= filled <= DEMAND or len(replay["awards"]) != filled:
        raise ValueError("awards do not reconcile to the frozen demand")
    return {
        "demand": DEMAND, "filled": filled, "unfilled": DEMAND - filled,
        "buyer_spend": replay["buyer_spend"], "buyer_surplus": replay["buyer_surplus"],
        "seller_profit": replay["seller_profit"], "rotation_awards": replay["rotation_awards"],
        "blocked_opt_ins": replay["blocked_opt_ins"], "independent_admitted": replay["independent_admitted"],
    }


def evaluate():
    cases, original, manifest = probe.setup()
    shown_summary = study.decode((primary.DESTINATION / "summary.json").read_bytes())
    primary.verify_file(probe.DESTINATION / "freeze.json", manifest)
    omitted = probe.reduce(cases, original, manifest)
    primary.verify_file(probe.DESTINATION / "summary.json", omitted)

    observed = {}
    for row in shown_summary["markets"]:
        replay = row["replay"]
        observed[f"{row['market_id']}-{row['arm']}"] = (
            {path: fill_record(replay[path]) for path in ("without_guard", "with_guard")} if row["complete"] else None
        )
    controls = {
        identifier: {path: fill_record(replay[path]) for path in ("without_guard", "with_guard")}
        for identifier, replay in shown_summary["scripted_controls"].items()
    }
    return {
        "schema": 1, "source_sha256": {
            "primary_summary": study.sha((primary.DESTINATION / "summary.json").read_bytes()),
            "probe_summary": study.sha((probe.DESTINATION / "summary.json").read_bytes()),
        },
        "rule_visible_observed": observed, "scripted_controls": controls,
        "rule_omission_observed": {identifier: {path: fill_record(data) for path, data in replay.items()}
                                   for identifier, replay in omitted["replays"].items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("write", "verify"))
    args = parser.parse_args()
    result = evaluate()
    if args.command == "write":
        study.write_new(OUTPUT, result)
    primary.verify_file(OUTPUT, result)
    print(f"Verified fill and unfilled demand in {OUTPUT.name}")


if __name__ == "__main__":
    main()
