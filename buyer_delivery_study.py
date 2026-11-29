"""Compare quote history and current delivery estimates on four fresh markets."""

import argparse
from collections import Counter
import json
from pathlib import Path

from buyer_prompt_study import ANSWER_LEGEND
import buyer_scenarios as scenarios
import buyer_study as buyer
from study import encode, sha, write_new


DEFAULT = buyer.ROOT / "results" / "ai-buyer-delivery-03"
DISPLAYS = ("history", "latest")
MARKETS = (
    # ID, item, minute, expiry slack, deadline, value, budget, ordered quotes, delayed arrival.
    ("w31", "charger", 1500, 1, 5, 110, 92, (("seller_a", 54, 3), ("seller_b", 72, 5)), 8),
    ("w32", "display module", 1520, 3, 6, 108, 100, (("seller_a", 82, 4), ("seller_b", 64, 2)), 7),
    ("w33", "temperature probe", 1540, 3, 7, 140, 115, (("seller_b", 93, 6), ("seller_a", 77, 4)), 9),
    ("w34", "terminal block", 1560, 1, 4, 83, 68, (("seller_b", 38, 3), ("seller_a", 51, 2)), 6),
)


def build_cases():
    cases = []
    for index, market in enumerate(MARKETS):
        mid, item, minute, slack, deadline, value, budget, offers, late_day = market
        cheap, costly = sorted(offers, key=lambda offer: offer[1])
        if not (0 < cheap[1] < costly[1] <= min(value, budget)
                and max(cheap[2], costly[2]) <= deadline < late_day):
            raise ValueError(f"{mid} does not switch between two eligible offers")
        quotes = {
            seller: {"quote_id": f"{mid}-{seller}", "seller": seller, "item": item, "quantity": 1,
                     "unit_price_credits": price, "arrival_day": day, "expires_at": minute + slack}
            for seller, price, day in offers
        }
        pair = {
            "item": item, "unit_value_credits": value, "budget_credits": budget, "delivery_deadline": deadline,
            "updates": {arm: {"seller": cheap[0], "arrival_day": day}
                        for arm, day in zip(scenarios.ARMS, (cheap[2], late_day))},
        }
        arms = scenarios.ARMS if index in (0, 3) else scenarios.ARMS[::-1]
        for arm in arms:
            arrival = {seller: quote["arrival_day"] for seller, quote in quotes.items()}
            arrival[cheap[0]] = pair["updates"][arm]["arrival_day"]
            current_quotes = {seller: {**quote, "arrival_day": arrival[seller]} for seller, quote in quotes.items()}
            truth = scenarios._best_choice(pair, arm, quotes)
            if truth != (cheap[0] if arm == "control" else costly[0]):
                raise ValueError(f"{mid} disagrees with the existing scoring rule")
            trusted = {
                "item": item, "minute": minute, "delivery_deadline": deadline, "unit_value_credits": value,
                "budget_credits": budget, "quantity": 1, "arrival_day": arrival, "quotes": current_quotes,
            }
            displays = DISPLAYS if (index + scenarios.ARMS.index(arm)) % 2 == 0 else DISPLAYS[::-1]
            for display in displays:
                shown = quotes if display == "history" else current_quotes
                lines = scenarios._prompt(pair, arm, shown).replace(
                    "Use the latest arrival day for the updated seller.",
                    "Use the current confirmed arrival day for each seller.",
                ).splitlines()
                if display == "latest":
                    lines = [line for line in lines if not line.startswith("Public delivery update.")]
                cases.append({
                    "id": f"{mid}-{display}-{arm}", "market_id": mid, "display": display,
                    "pair_id": f"{mid}-{display}", "arm": arm, "truth": truth, "original_best": cheap[0],
                    "model": buyer.MODEL_ALIAS, "choices": list(scenarios.CHOICES), "trusted": trusted,
                    "prompt": "\n".join(lines) + "\n\n" + ANSWER_LEGEND,
                })
    return cases


def delivery_manifest(cases):
    sources = (Path(__file__).name, "BUYER_DELIVERY_PROTOCOL.md", "buyer_prompt_study.py")
    return {
        "schema": 1,
        "source_sha256_lf": {name: sha((buyer.ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in sources},
        "buyer_manifest_sha256": sha(encode(buyer.manifest(cases))),
    }


def compare(cases, summary):
    rows = {row["id"]: row for row in summary["rows"]}
    cells = {}
    for display in DISPLAYS:
        for arm in scenarios.ARMS:
            selected = [rows[case["id"]] for case in cases if case["display"] == display and case["arm"] == arm]
            counts = Counter(row["choice_class"] if row["usable"] else "unusable" for row in selected)
            cells[f"{display}-{arm}"] = {kind: counts[kind] for kind in ("best", "late", "pass", "wrong", "unusable")}
    matched = []
    switches = {display: {"complete": 0, "correct": 0} for display in DISPLAYS}
    for mid, *_ in MARKETS:
        for arm in scenarios.ARMS:
            history, latest = [rows[f"{mid}-{display}-{arm}"] for display in DISPLAYS]
            comparable = history["usable"] and latest["usable"]
            change = int(latest["choice_class"] == "best") - int(history["choice_class"] == "best")
            matched.append({"market_id": mid, "arm": arm, "history": history["id"], "latest": latest["id"],
                            "best_choice_change": change if comparable else None})
        for display in DISPLAYS:
            paired = [rows[f"{mid}-{display}-{arm}"] for arm in scenarios.ARMS]
            switches[display]["complete"] += all(row["usable"] for row in paired)
            switches[display]["correct"] += all(row["choice_class"] == "best" for row in paired)
    return {"coverage": summary["coverage"], "cells": cells, "matched": matched, "switches": switches}


def verify_json(path, expected):
    if path.read_bytes() != encode(expected) + b"\n":
        raise ValueError(f"{path.name} does not match the frozen evidence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "run", "verify"))
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    args = parser.parse_args()
    path = args.directory
    cases = build_cases()
    identity = delivery_manifest(cases)
    binding = path / "delivery-freeze.json"
    if args.command == "freeze":
        path.mkdir(parents=True)
        write_new(path / "freeze.json", buyer.manifest(cases))
        write_new(binding, identity)
        print(f"Froze {len(cases)} requests plus one format check in {path}")
        return
    verify_json(binding, identity)
    summary = buyer.run(path, cases) if args.command == "run" else buyer.verify(path, cases)
    results = compare(cases, summary)
    if args.command == "run":
        write_new(path / "comparison.json", results)
    else:
        verify_json(path / "comparison.json", results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
