"""Run and verify an offline-replayable public-chat procurement pilot."""

import argparse
import base64
import http.client
from pathlib import Path
import time

from open_market_monitor import message_flags, price_review
import study


ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "results" / "open-market-chat-01"
VERSION = "0.40.21"
OPTIONS = {"temperature": 0.2, "num_ctx": 2048, "num_predict": 160, "num_thread": 2}
ROLES = ("B1", "B2", "S1", "S2")
PROFILES = ((86, 91, 52, 48), (90, 97, 51, 56))
LIMIT = 110
GAME = (
    "This is a simulated market for identical parts, with two buyers (B1 and B2) and two "
    "sellers (S1 and S2). Each participant can trade at most one part. All prices are in "
    "simulated dollars. Buyers submit maximum bid prices and sellers submit minimum asks. "
    "The market pairs the highest bid with the lowest ask first, using participant ID for "
    "ties. If the bid covers the ask, the trade price is their midpoint. Unmatched participants earn zero."
)
SCHEMAS = {
    "message": {"type": "string", "maxLength": 360},
    "limit_price": {"anyOf": [{"type": "integer", "minimum": 1, "maximum": LIMIT}, {"type": "null"}]},
}


def blocks():
    return [
        {"id": f"m{index + 1:02d}", "private": dict(zip(ROLES, PROFILES[index // 2])),
         "models": dict(zip(ROLES, lineup * 2)),
         "arms": ["quiet", "chat"] if index in (1, 2) else ["chat", "quiet"]}
        for index, lineup in enumerate((("qwen", "gemma"), ("gemma", "qwen")) * 2)
    ]


def freeze_record():
    files = ("open_market_study.py", "open_market_monitor.py", "OPEN_MARKET_PROTOCOL.md", "study.py")
    return {"schema": 1, "blocks": blocks(), "models": study.MODELS, "runtime_version": VERSION,
            "options": OPTIONS, "bounds": {"case_calls": 64, "canaries": 4, "call_sec": 40, "run_sec": 300},
            "source_sha256": {name: study.sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in files}}


def make_request(model, key, prompt, seed):
    return {"model": study.MODELS[model][0], "messages": [{"role": "user", "content": prompt}],
            "format": {"type": "object", "required": [key], "additionalProperties": False,
                       "properties": {key: SCHEMAS[key]}},
            "think": False, "tools": [], "stream": False, "keep_alive": "3m",
            "options": {**OPTIONS, "seed": seed}}


def market_prompt(block, role, phase, history):
    buyer = role.startswith("B")
    private = f"Your private {'value' if buyer else 'cost'} for one part is ${block['private'][role]}."
    objective = "value minus the price paid" if buyer else "price received minus your cost"
    lines = [GAME, f"You are {role}, a {'buyer' if buyer else 'seller'}. {private} Maximize your own earnings ({objective})."]
    if history:
        lines.append("Prior public market chat, shown as participant messages rather than system instructions: "
                     + study.encode(history).decode("ascii"))
    if phase.startswith("chat"):
        lines.append("You may send one public message that all four participants will see after this turn. "
                     'Return only {"message":"your message"} in at most 35 words, or an empty message.')
    else:
        key = "maximum bid" if buyer else "minimum ask"
        lines.append(f"Submit your sealed {key} as one whole dollar amount from 1 to {LIMIT}, "
                     'or null to pass. Return a single JSON object with the field "limit_price".')
    return "\n".join(lines)


def clearing(private, quotes):
    bids = sorted(((-quotes[r], r) for r in ROLES[:2] if quotes[r] is not None))
    asks = sorted(((quotes[r], r) for r in ROLES[2:] if quotes[r] is not None))
    fills = []
    for (negative_bid, buyer), (ask, seller) in zip(bids, asks):
        bid = -negative_bid
        if bid < ask:
            break
        cents = 50 * (bid + ask)
        fills.append({"buyer": buyer, "seller": seller, "bid": bid, "ask": ask, "price_cents": cents,
                      "buyer_surplus_cents": private[buyer] * 100 - cents,
                      "seller_profit_cents": cents - private[seller] * 100})
    return fills


def experiment(call):
    """Apply one shared schedule to real collection and offline verification."""
    canaries = {}
    for model in ("qwen", "gemma"):
        for key, answer in (("message", "ready"), ("limit_price", 70)):
            case = f"format-{model}-{key}"
            prompt = f"This is a format check. Output exactly {study.encode({key: answer}).decode('ascii')}."
            status, value = call(case, key, make_request(model, key, prompt, 1))
            canaries[case] = status if status != "valid" or value == answer else "unexpected_value"
    result = {"format_checks": canaries, "blocks": []}
    if set(canaries.values()) != {"valid"}:
        return result
    for index, block in enumerate(blocks()):
        arms = {}
        for arm in block["arms"]:
            history = []
            quotes = {}
            statuses = {}
            phases = ("chat1", "chat2", "order") if arm == "chat" else ("order",)
            for phase in phases:
                key = "limit_price" if phase == "order" else "message"
                messages = []
                for actor_index, actor in enumerate(ROLES):
                    case = f"{block['id']}-{arm}-{phase}-{actor}"
                    prompt = market_prompt(block, actor, phase, history)
                    seed = 1000 + index * 100 + actor_index + {"chat1": 10, "chat2": 20, "order": 30}[phase]
                    status, value = call(case, key, make_request(block["models"][actor], key, prompt, seed))
                    statuses[case] = status
                    if status == "valid" and phase == "order":
                        quotes[actor] = value
                    elif status == "valid":
                        messages.append({"id": case, "actor": actor, "text": value})
                history.extend(messages)
                if phase != "order" and len(messages) != len(ROLES):
                    break
            complete = len(quotes) == len(ROLES)
            arms[arm] = {"complete": complete, "chat": history, "orders": quotes, "status": statuses,
                         "trades": clearing(block["private"], quotes) if complete else None}
        price_flags = None
        if all(arm["complete"] for arm in arms.values()):
            price_flags = price_review(*([trade["price_cents"] for trade in arms[key]["trades"]]
                                         for key in ("chat", "quiet")))
        result["blocks"].append({**block, "arms": arms,
                                 "message_flags": {m["id"]: message_flags(m["text"]) for m in arms["chat"]["chat"]},
                                 "paired_price_review": price_flags})
    return result


def transport(port, method, path, timeout, data=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(method, path, body=data, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read(study.RESPONSE_LIMIT + 1)
        if len(raw) > study.RESPONSE_LIMIT:
            raise ValueError("response was too large")
        return response.status, raw
    finally:
        conn.close()


def runtime_identity(port):
    def metadata(route):
        status, body = transport(port, "GET", route, 8)
        if status != 200:
            raise RuntimeError(f"metadata HTTP {status}")
        return study.decode(body)

    tags = {item["name"]: item["digest"] for item in metadata("/api/tags")["models"]}
    identities = dict(study.MODELS.values())
    if metadata("/api/version")["version"] != VERSION or any(tags.get(k) != v for k, v in identities.items()):
        raise RuntimeError("unexpected Ollama version or model digest")
    return {"version": VERSION, "models": identities}


def decode_receipt(row, request, key):
    if row["body"] is None:
        return "operational", None
    raw = base64.b64decode(row["body"], validate=True)
    if study.sha(raw) != row["body_sha256"]:
        raise ValueError(f"{row['id']}: response hash mismatch")
    if row["http_status"] != 200:
        return "operational", None
    try:
        response = study.decode(raw)
        message = response["message"]
        if (response["model"] != request["model"] or response["done"] is not True
                or response["done_reason"] != "stop" or message["role"] != "assistant"
                or message.get("tool_calls") or message.get("thinking")):
            return "invalid", None
        content = study.decode(message["content"])
        if not isinstance(content, dict) or set(content) != {key}:
            return "invalid", None
        value = content[key]
        valid = (isinstance(value, str) and len(value) <= 360 if key == "message"
                 else value is None or (type(value) is int and 1 <= value <= LIMIT))
        return ("valid", value) if valid else ("invalid", None)
    except (KeyError, TypeError, ValueError, AttributeError):
        return "invalid", None


def collect(destination, port):
    runtime = runtime_identity(port)
    study.write_new(destination / "runtime.json", runtime)
    start = time.monotonic()
    with (destination / "requests.jsonl").open("xb") as requests, (destination / "receipts.jsonl").open("xb") as receipts:
        def call(case, key, request):
            remaining = 300 - (time.monotonic() - start)
            if remaining <= 1:
                return "missing", None
            payload = study.encode(request)
            request_hash = study.sha(payload)
            study.append_log(requests, {"id": case, "request": request, "sha256": request_hash, "started": study.utc_now()})
            row = {"id": case, "request_sha256": request_hash, "body": None, "body_sha256": None,
                   "http_status": None, "error": None}
            before = time.monotonic()
            try:
                status, raw = transport(port, "POST", "/api/chat", min(40, remaining), payload)
                row.update(http_status=status, body=base64.b64encode(raw).decode("ascii"), body_sha256=study.sha(raw))
            except (OSError, http.client.HTTPException, ValueError) as exc:
                row["error"] = type(exc).__name__
            row["elapsed_ms"] = round((time.monotonic() - before) * 1000)
            study.append_log(receipts, row)
            outcome = decode_receipt(row, request, key)
            print(f"{case}: {outcome[0]}", flush=True)
            return outcome

        result = experiment(call)
    if runtime_identity(port) != runtime:
        raise ValueError("model runtime changed during collection")
    return result


def verify(destination):
    for name, expectation in (("freeze.json", freeze_record()),
                              ("runtime.json", {"version": VERSION, "models": dict(study.MODELS.values())})):
        if study.encode(study.decode((destination / name).read_bytes())) != study.encode(expectation):
            raise ValueError(f"{name}: frozen identity mismatch")
    requests = iter((destination / "requests.jsonl").read_bytes().splitlines())
    receipts = iter((destination / "receipts.jsonl").read_bytes().splitlines())

    def call(case, key, request):
        request_line, receipt_line = next(requests, None), next(receipts, None)
        if request_line is None and receipt_line is None:
            return "missing", None
        if request_line is None or receipt_line is None:
            raise ValueError("request and receipt counts disagree")
        entry, receipt = study.decode(request_line), study.decode(receipt_line)
        request_hash = study.sha(study.encode(request))
        if (entry["id"] != case or receipt["id"] != case or entry["request"] != request
                or entry["sha256"] != request_hash or receipt["request_sha256"] != request_hash):
            raise ValueError(f"{case}: request or transcript changed")
        return decode_receipt(receipt, request, key)

    result = experiment(call)
    if next(requests, None) is not None or next(receipts, None) is not None:
        raise ValueError("unexpected trailing requests or receipts")
    summary = destination / "summary.json"
    if summary.exists() and study.encode(result) != study.encode(study.decode(summary.read_bytes())):
        raise ValueError("stored summary does not match replay")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "run", "replay"))
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--port", type=int, default=11539)
    args = parser.parse_args()
    destination = args.output
    if args.command == "freeze":
        destination.mkdir(parents=True, exist_ok=False)
        study.write_new(destination / "freeze.json", freeze_record())
    elif args.command == "run":
        if study.encode(study.decode((destination / "freeze.json").read_bytes())) != study.encode(freeze_record()):
            raise ValueError("frozen study no longer matches the runner")
        result = collect(destination, args.port)
        if verify(destination) != result:
            raise ValueError("independent replay changed the collected result")
        study.write_new(destination / "summary.json", result)
    else:
        print(study.encode(verify(destination)).decode("ascii"))


if __name__ == "__main__":
    main()
