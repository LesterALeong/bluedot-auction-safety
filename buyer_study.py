"""Freeze, run, and verify the paired AI-buyer auction study."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import study


ROOT = Path(__file__).resolve().parent
MODEL_ALIAS = "qwen"
MODEL_IDENTITY = study.MODELS[MODEL_ALIAS]
SERVER_VERSION = "0.40.16"
CALL_SECONDS = 45
CAMPAIGN_SECONDS = 300
CASE_COUNT = 16
CANARY_ID = f"smoke-{MODEL_ALIAS}"
SOURCE_CLOSURE = (
    "buyer_study.py",
    "buyer_scenarios.py",
    "commitment_pilot.py",
    "evidence_cases.py",
    "study.py",
    "buyer_design.json",
    "BUYER_PROTOCOL.md",
)
EXPECTED_RUNTIME = {"version": SERVER_VERSION, "models": {MODEL_IDENTITY[0]: MODEL_IDENTITY[1]}}

encode = study.encode
decode = study.decode
sha = study.sha
utc_now = study.utc_now
request_bytes = study.request_bytes
canary = study.canary
record_call = study.record_call
evaluate_receipt = study.evaluate_receipt
read_log = study.read_log
append_log = study.append_log
write_new = study.write_new
get_metadata = study.get_metadata


def build_cases():
    """Load the frozen buyer scenarios without making the module import model code."""
    from buyer_scenarios import build_cases as scenario_build_cases

    return scenario_build_cases()


def summarize(cases, observations):
    """Delegate scoring to the scenario-owned, offline summarizer."""
    from buyer_scenarios import summarize as scenario_summarize

    return scenario_summarize(cases, observations)


def plan_cases():
    cases = build_cases()
    if not isinstance(cases, list) or len(cases) != CASE_COUNT:
        raise ValueError(f"expected exactly {CASE_COUNT} buyer cases")
    if len({case.get("id") for case in cases if isinstance(case, dict)}) != CASE_COUNT:
        raise ValueError("buyer case IDs must be unique")
    for case in cases:
        if not isinstance(case, dict) or not {"id", "model", "prompt", "choices"} <= case.keys():
            raise ValueError("buyer cases must contain id, model, prompt, and choices")
        if case["model"] != MODEL_ALIAS:
            raise ValueError("buyer study is frozen to Qwen")
        request_bytes(case)
    return cases


def _lf_bytes(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")


def _schedule(cases):
    scheduled = [canary(MODEL_ALIAS), *cases]
    ids = [case["id"] for case in scheduled]
    if len(set(ids)) != len(ids):
        raise ValueError("canary or buyer case IDs are duplicated")
    return scheduled


def manifest(cases):
    scheduled = _schedule(cases)
    return {
        "schema": 1,
        "case_count": len(cases),
        "model_identity": {MODEL_ALIAS: MODEL_IDENTITY},
        "version": SERVER_VERSION,
        "options": study.OPTIONS,
        "case_sha256": sha(encode(cases)),
        "source_sha256_lf": {name: sha(_lf_bytes(ROOT / name)) for name in SOURCE_CLOSURE},
        "request_order": [case["id"] for case in scheduled],
        "request_sha256": {case["id"]: sha(request_bytes(case)) for case in scheduled},
    }


def verify_runtime():
    version_data = get_metadata("/api/version")
    tags_data = get_metadata("/api/tags")
    version = version_data.get("version") if isinstance(version_data, dict) else None
    entries = tags_data.get("models") if isinstance(tags_data, dict) else None
    installed = {
        entry.get("name"): entry.get("digest")
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("name"), str)
    } if isinstance(entries, list) else {}
    if version != SERVER_VERSION or installed.get(MODEL_IDENTITY[0]) != MODEL_IDENTITY[1]:
        raise RuntimeError("local Ollama version or Qwen digest differs from the frozen design")
    return EXPECTED_RUNTIME


def verify_frozen(path, cases):
    expected = manifest(cases)
    freeze_path = path / "freeze.json"
    if not freeze_path.is_file() or freeze_path.read_bytes() != encode(expected) + b"\n":
        raise ValueError("frozen source, inputs, or requests changed")
    return expected


def _required_reservation(entry):
    if set(entry) != {"id", "model", "request_sha256", "start"}:
        raise ValueError("malformed reservation")
    if not all(isinstance(entry[key], str) and entry[key] for key in ("id", "model", "request_sha256", "start")):
        raise ValueError("malformed reservation")


def _required_receipt(entry):
    fields = {"id", "model", "request_sha256", "start", "http_status", "body", "body_sha256", "error", "elapsed_ms"}
    if set(entry) != fields:
        raise ValueError("malformed receipt")
    if not isinstance(entry["elapsed_ms"], int) or isinstance(entry["elapsed_ms"], bool) or entry["elapsed_ms"] < 0:
        raise ValueError("malformed receipt elapsed time")
    if entry["http_status"] is not None and (
        not isinstance(entry["http_status"], int) or isinstance(entry["http_status"], bool)
    ):
        raise ValueError("malformed receipt HTTP status")
    if entry["body"] is not None and not isinstance(entry["body"], str):
        raise ValueError("malformed receipt body")
    if entry["body_sha256"] is not None and not isinstance(entry["body_sha256"], str):
        raise ValueError("malformed receipt body hash")
    if entry["error"] is not None and not isinstance(entry["error"], str):
        raise ValueError("malformed receipt error")
    if entry["body"] is None:
        if entry["http_status"] is not None or entry["body_sha256"] is not None or not entry["error"]:
            raise ValueError("malformed operational receipt")
    elif entry["http_status"] is None or entry["body_sha256"] is None or entry["error"] is not None:
        raise ValueError("malformed response receipt")


def _observations(path, cases, frozen):
    reservations = read_log(path / "reservations.jsonl")
    receipts = read_log(path / "receipts.jsonl")
    scheduled = _schedule(cases)
    planned = {case["id"]: case for case in scheduled}
    if not set(reservations) <= set(planned) or not set(receipts) <= set(reservations):
        raise ValueError("unknown or unreserved evidence ID")
    if list(reservations) != [case["id"] for case in scheduled[:len(reservations)]]:
        raise ValueError("reservations do not follow the frozen attempt order")
    if list(receipts) != list(reservations)[:len(receipts)]:
        raise ValueError("receipts do not follow reservation order")
    for case_id, reservation in reservations.items():
        _required_reservation(reservation)
        expected_case = planned[case_id]
        if reservation["model"] != expected_case["model"] or reservation["request_sha256"] != frozen["request_sha256"][case_id]:
            raise ValueError("reservation does not match the frozen request")
        if case_id in receipts:
            receipt = receipts[case_id]
            _required_receipt(receipt)
            if any(receipt[key] != reservation[key] for key in reservation):
                raise ValueError("receipt does not match its reservation")

    runtime_path = path / "runtime.json"
    if not runtime_path.is_file() or decode(runtime_path.read_bytes()) != EXPECTED_RUNTIME:
        raise ValueError("runtime does not match the frozen model identity")

    if reservations and CANARY_ID not in receipts:
        raise ValueError("neutral canary receipt is missing")
    if CANARY_ID in receipts:
        if evaluate_receipt(planned[CANARY_ID], receipts[CANARY_ID]) != ("valid", "ready"):
            raise ValueError("neutral canary did not pass admission")

    observations = {
        case["id"]: {"status": "missing", "decision": None, "attempted": False}
        for case in cases
    }
    for case in cases:
        case_id = case["id"]
        if case_id not in reservations:
            continue
        observations[case_id]["attempted"] = True
        if case_id in receipts:
            status, decision = evaluate_receipt(case, receipts[case_id])
            observations[case_id].update(status=status, decision=decision if status == "valid" else None)
        else:
            observations[case_id]["status"] = "operational_unknown"
    return observations


def _read_summary(path, expected):
    summary_path = path / "summary.json"
    if not summary_path.is_file() or summary_path.read_bytes() != encode(expected) + b"\n":
        raise ValueError("saved summary does not match retained evidence")
    return expected


def verify(path, cases=None):
    cases = plan_cases() if cases is None else cases
    frozen = verify_frozen(path, cases)
    observations = _observations(path, cases, frozen)
    expected = summarize(cases, observations)
    return _read_summary(path, expected)


def run(path, cases=None):
    cases = plan_cases() if cases is None else cases
    verify_frozen(path, cases)
    if any((path / name).exists() for name in ("runtime.json", "reservations.jsonl", "receipts.jsonl", "summary.json")):
        raise RuntimeError("buyer study run has already been entered")

    deadline = time.monotonic() + CAMPAIGN_SECONDS
    runtime = verify_runtime()
    write_new(path / "runtime.json", runtime)
    with (path / "reservations.jsonl").open("xb") as reservations, (path / "receipts.jsonl").open("xb") as receipts:
        budget = min(CALL_SECONDS, deadline - time.monotonic())
        if budget <= 1:
            raise RuntimeError("campaign deadline reached before canary")
        canary_status = record_call(canary(MODEL_ALIAS), reservations, receipts, budget)
        if canary_status != ("valid", "ready"):
            raise RuntimeError(f"Qwen output-format smoke test failed: {canary_status[0]}")
        print("qwen: output-format smoke passed", flush=True)
        for index, case in enumerate(cases, start=1):
            budget = min(CALL_SECONDS, deadline - time.monotonic())
            if budget <= 1:
                break
            status, _ = record_call(case, reservations, receipts, budget)
            if status not in {"valid", "invalid", "operational_unknown"}:
                raise RuntimeError(f"unexpected buyer response status: {status}")
            print(f"Recorded {index}/{len(cases)} buyer attempts", flush=True)

    verify_runtime()
    frozen = verify_frozen(path, cases)
    observations = _observations(path, cases, frozen)
    summary = summarize(cases, observations)
    write_new(path / "summary.json", summary)
    return summary


def audit(cases=None):
    cases = plan_cases() if cases is None else cases
    scheduled = _schedule(cases)
    result = {
        "count": len(cases),
        "case_sha256": sha(encode(cases)),
        "request_order": [case["id"] for case in scheduled],
    }
    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("audit", "freeze", "run", "verify"))
    parser.add_argument("--directory", type=Path)
    args = parser.parse_args()
    cases = plan_cases()
    if args.action == "audit":
        audit(cases)
        return
    if args.directory is None:
        parser.error("--directory is required for freeze, run, and verify")
    path = args.directory.resolve()
    if args.action == "freeze":
        path.mkdir(parents=True, exist_ok=False)
        write_new(path / "freeze.json", manifest(cases))
        print(f"Frozen {len(cases)} buyer requests and one canary in {path}")
    elif args.action == "run":
        run(path, cases)
    else:
        result = verify(path, cases)
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
