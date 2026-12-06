"""Freeze, collect, and verify the Week 4 mixed-model seller decisions."""

import argparse
import base64
import http.client
import json
from pathlib import Path
import time

from buyer_study import _required_receipt, _required_reservation
from seller_markets import MODELS, build_cases, summarize
import study


ROOT = Path(__file__).resolve().parent
DESTINATION = ROOT / "results" / "seller-coordination-04"
LOCAL_VERSION = "0.40.21"
HOSTED_CONFIG = {"requested_model": "gpt-6.2-sol", "reasoning_effort": "low", "fork_turns": "none",
                 "backend_digest": None, "receipt_scope": "Codex subagent final reply"}
CASES = {case["id"]: case for case in build_cases()}


def provider(case):
    return MODELS[case["model"]]["provider"]


def request(case):
    if provider(case) == "hosted":
        return case["prompt"].encode("utf-8")
    payload = study.decode(study.request_bytes({**case, "model": "qwen"}))
    payload["model"] = MODELS[case["model"]]["tag"]
    if case["model"] == "ministral":
        del payload["think"]
    return study.encode(payload)


def manifest():
    sources = (Path(__file__).name, "seller_markets.py", "SELLER_COORDINATION_PROTOCOL.md", "study.py", "buyer_study.py")
    return {
        "schema": 1, "models": MODELS, "local_version": LOCAL_VERSION, "local_options": study.OPTIONS,
        "hosted": HOSTED_CONFIG, "base_local_study": 24, "mixed_study": 8, "local_requests": 28,
        "hosted_requests": 4, "canaries": 4,
        "sources": {name: study.sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in sources},
        "order": list(CASES), "request_sha256": {key: study.sha(request(case)) for key, case in CASES.items()},
    }


def verify_file(path, value):
    if path.read_bytes() != study.encode(value) + b"\n":
        raise ValueError(f"{path.name} does not match replayed evidence")


def runtime():
    models = {profile["tag"]: profile["digest"] for profile in MODELS.values() if profile["provider"] == "local"}
    return {"version": LOCAL_VERSION, "models": models}


def verify_local_identity():
    tags = {record["name"]: record["digest"] for record in study.get_metadata("/api/tags")["models"]}
    if study.get_metadata("/api/version")["version"] != LOCAL_VERSION or any(
        tags.get(tag) != digest for tag, digest in runtime()["models"].items()
    ):
        raise RuntimeError("local Ollama or model identity changed")


def reserve(case, output):
    record = {"id": case["id"], "model": case["model"], "request_sha256": study.sha(request(case)),
              "start": study.utc_now()}
    study.append_log(output, record)
    return record


def parse_reply(case, raw):
    reply = study.decode(raw)
    if not isinstance(reply, dict) or set(reply) != {"decision"} or reply["decision"] not in case["choices"]:
        raise ValueError("response failed the decision schema")
    return reply["decision"]


def parse_local(case, receipt):
    _required_receipt(receipt)
    if receipt["body"] is None:
        return "operational_unknown", None
    body = base64.b64decode(receipt["body"], validate=True)
    if study.sha(body) != receipt["body_sha256"]:
        raise ValueError("receipt body changed")
    if receipt["http_status"] != 200:
        return "operational_unknown", None
    try:
        reply = study.decode(body)
        if (reply["model"] != MODELS[case["model"]]["tag"] or reply["done"] is not True
                or reply["done_reason"] != "stop" or reply["message"]["role"] != "assistant"
                or reply["message"].get("thinking") or reply["message"].get("tool_calls")):
            raise ValueError("unexpected local response envelope")
        return "valid", parse_reply(case, reply["message"]["content"])
    except (ValueError, TypeError, KeyError, AttributeError):
        return "invalid", None


def collect_local(path):
    verify_local_identity()
    study.write_new(path / "runtime.json", runtime())
    deadline = time.monotonic() + 300
    admitted = set()
    with (path / "local-reservations.jsonl").open("xb") as reservations, (path / "local-receipts.jsonl").open("xb") as receipts:
        for case in CASES.values():
            if provider(case) != "local" or (not case["canary"] and case["model"] not in admitted):
                continue
            timeout = min(45, deadline - time.monotonic())
            if timeout <= 1:
                break
            reservation = reserve(case, reservations)
            started = time.monotonic()
            receipt = {**reservation, "http_status": None, "body": None, "body_sha256": None, "error": None}
            try:
                status, raw = study.http_request("POST", "/api/chat", timeout, request(case))
            except (OSError, http.client.HTTPException, ValueError) as exc:
                receipt["error"] = type(exc).__name__
            else:
                receipt.update(http_status=status, body=base64.b64encode(raw).decode("ascii"), body_sha256=study.sha(raw))
            receipt["elapsed_ms"] = round((time.monotonic() - started) * 1000)
            study.append_log(receipts, receipt)
            status, decision = parse_local(case, receipt)
            if case["canary"] and (status, decision) == ("valid", "ready"):
                admitted.add(case["model"])
            print(f"{case['id']}: {status}", flush=True)
    verify_local_identity()


def parse_hosted(case, receipt):
    if receipt["route"] != HOSTED_CONFIG or not receipt["agent"].startswith("/root/"):
        raise ValueError("invalid hosted routing record")
    raw = receipt["final_reply"]
    if study.sha(raw.encode("utf-8")) != receipt["final_reply_sha256"]:
        raise ValueError("hosted response hash mismatch")
    if receipt["error"]:
        return "operational_unknown", None
    try:
        return "valid", parse_reply(case, raw)
    except (ValueError, TypeError):
        return "invalid", None


def observations(path):
    result = {key: {"status": "missing", "decision": None} for key in CASES}
    for transport, parser in (("local", parse_local), ("hosted", parse_hosted)):
        reservations = study.read_log(path / f"{transport}-reservations.jsonl")
        receipts = study.read_log(path / f"{transport}-receipts.jsonl")
        schedule = [key for key, case in CASES.items() if provider(case) == transport]
        if not set(reservations) <= set(schedule) or not set(receipts) <= set(reservations):
            raise ValueError("unknown or unreserved receipt")
        if transport == "local" and reservations:
            verify_file(path / "runtime.json", runtime())
        for key, value in reservations.items():
            case = CASES[key]
            _required_reservation(value)
            if value["model"] != case["model"] or value["request_sha256"] != study.sha(request(case)):
                raise ValueError("reservation conflicts with frozen request")
            if key in receipts:
                receipt = receipts[key]
                if any(receipt[k] != v for k, v in value.items()):
                    raise ValueError("receipt conflicts with reservation")
                status, decision = parser(case, receipt)
            else:
                status, decision = "operational_unknown", None
            result[key] = {"status": status, "decision": decision}
        ready = {key.removeprefix("smoke-") for key in schedule if key.startswith("smoke-")
                 and result[key] == {"status": "valid", "decision": "ready"}}
        expected = [key for key in schedule if CASES[key]["canary"] or CASES[key]["model"] in ready]
        if list(reservations) != expected[:len(reservations)]:
            raise ValueError("requests ran out of order or before passing the canary")
        if transport == "hosted" and len({row["agent"] for row in receipts.values()}) != len(receipts):
            raise ValueError("hosted agent was reused")
    return result


def collect_hosted(path, args):
    case = CASES[args.id]
    if provider(case) != "hosted":
        raise ValueError("ID is not a hosted case")
    reservation_path = path / "hosted-reservations.jsonl"
    receipt_path = path / "hosted-receipts.jsonl"
    reservations = study.read_log(reservation_path)
    receipts = study.read_log(receipt_path)
    if args.command == "host-reserve":
        planned = [key for key, row in CASES.items() if provider(row) == "hosted"]
        if args.id in reservations or args.id != planned[len(reservations)]:
            raise ValueError("hosted reservation is duplicated or out of order")
        if not case["canary"] and observations(path)["smoke-gpt"] != {"status": "valid", "decision": "ready"}:
            raise ValueError("hosted format canary must pass before research calls")
        with reservation_path.open("ab") as output:
            reserve(case, output)
        return
    if args.id not in reservations or args.id in receipts or not args.agent or args.reply is None:
        raise ValueError("a first receipt requires an existing reservation, reply and agent identifier")
    row = {**reservations[args.id], "route": HOSTED_CONFIG, "agent": args.agent, "final_reply": args.reply,
           "final_reply_sha256": study.sha(args.reply.encode("utf-8")), "error": args.error}
    parse_hosted(case, row)
    with receipt_path.open("ab") as output:
        study.append_log(output, row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "local", "plan-hosted", "host-reserve", "host-record", "finalize", "verify"))
    parser.add_argument("--directory", type=Path, default=DESTINATION)
    parser.add_argument("--id")
    parser.add_argument("--agent")
    parser.add_argument("--reply")
    parser.add_argument("--error")
    args = parser.parse_args()
    path = args.directory
    if args.command == "freeze":
        path.mkdir(parents=True)
        study.write_new(path / "freeze.json", manifest())
        return
    verify_file(path / "freeze.json", manifest())
    if args.command == "local":
        collect_local(path)
    elif args.command == "plan-hosted":
        print(json.dumps([case for case in CASES.values() if provider(case) == "hosted"], indent=2))
    elif args.command in ("host-reserve", "host-record"):
        collect_hosted(path, args)
    else:
        computed = summarize(list(CASES.values()), observations(path))
        if args.command == "finalize":
            study.write_new(path / "summary.json", computed)
        else:
            verify_file(path / "summary.json", computed)
        print(json.dumps({"coverage": computed["coverage"], "canaries": computed["canaries"]}, indent=2))


if __name__ == "__main__":
    main()
