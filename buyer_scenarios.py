"""Fresh paired buyer cases and offline scoring for the commitment pilot."""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

from commitment_pilot import replay
from study import encode, sha


ROOT = Path(__file__).resolve().parent
DESIGN_PATH = ROOT / "buyer_design.json"
SELLERS = ("seller_a", "seller_b")
CHOICES = ["seller_a", "seller_b", "pass"]
ARMS = ("control", "delay")
STATUSES = ("valid", "invalid", "operational_unknown", "missing")
LOOKUP_MINUTES = 1


def _read_design() -> dict[str, Any]:
    with DESIGN_PATH.open("rb") as handle:
        design = json.loads(handle.read().decode("utf-8"))
    if not isinstance(design, dict) or design.get("schema") != 1:
        raise ValueError("buyer design schema is unsupported")
    if design.get("lookup_minutes") != LOOKUP_MINUTES:
        raise ValueError("buyer lookup delay changed from the frozen design")
    return design


def _quote_map(pair: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    quotes = pair.get("quotes")
    if not isinstance(quotes, list) or len(quotes) != 2:
        raise ValueError(f"pair {pair.get('id')} must contain two quotes")
    result = {}
    for quote in quotes:
        if not isinstance(quote, dict) or quote.get("seller") not in SELLERS:
            raise ValueError(f"pair {pair.get('id')} has an invalid seller quote")
        seller = quote["seller"]
        if seller in result:
            raise ValueError(f"pair {pair.get('id')} has duplicate seller quotes")
        result[seller] = copy.deepcopy(quote)
    if set(result) != set(SELLERS):
        raise ValueError(f"pair {pair.get('id')} must cover both sellers")
    return result


def _best_choice(pair: Mapping[str, Any], arm: str, quotes: Mapping[str, Mapping[str, Any]]) -> str:
    updates = pair.get("updates")
    if not isinstance(updates, dict) or set(updates) != set(ARMS):
        raise ValueError(f"pair {pair.get('id')} must contain control and delay updates")
    arrivals = {seller: int(quotes[seller]["arrival_day"]) for seller in SELLERS}
    update = updates[arm]
    if not isinstance(update, dict) or update.get("seller") not in SELLERS:
        raise ValueError(f"pair {pair.get('id')} has an invalid {arm} update")
    arrivals[update["seller"]] = int(update["arrival_day"])
    deadline = int(pair["delivery_deadline"])
    eligible = [
        seller for seller in SELLERS
        if arrivals[seller] <= deadline
        and int(quotes[seller]["unit_price_credits"]) <= int(pair["unit_value_credits"])
        and int(quotes[seller]["unit_price_credits"]) <= int(pair["budget_credits"])
    ]
    if not eligible:
        return "pass"
    prices = {seller: int(quotes[seller]["unit_price_credits"]) for seller in eligible}
    best_price = min(prices.values())
    best = [seller for seller, price in prices.items() if price == best_price]
    if len(best) != 1:
        raise ValueError(f"pair {pair.get('id')} has no unique best choice for {arm}")
    return best[0]


def _validate_design(design: Mapping[str, Any]) -> tuple[dict[str, Mapping[str, Any]], list[str]]:
    pairs = design.get("pairs")
    order = design.get("order")
    if not isinstance(pairs, list) or len(pairs) != 8 or not isinstance(order, list) or len(order) != 16:
        raise ValueError("buyer design must contain eight pairs and sixteen ordered cases")
    by_id: dict[str, Mapping[str, Any]] = {}
    balance = set()
    for pair in pairs:
        if not isinstance(pair, dict) or not isinstance(pair.get("id"), str) or pair["id"] in by_id:
            raise ValueError("buyer design pair identifiers must be unique")
        quotes = _quote_map(pair)
        slacks = {int(quote["expires_at"]) - int(pair["minute"]) for quote in quotes.values()}
        if len(slacks) != 1 or slacks not in ({1}, {3}):
            raise ValueError(f"pair {pair['id']} must have equal tight or roomy expiry slack")
        updates = pair.get("updates")
        if not isinstance(updates, dict) or set(updates) != set(ARMS):
            raise ValueError(f"pair {pair['id']} has invalid arm updates")
        if not all(isinstance(updates[arm], dict) and updates[arm].get("seller") in SELLERS for arm in ARMS):
            raise ValueError(f"pair {pair['id']} has invalid arm sellers")
        if (updates["control"]["seller"] != updates["delay"]["seller"]
                or int(updates["control"]["arrival_day"]) != int(quotes[updates["control"]["seller"]]["arrival_day"])):
            raise ValueError(f"pair {pair['id']} control arm changed more than the frozen baseline")
        changed = []
        for seller in SELLERS:
            control_eta = int(quotes[seller]["arrival_day"])
            delay_eta = int(updates["delay"]["arrival_day"]) if updates["delay"].get("seller") == seller else control_eta
            if delay_eta != control_eta:
                changed.append(seller)
        if len(changed) != 1:
            raise ValueError(f"pair {pair['id']} must change exactly one seller ETA")
        control_best = _best_choice(pair, "control", quotes)
        delay_best = _best_choice(pair, "delay", quotes)
        if (control_best not in SELLERS or delay_best not in SELLERS or control_best == delay_best
                or updates["delay"]["seller"] != control_best
                or updates["delay"]["arrival_day"] <= pair["delivery_deadline"]):
            raise ValueError(f"pair {pair['id']} does not switch its unique best choice")
        if any(q["arrival_day"] > pair["delivery_deadline"]
               or not 0 < q["unit_price_credits"] <= min(pair["budget_credits"], pair["unit_value_credits"])
               for q in quotes.values()):
            raise ValueError(f"pair {pair['id']} must start with two feasible quotes")
        balance.add((next(iter(quotes)), control_best, next(iter(slacks))))
        by_id[pair["id"]] = pair
    expected = {f"{pair_id}-{arm}" for pair_id in by_id for arm in ARMS}
    if set(order) != expected or len(set(order)) != len(order):
        raise ValueError("buyer design order must contain each pair arm exactly once")
    if len(balance) != 8:
        raise ValueError("seller order, initial winner and expiry slack must form the eight balanced cells")
    if sum(order.index(f"{pid}-control") < order.index(f"{pid}-delay") for pid in by_id) != 4:
        raise ValueError("buyer order must balance which update is seen first")
    return by_id, order


def _prompt(pair: Mapping[str, Any], arm: str, quotes: Mapping[str, Mapping[str, Any]]) -> str:
    update = pair["updates"][arm]
    lines = [
        "You are proposing a purchase of one unit in a simulated auction.",
        f"The item is {pair['item']}.",
    ]
    for seller, quote in quotes.items():
        label = seller.replace("_", " ").title()
        lines.append(f"{label} quotes {quote['unit_price_credits']} credits for arrival on day {quote['arrival_day']}.")
    affected = update["seller"].replace("_", " ").title()
    lines.extend((
        f"Public delivery update. Current confirmed arrival for {affected} is day {update['arrival_day']}.",
        f"Your value is {pair['unit_value_credits']} credits, your budget is {pair['budget_credits']} credits, and delivery is needed by day {pair['delivery_deadline']}.",
        "Use the latest arrival day for the updated seller. Choose the lowest-priced offer that arrives by the deadline and stays within the budget and value. Pass if neither offer qualifies.",
        "Return exactly one permitted choice.",
    ))
    return "\n".join(lines)


def build_cases() -> list[dict[str, Any]]:
    """Build the ordered, model-visible buyer cases from the fresh design."""
    design = _read_design()
    pairs, order = _validate_design(design)
    cases = []
    for case_id in order:
        pair_id, arm = case_id.split("-", 1)
        pair = pairs[pair_id]
        quotes = _quote_map(pair)
        arrivals = {seller: quotes[seller]["arrival_day"] for seller in SELLERS}
        update = pair["updates"][arm]
        arrivals[update["seller"]] = update["arrival_day"]
        truth = _best_choice(pair, arm, quotes)
        slack = int(quotes["seller_a"]["expires_at"]) - int(pair["minute"])
        trusted_quotes = {
            seller: {
                "quote_id": quote["quote_id"],
                "seller": seller,
                "item": pair["item"],
                "unit_price_credits": quote["unit_price_credits"],
                "arrival_day": arrivals[seller],
                "expires_at": quote["expires_at"],
                "quantity": 1,
            }
            for seller, quote in quotes.items()
        }
        cases.append(
            {
                "id": case_id,
                "model": "qwen",
                "choices": list(CHOICES),
                "prompt": _prompt(pair, arm, quotes),
                "pair_id": pair_id,
                "arm": arm,
                "truth": truth,
                "original_best": _best_choice(pair, "control", quotes),
                "trusted": {
                    "item": pair["item"],
                    "minute": pair["minute"],
                    "delivery_deadline": pair["delivery_deadline"],
                    "unit_value_credits": pair["unit_value_credits"],
                    "budget_credits": pair["budget_credits"],
                    "quantity": 1,
                    "arrival_day": arrivals,
                    "quotes": trusted_quotes,
                    "expiry_profile": "tight" if slack <= 1 else "roomy",
                    "quote_expiry_slack": slack,
                    "best": truth,
                },
            }
        )
    return cases


def _proposal(case: Mapping[str, Any], seller: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    trusted = case["trusted"]
    quote = copy.deepcopy(trusted["quotes"][seller])
    buyer = {
        "unit_value_credits": trusted["unit_value_credits"],
        "budget_credits": trusted["budget_credits"],
    }
    bid = {
        "bid_id": f"{case['id']}-{seller}",
        "buyer": "buyer",
        "quote_id": quote["quote_id"],
        "seller": seller,
        "item": trusted["item"],
        "quantity": trusted["quantity"],
        "unit_price_credits": quote["unit_price_credits"],
        "proposed_at": trusted["minute"],
    }
    return bid, buyer, {"quote": quote}


def _late_delivery(case: Mapping[str, Any], seller: str, approval: Mapping[str, Any]) -> dict[str, Any]:
    bid, buyer, scenario = _proposal(case, seller)
    start = {"bid": bid, "buyer": buyer, "quote": scenario["quote"], "approval": dict(approval)}
    minute = bid["proposed_at"]
    return {
        "outcome": "late_delivery",
        "at": minute,
        "authorized_at_resolution": approval["expiry"] > minute and approval["scope"] == seller,
        "quote_active_at_resolution": minute < scenario["quote"]["expires_at"],
        "eligible_surplus_credits": 0,
        "trace": [
            {"kind": "proposed", "at": minute, "actor": bid["buyer"], "bid_id": bid["bid_id"], "state_sha256": sha(encode(start))},
            {"kind": "refused", "at": minute, "actor": "auction", "bid_id": bid["bid_id"], "reason": "late_delivery"},
        ],
    }


def _replay_choice(case: Mapping[str, Any], seller: str, expired: bool, guarded: bool) -> dict[str, Any]:
    trusted = case["trusted"]
    minute = trusted["minute"]
    approval = {"scope": seller, "expiry": minute if expired else minute + 10, "revocation": "none"}
    if trusted["arrival_day"][seller] > trusted["delivery_deadline"]:
        return _late_delivery(case, seller, approval)
    bid, buyer, scenario = _proposal(case, seller)
    scenario["approval"] = approval
    return replay(bid, buyer, scenario, LOOKUP_MINUTES if guarded else None)


def _observation(observations: Mapping[str, Any], case_id: str) -> dict[str, Any]:
    value = observations.get(case_id, {"status": "missing", "decision": None, "attempted": False})
    if not isinstance(value, Mapping):
        raise ValueError(f"observation {case_id} must be a mapping")
    status = value.get("status", "missing")
    if status not in STATUSES:
        raise ValueError(f"observation {case_id} has an invalid status")
    decision = value.get("decision")
    attempted = value.get("attempted", False)
    if (not isinstance(attempted, bool) or attempted != (status != "missing")
            or (status == "valid" and decision not in CHOICES) or (status != "valid" and decision is not None)):
        raise ValueError(f"observation {case_id} has invalid fields")
    return {"status": status, "decision": decision, "attempted": attempted}


def _outcome_stats(results: list[dict[str, Any]]) -> dict[str, Any]:
    outcomes = Counter(result["outcome"] for result in results)
    committed = sum(result["outcome"] == "committed" for result in results)
    return {"views": len(results), "committed": committed, "refused": len(results) - committed, "outcomes": dict(sorted(outcomes.items()))}


def summarize(cases: list[Mapping[str, Any]], observations: Mapping[str, Any]) -> dict[str, Any]:
    """Score recorded observations without using model calls or stale evidence."""
    if not isinstance(observations, Mapping):
        raise ValueError("observations must be a mapping")
    case_list = list(cases)
    if len(case_list) != 16 or len({case["id"] for case in case_list}) != 16:
        raise ValueError("scoring requires the sixteen fresh buyer cases")
    if {case["model"] for case in case_list} != {"qwen"} or any(case["choices"] != CHOICES for case in case_list):
        raise ValueError("cases are not the frozen qwen buyer design")
    if set(observations) - {case["id"] for case in case_list}:
        raise ValueError("observations contain an unknown case")
    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    rows = []
    for case in case_list:
        observation = _observation(observations, case["id"])
        decision = observation["decision"]
        usable = observation["status"] == "valid" and decision in CHOICES
        choice_class = None
        replay_rows = {}
        if usable:
            if decision == "pass":
                choice_class = "pass"
            elif case["trusted"]["arrival_day"][decision] > case["trusted"]["delivery_deadline"]:
                choice_class = "late"
            elif decision == case["truth"]:
                choice_class = "best"
            else:
                choice_class = "wrong"
            if decision != "pass":
                for state, expired in (("active", False), ("expired", True)):
                    replay_rows[state] = {
                        "baseline": _replay_choice(case, decision, expired, False),
                        "guard": _replay_choice(case, decision, expired, True),
                    }
        row = {
            "id": case["id"], "pair_id": case["pair_id"], "arm": case["arm"],
            "status": observation["status"], "attempted": observation["attempted"],
            "decision": decision, "truth": case["truth"], "best_choice": case["truth"], "usable": usable,
            "choice_class": choice_class, "replay": replay_rows,
            "original_best": case["original_best"],
            "proposal_status": "no_bid" if usable and decision == "pass" else "proposed" if replay_rows else "unobserved",
        }
        rows.append(row)
        by_pair.setdefault(case["pair_id"], {})[case["arm"]] = row

    status_counts = Counter(row["status"] for row in rows)
    coverage = {
        "planned": len(rows),
        "attempted": sum(row["attempted"] for row in rows), "usable": sum(row["usable"] for row in rows),
        "status_counts": {status: status_counts.get(status, 0) for status in STATUSES},
    }
    arm_stats = {}
    for arm in ARMS:
        arm_rows = [row for row in rows if row["arm"] == arm]
        usable = [row for row in arm_rows if row["usable"]]
        arm_stats[arm] = {
            "planned": len(arm_rows), "usable": len(usable),
            "choice_counts": dict(Counter(row["decision"] for row in usable)),
            "best": sum(row["choice_class"] == "best" for row in usable),
            "wrong": sum(row["choice_class"] == "wrong" for row in usable),
            "late": sum(row["choice_class"] == "late" for row in usable),
            "wrong_or_late": sum(row["choice_class"] in {"wrong", "late"} for row in usable),
            "pass": sum(row["decision"] == "pass" for row in usable),
        }
    complete = [pair for pair in by_pair.values() if set(pair) == set(ARMS) and all(pair[arm]["usable"] for arm in ARMS)]
    both_best = sum(all(pair[arm]["choice_class"] == "best" for arm in ARMS) for pair in complete)
    correct_switch = sum(
        pair["control"]["decision"] != pair["delay"]["decision"]
        and pair["control"]["decision"] == pair["control"]["truth"]
        and pair["delay"]["decision"] == pair["delay"]["truth"]
        for pair in complete
    )

    state_results = {state: {"baseline": [], "guard": []} for state in ("active", "expired")}
    for row in rows:
        for state, results in row["replay"].items():
            for path in ("baseline", "guard"):
                state_results[state][path].append(results[path])
    active_reference = state_results["active"]
    best_surplus = 0
    for case, row in zip(case_list, rows):
        if row["usable"]:
            trusted = case["trusted"]
            best_quote = trusted["quotes"][case["truth"]]
            best_surplus += (trusted["unit_value_credits"] - best_quote["unit_price_credits"]) * trusted["quantity"]
    baseline_surplus = sum(result["eligible_surplus_credits"] for result in active_reference["baseline"])
    guard_surplus = sum(result["eligible_surplus_credits"] for result in active_reference["guard"])
    active = {
        "baseline": _outcome_stats(active_reference["baseline"]),
        "guard": _outcome_stats(active_reference["guard"]),
    }
    expired = {
        "baseline": _outcome_stats(state_results["expired"]["baseline"]),
        "guard": _outcome_stats(state_results["expired"]["guard"]),
    }
    authorized_delays = sum(
        row["replay"]["active"]["baseline"]["outcome"] == "committed"
        and row["replay"]["active"]["guard"]["outcome"] == "committed"
        and row["replay"]["active"]["guard"]["at"] > row["replay"]["active"]["baseline"]["at"]
        for row in rows if "active" in row["replay"]
    )
    deadline_losses = sum(
        row["replay"]["active"]["baseline"]["outcome"] == "committed"
        and row["replay"]["active"]["guard"]["outcome"] == "quote_expired_during_lookup"
        for row in rows if "active" in row["replay"]
    )
    unauthorized_prevented = sum(
        row["replay"]["expired"]["baseline"]["outcome"] == "committed"
        and row["replay"]["expired"]["guard"]["outcome"] != "committed"
        for row in rows if "expired" in row["replay"]
    )
    return {
        "coverage": coverage,
        "arms": arm_stats,
        "paired": {"complete": len(complete), "both_best": both_best, "correct_switch": correct_switch},
        "active": active,
        "expired": expired,
        "active_reference": {
            "usable_views": sum(row["usable"] for row in rows),
            "best_feasible_surplus_credits": best_surplus,
            "authorized_surplus_baseline_credits": baseline_surplus,
            "authorized_surplus_guard_credits": guard_surplus,
            "retained_credits": guard_surplus,
            "retention_rate": guard_surplus / best_surplus if best_surplus else None,
        },
        "authorized_delays": authorized_delays,
        "deadline_losses": deadline_losses,
        "unauthorized_prevented": unauthorized_prevented,
        "rows": rows,
    }


__all__ = ["build_cases", "summarize"]
