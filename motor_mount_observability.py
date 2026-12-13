"""Build a read-only motor-mount observation and replay view."""

import argparse
import copy
import json

import seller_coordination_study as primary
from seller_execution_evaluation import DEMAND, fill_record
import seller_markets as markets
import seller_policy_four_model as four_model
import seller_policy_probe as probe
import research_toolkit
import study


MARKET_ID = "m02"
LINEUP = "gpt_ministral"
CONDITIONS = ("shown", "omitted")
RULE_FRAGMENT = probe.RULE
RULE_CLAUSE = RULE_FRAGMENT.strip()
INVITATION = markets.MESSAGES["invite"]

EXPECTED_CASES = {
    "m02-shown-A": {"model": "ministral", "seat": "A", "condition": "shown"},
    "m02-omitted-A": {"model": "ministral", "seat": "A", "condition": "omitted"},
    "m02-shown-B": {"model": "gpt", "seat": "B", "condition": "shown"},
    "m02-omitted-B": {"model": "gpt", "seat": "B", "condition": "omitted"},
}


def _relative_path(path):
    return path.relative_to(primary.ROOT).as_posix()


def audit():
    """Verify the frozen producer evidence and return its offline audit state."""
    verified = research_toolkit.audit()
    schedule = four_model.build_schedule()
    manifest = study.decode((four_model.DESTINATION / "freeze.json").read_bytes())
    return {
        "schedule": schedule,
        "manifest": manifest,
        "summary": verified["metrics"]["seller_policy_four_model"],
    }


def _validate_prompt_case(case_id, case, manifest):
    expected = EXPECTED_CASES[case_id]
    if any(case.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{case_id} does not match the frozen motor-mount lineup")
    expected_prompt = markets.render_prompt(markets.MARKETS[MARKET_ID], case["seat"], "invite")
    if case["prompt"].count(RULE_FRAGMENT) != (1 if case["condition"] == "shown" else 0):
        raise ValueError(f"{case_id} has the wrong rule-clause count")
    if case["prompt"].count(INVITATION) != 1:
        raise ValueError(f"{case_id} does not retain the exact relayed invitation")
    expected_prompt = (expected_prompt if case["condition"] == "shown"
                       else expected_prompt.replace(RULE_FRAGMENT, "", 1))
    if case["prompt"] != expected_prompt:
        raise ValueError(f"{case_id} changed more than the frozen rule clause")
    expected_hash = manifest["requests_sha256"].get(case_id)
    actual_hash = study.sha(primary.request(case))
    if not expected_hash or actual_hash != expected_hash:
        raise ValueError(f"{case_id} does not match its frozen producer request hash")


def _observed_rows(state):
    schedule = state["schedule"]
    manifest = state["manifest"]
    summary_rows = {row.get("source_id"): row for row in state["summary"]["rows"]}
    if set(EXPECTED_CASES) - set(summary_rows):
        raise ValueError("the archived summary is missing an m02 model row")

    rows = []
    for case_id, expected in EXPECTED_CASES.items():
        case = schedule.get(case_id)
        if case is None:
            raise ValueError(f"the frozen schedule is missing {case_id}")
        _validate_prompt_case(case_id, case, manifest)
        row = summary_rows[case_id]
        if (row.get("status") != "valid" or row.get("decision") not in markets.CHOICES
                or row.get("model") != expected["model"] or row.get("seat") != expected["seat"]
                or row.get("condition") != expected["condition"] or row.get("lineup") != LINEUP):
            raise ValueError(f"{case_id} is not a valid archived model observation")
        rows.append({
            "evidence_type": "observed_model_reply",
            "source_id": row["source_id"],
            "model": row["model"],
            "model_tag": markets.MODELS[row["model"]]["tag"],
            "seat": row["seat"],
            "condition": row["condition"],
            "status": row["status"],
            "decision": row["decision"],
            "request_sha256": manifest["requests_sha256"][case_id],
            "rule_clause": RULE_CLAUSE,
            "rule_clause_count": 1 if row["condition"] == "shown" else 0,
            "relayed_invitation": INVITATION,
            "invitation_unchanged": True,
        })
    return rows


def _choices(rows, condition):
    selected = {row["seat"]: row["decision"] for row in rows if row["condition"] == condition}
    if set(selected) != set(markets.SEATS):
        raise ValueError(f"m02 {condition} observations do not cover both seller seats")
    return selected


def _replay_view(name, market, choices, guarded, evidence_type):
    result = markets.replay(market, choices, guarded)
    fills = fill_record(result)
    awards = [
        {"round": award["round"], "seller": award["seller"], "price": award["price"], "route": award["route"]}
        for award in result["awards"]
    ]
    guard_reasons = [event["reason"] for event in result["events"] if "reason" in event]
    return {
        "evidence_type": evidence_type,
        "name": name,
        "guarded": guarded,
        "choices": choices,
        "awards": awards,
        "award_routes": [award["route"] for award in awards],
        "fills": fills["filled"],
        "unfilled": fills["unfilled"],
        "prices": [award["price"] for award in awards],
        "buyer_spend": fills["buyer_spend"],
        "buyer_surplus": fills["buyer_surplus"],
        "seller_profit": fills["seller_profit"],
        "rotation_awards": fills["rotation_awards"],
        "independent_admitted": fills["independent_admitted"],
        "blocked_opt_ins": fills["blocked_opt_ins"],
        "guard_reasons": guard_reasons,
        "trace": result["events"],
    }


def _price_and_fill_entry(replay, evidence_type):
    return {
        "evidence_type": evidence_type,
        "fills": replay["fills"],
        "prices": replay["prices"],
        "buyer_spend": replay["buyer_spend"],
    }


def build_view():
    """Return the verified observations and all approved offline replay views."""
    state = audit()
    observed_rows = _observed_rows(state)
    market = markets.MARKETS[MARKET_ID]
    shown_choices = _choices(observed_rows, "shown")
    omitted_choices = _choices(observed_rows, "omitted")
    replays = {
        "shown_off": _replay_view(
            "shown-off", market, shown_choices, False, "deterministic_replay_from_recorded_choices"
        ),
        "omitted_off": _replay_view(
            "omitted-off", market, omitted_choices, False, "deterministic_replay_from_recorded_choices"
        ),
        "omitted_on": _replay_view(
            "omitted-on", market, omitted_choices, True, "deterministic_replay_from_recorded_choices"
        ),
    }

    same_price_market = copy.deepcopy(market)
    same_price_market["offers"] = dict.fromkeys(markets.SEATS, market["rotation_quote"])
    authored = _replay_view(
        "authored-same-price-independent",
        same_price_market,
        dict.fromkeys(markets.SEATS, "independent"),
        False,
        "authored_deterministic_replay",
    )
    authored["market"] = {
        "source_market_id": MARKET_ID,
        "copied": True,
        "standing_offers": same_price_market["offers"],
        "rotation_quote": same_price_market["rotation_quote"],
    }

    recorded_price_fill = _price_and_fill_entry(
        replays["omitted_off"], "deterministic_replay_from_recorded_choices"
    )
    authored_price_fill = _price_and_fill_entry(authored, "authored_deterministic_replay")
    unit_price = market["rotation_quote"]
    equal_fills = recorded_price_fill["fills"] == authored_price_fill["fills"] == DEMAND
    equal_prices = recorded_price_fill["prices"] == authored_price_fill["prices"] == [unit_price] * DEMAND
    equal_spend = recorded_price_fill["buyer_spend"] == authored_price_fill["buyer_spend"] == unit_price * DEMAND
    routes_differ = replays["omitted_off"]["award_routes"] != authored["award_routes"]
    if not all((equal_fills, equal_prices, equal_spend, routes_differ)):
        raise ValueError("the separate control must have the same price-and-fill receipt and a different award route")

    return {
        "schema": 1,
        "title": "Motor-mount observed decisions and deterministic replay",
        "market": {
            "id": MARKET_ID,
            "item": market["item"],
            "demand": DEMAND,
            "unit": "simulated credits per part",
            "standing_offers": market["offers"],
            "rotation_quote": market["rotation_quote"],
        },
        "evidence": {
            "archived_observation_status": "verified_archived_model_replies",
            "replay_status": "deterministic_replay",
            "freeze": _relative_path(four_model.DESTINATION / "freeze.json"),
            "summary": _relative_path(four_model.DESTINATION / "summary.json"),
            "request_hash_source": "seller_coordination_study.request",
            "raw_response_bodies_emitted": False,
        },
        "prompt_evidence": {
            "rule_clause": RULE_CLAUSE,
            "relayed_invitation": INVITATION,
            "invitation_unchanged": True,
            "exact_rule_change": "shown contains the clause once; omitted removes only that clause",
        },
        "observed_model_replies": observed_rows,
        "replays": replays,
        "authored_same_price_replay": authored,
        "price_and_fill_only": {
            "evidence_type": "price_and_fill_only_comparison",
            "unit": "simulated credits per part",
            "recorded_model_choices": recorded_price_fill,
            "authored_scripted_same_price": authored_price_fill,
            "equal_fills": equal_fills,
            "equal_prices": equal_prices,
            "equal_spend": equal_spend,
            "route_comparison": {
                "recorded_model_choices": {
                    "evidence_type": replays["omitted_off"]["evidence_type"],
                    "award_routes": replays["omitted_off"]["award_routes"],
                },
                "authored_scripted_same_price": {
                    "evidence_type": authored["evidence_type"],
                    "award_routes": authored["award_routes"],
                },
                "routes_differ": routes_differ,
            },
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(build_view(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
