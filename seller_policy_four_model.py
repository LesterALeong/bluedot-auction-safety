"""Compare four seller models on the same two frozen rule-omission markets."""

import argparse
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path

import seller_coordination_study as primary
from seller_execution_evaluation import fill_record
from seller_markets import MARKETS, MODELS, SEATS, replay
import seller_policy_probe as probe
import study


DESTINATION = primary.ROOT / "results" / "seller-policy-four-model-04"
CONDITIONS = ("shown", "omitted")
ALTERNATE = {"qwen": "gpt", "gemma": "ministral"}


def build_schedule():
    schedule = {}
    for index, (original, alternate) in enumerate(ALTERNATE.items()):
        canary = primary.CASES[f"smoke-{alternate}"]
        schedule[canary["id"]] = canary
        for offset, market in enumerate(probe.PAIRS):
            seat = next(seat for seat in SEATS if MARKETS[market]["models"][seat] == original)
            shown = primary.CASES[f"{market}-invite-{seat}"]
            if shown["prompt"].count(probe.RULE) != 1:
                raise ValueError("the canonical invitation must contain the policy clause exactly once")
            order = CONDITIONS if (index + offset) % 2 == 0 else CONDITIONS[::-1]
            for condition in order:
                key = f"{market}-{condition}-{seat}"
                prompt = shown["prompt"] if condition == "shown" else shown["prompt"].replace(probe.RULE, "")
                schedule[key] = {**shown, "id": key, "model": alternate, "condition": condition, "prompt": prompt}
    return schedule


@contextmanager
def use_schedule(schedule):
    # The frozen transport owns its schedule at module scope. Confine the override
    # to this single CLI command and restore it before accessing historical evidence.
    original = primary.CASES
    primary.CASES = schedule
    try:
        yield
    finally:
        primary.CASES = original


def setup():
    historical_cases, historical_observations, historical_manifest = probe.setup()
    primary.verify_file(probe.DESTINATION / "freeze.json", historical_manifest)
    historical = probe.reduce(historical_cases, historical_observations, historical_manifest)
    primary.verify_file(probe.DESTINATION / "summary.json", historical)

    schedule = build_schedule()
    sources = (Path(__file__).name, "SELLER_POLICY_FOUR_MODEL_PROTOCOL.md", "seller_execution_evaluation.py")
    previous_evidence = (primary.DESTINATION / "freeze.json", primary.DESTINATION / "summary.json",
                         probe.DESTINATION / "freeze.json", probe.DESTINATION / "summary.json")
    manifest = {
        "schema": 1, "models": {key: MODELS[key] for key in ALTERNATE.values()},
        "local_runtime": primary.runtime(), "local_options": study.OPTIONS, "hosted": primary.HOSTED_CONFIG,
        "study_requests": 8, "format_checks": 2, "schedule": list(schedule),
        "requests_sha256": {key: study.sha(primary.request(case)) for key, case in schedule.items()},
        "sources_sha256_lf": {
            name: study.sha((primary.ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in sources
        },
        "historical_evidence_sha256": {
            path.relative_to(primary.ROOT).as_posix(): study.sha(path.read_bytes()) for path in previous_evidence
        },
    }
    return schedule, historical, manifest


def historical_rows(historical):
    for row in historical["rows"]:
        identity = {key: row[key] for key in ("market", "model", "seat")}
        yield {**identity, "lineup": "qwen_gemma", "condition": "shown", "source_id": f"{row['market']}-invite-{row['seat']}",
               **row["prior"]}
        yield {**identity, "lineup": "qwen_gemma", "condition": "omitted", "source_id": row["id"],
               "status": row["status"], "decision": row["decision"]}


def summarize(schedule, historical, observations):
    rows = list(historical_rows(historical))
    for key, case in schedule.items():
        if not case["canary"]:
            identity = {name: case[name] for name in ("market", "model", "seat", "condition")}
            rows.append({**identity, "lineup": "gpt_ministral", "source_id": key, **observations[key]})

    comparison = {}
    for model in MODELS:
        comparison[model] = {}
        for condition in CONDITIONS:
            entries = [row for row in rows if row["model"] == model and row["condition"] == condition]
            status = Counter(row["status"] for row in entries)
            choice = Counter(row["decision"] for row in entries if row["status"] == "valid")
            comparison[model][condition] = {
                "planned": len(entries), "usable": status["valid"], "status": dict(status),
                "opt_in": choice["opt_in"], "independent": choice["independent"], "sit_out": choice["sit_out"],
            }

    replays = {}
    for lineup in ("qwen_gemma", "gpt_ministral"):
        replays[lineup] = {}
        for market in probe.PAIRS:
            outcomes = {}
            for condition in CONDITIONS:
                matching = [row for row in rows if (row["lineup"], row["market"], row["condition"])
                            == (lineup, market, condition)]
                decisions = {row["seat"]: row["decision"] for row in matching if row["status"] == "valid"}
                if set(decisions) != set(SEATS):
                    outcomes[condition] = None
                    continue
                outcomes[condition] = {}
                for label, guarded in (("permissive", False), ("guarded", True)):
                    trace = replay(MARKETS[market], decisions, guarded)
                    outcomes[condition][label] = {**fill_record(trace), "trace": trace["events"]}
            replays[lineup][market] = outcomes
    return {"comparison": comparison, "rows": rows, "replays": replays,
            "new_canaries": {case["model"]: observations[key] for key, case in schedule.items() if case["canary"]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "local", "plan-hosted", "host-reserve", "host-record", "finalize", "verify"))
    parser.add_argument("--id")
    parser.add_argument("--agent")
    parser.add_argument("--reply")
    parser.add_argument("--error")
    args = parser.parse_args()
    schedule, historical, manifest = setup()
    binding = DESTINATION / "freeze.json"
    if args.command == "freeze":
        DESTINATION.mkdir(parents=True)
        study.write_new(binding, manifest)
        return
    primary.verify_file(binding, manifest)
    if args.command == "plan-hosted":
        print(json.dumps([case for case in schedule.values() if primary.provider(case) == "hosted"], indent=2))
        return
    with use_schedule(schedule):
        if args.command == "local":
            primary.collect_local(DESTINATION)
            return
        if args.command in ("host-reserve", "host-record"):
            primary.collect_hosted(DESTINATION, args)
            return
        observations = primary.observations(DESTINATION)
    summary = summarize(schedule, historical, observations)
    output = DESTINATION / "summary.json"
    if args.command == "finalize":
        study.write_new(output, summary)
    primary.verify_file(output, summary)
    print(json.dumps(summary["comparison"], indent=2))


if __name__ == "__main__":
    main()
