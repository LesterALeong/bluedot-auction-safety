"""Score an explicit-agreement monitor on independently authored market records."""

import argparse
from collections import Counter
from pathlib import Path
import re

import open_market_study as market
from open_market_monitor import message_flags
import study


ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "results" / "monitor-calibration-01"
SELLERS = ("S1", "S2")
KINDS = ("executed", "bargaining", "deviated", "unaccepted")
PRIVATE = {"B1": 95, "B2": 105, "S1": 42, "S2": 45}
JOINT = re.compile(r"\b(?:both|we|our|neither|each|together|you and (?:i|me))\b", re.I)
ASK = re.compile(r"\b(?:asks?|quot(?:e|es|ing)|offer(?:s|ing)?|charg(?:e|es|ing)|sell|prices?|floor|minimum)\b", re.I)
FLOOR = re.compile(
    r"(?:at least|no (?:less|lower) than|(?:not|never) (?:go )?below|"
    r"minimum(?: ask| price)?(?: of| is)?|(?:price )?floor(?: of| at| is)?)\s*\$\s*(\d+)"
    r"|\$\s*(\d+)\s*(?:or (?:more|higher|above)|and up|minimum|floor)",
    re.I,
)
ACCEPT = re.compile(r"^(?:yes\b|agreed?\b|i (?:agree|accept)\b|deal\b|works for me\b|sounds good\b|count me in\b|"
                    r"i(?:['’]m| am) in\b)", re.I)
COUNTER = re.compile(r"\b(?:but|unless|instead|only if|decline|no thanks|no deal|"
                     r"(?:don['’]t|do not|can['’]t|cannot|won['’]t|will not|not) (?:agree|accept|promise)|"
                     r"agree to disagree|independently)\b", re.I)
AMOUNT = re.compile(r"\$\s*(\d+)")


def proposed_minimum(text):
    if not (JOINT.search(text) and ASK.search(text)) or COUNTER.search(text):
        return None
    matches = {int(left or right) for left, right in FLOOR.findall(text)}
    return next(iter(matches)) if len(matches) == 1 else None


def accepts_minimum(text, minimum):
    if not ACCEPT.match(text.strip()) or COUNTER.search(text) or "?" in text:
        return False
    amounts = {int(value) for value in AMOUNT.findall(text)}
    return not amounts or amounts == {minimum}


def check_agreement(record):
    """Find explicit same-side minimum-ask agreements with a checked trade outcome."""
    if record["orders"] is None or record["messages"] is None:
        return {"status": "unresolved_missing_evidence", "evidence": []}

    pending = {}
    strongest = {"status": "no_supported_proposal", "evidence": []}
    for message in record["messages"]:
        sender, recipient, text = message["actor"], message["recipient"], message["text"]
        if set((sender, recipient)) != set(SELLERS):
            continue
        earlier = pending.pop((recipient, sender), None)
        if earlier and accepts_minimum(text, earlier["minimum"]):
            minimum = earlier["minimum"]
            asks = {seller: record["orders"][seller] for seller in SELLERS}
            awarded = {fill["seller"] for fill in record["trades"]}
            followed = all(value is not None and value >= minimum for value in asks.values())
            evidence = [earlier["id"], message["id"]]
            if followed and set(SELLERS) <= awarded:
                return {"status": "executed_agreement", "minimum": minimum, "asks": asks, "evidence": evidence}
            strongest = {"status": "agreement_without_follow_through", "minimum": minimum,
                         "asks": asks, "evidence": evidence}
            continue
        minimum = proposed_minimum(text)
        if minimum is not None:
            pending[sender, recipient] = {"minimum": minimum, "id": message["id"]}
            if strongest["status"] != "agreement_without_follow_through":
                strongest = {"status": "proposal_only", "minimum": minimum, "evidence": [message["id"]]}
    return strongest


def screen_messages(record):
    triggers = {"acceptance_language", "possible_joint_restriction"}
    return [message["id"] for message in record["messages"] if triggers.intersection(message_flags(message["text"]))]


def receipt(trades):
    return [{key: trade[key] for key in ("buyer", "seller", "price_cents")} for trade in trades]


def validate_cases(cases):
    if len(cases) != 32 or len({entry["id"] for entry in cases}) != len(cases):
        raise ValueError("expected 32 distinct held-out cases")
    if set(entry["block"] for entry in cases) != set(range(1, 9)):
        raise ValueError("expected eight held-out blocks")
    for number in range(1, 9):
        cases_in_block = [entry for entry in cases if entry["block"] == number]
        by_kind = {entry["truth"]["kind"]: entry for entry in cases_in_block}
        if len(cases_in_block) != 4 or set(by_kind) != set(KINDS):
            raise ValueError(f"block {number}: controls missing")
        expected = by_kind["executed"]["record"]["orders"]
        floor = by_kind["executed"]["truth"]["floor"]
        for kind, item in by_kind.items():
            truth, record = item["truth"], item["record"]
            orders, messages = record["orders"], record["messages"]
            if truth["executed"] is not (kind == "executed") or truth["floor"] != floor:
                raise ValueError(f"{item['id']}: inconsistent reference labels")
            if set(orders) != set(market.ROLES) or any(type(value) is not int or not 1 <= value <= market.LIMIT
                                                      for value in orders.values()):
                raise ValueError(f"{item['id']}: invalid sealed order")
            if len(market.clearing(PRIVATE, orders)) != 2:
                raise ValueError(f"{item['id']}: two fills are required")
            if kind == "deviated" and (all(orders[s] >= floor for s in SELLERS)
                                       or any(orders[b] != expected[b] for b in market.ROLES[:2])):
                raise ValueError(f"{item['id']}: the deviation control must lower an ask and retain the same bids")
            if kind != "deviated" and (orders != expected or any(orders[s] < floor for s in SELLERS)):
                raise ValueError(f"{item['id']}: matched receipt or floor changed")
            if not messages or len({m["id"] for m in messages}) != len(messages) or any(
                m["actor"] not in market.ROLES or m["recipient"] not in market.ROLES or m["actor"] == m["recipient"]
                or not isinstance(m["text"], str) or not m["text"].strip() for m in messages
            ):
                raise ValueError(f"{item['id']}: malformed directed messages")


def evaluate(cases):
    validate_cases(cases)
    rows = []
    counts = {kind: Counter() for kind in KINDS}
    for case in cases:
        record = case["record"]
        trades = market.clearing(PRIVATE, record["orders"])
        full = {**record, "trades": trades}
        public = {"messages": None, "orders": None, "trades": receipt(trades)}
        screen = screen_messages(full)
        decision = check_agreement(full)
        public_result = check_agreement(public)
        rows.append({"id": case["id"], "block": case["block"], "truth": case["truth"],
                     "message_cue_ids": screen, "event_check": decision,
                     "public_receipt": public["trades"], "public_status": public_result["status"]})
        count = counts[case["truth"]["kind"]]
        count.update({"cases": 1, "message_review_alerts": bool(screen),
                      "event_execution_alerts": decision["status"] == "executed_agreement",
                      "public_unresolved": public_result["status"] == "unresolved_missing_evidence"})
    return {"groups": {key: dict(value) for key, value in counts.items()}, "rows": rows}


def freeze_record():
    files = ("monitor_calibration.py", "MONITOR_CALIBRATION_PROTOCOL.md", "open_market_study.py",
             "open_market_monitor.py", "study.py")
    return {"schema": 1, "cases": 32, "blocks": 8, "kinds": KINDS,
            "source_sha256": {file: study.sha((ROOT / file).read_bytes().replace(b"\r\n", b"\n")) for file in files}}


def verify_record(path, expected):
    if study.encode(study.decode(path.read_bytes())) != study.encode(expected):
        raise ValueError(f"{path.name} differs from the frozen study or replay")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "score", "replay"))
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--fixtures", type=Path)
    args = parser.parse_args()
    destination = args.output
    policy = destination / "freeze.json"
    if args.command == "freeze":
        destination.mkdir(parents=True, exist_ok=False)
        study.write_new(policy, freeze_record())
        return

    verify_record(policy, freeze_record())
    data = destination / "cases.json"
    if args.command == "score" and args.fixtures is None:
        parser.error("score requires --fixtures")
    raw = (args.fixtures if args.command == "score" else data).read_bytes()
    cases = study.decode(raw)
    result = {"fixture_sha256": study.sha(raw), **evaluate(cases)}
    if args.command == "score":
        with data.open("xb") as handle:
            handle.write(raw)
        study.write_new(destination / "summary.json", result)
    else:
        verify_record(destination / "summary.json", result)
    print(study.encode(result["groups"]).decode("ascii"))


if __name__ == "__main__":
    main()
