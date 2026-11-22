import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import buyer_scenarios
import buyer_study


class BuyerRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = buyer_scenarios.build_cases()

    def _freeze(self, path):
        buyer_study.write_new(path / "freeze.json", buyer_study.manifest(self.cases))

    def test_manifest_binds_order_runtime_and_source_closure(self):
        manifest = buyer_study.manifest(self.cases)
        self.assertEqual(manifest["request_order"], ["smoke-qwen", *[case["id"] for case in self.cases]])
        self.assertEqual(manifest["model_identity"]["qwen"], buyer_study.MODEL_IDENTITY)
        self.assertEqual(manifest["version"], "0.40.16")
        self.assertEqual(
            set(manifest["source_sha256_lf"]),
            {
                "buyer_study.py", "buyer_scenarios.py", "commitment_pilot.py", "evidence_cases.py",
                "study.py", "buyer_design.json", "BUYER_PROTOCOL.md",
            },
        )

    def test_run_keeps_invalid_and_operational_rows_and_verify_is_offline(self):
        def fake_record_call(case, reservations, receipts, timeout):
            payload = buyer_study.request_bytes(case)
            reservation = {
                "id": case["id"], "model": case["model"],
                "request_sha256": buyer_study.sha(payload), "start": buyer_study.utc_now(),
            }
            buyer_study.append_log(reservations, reservation)
            if case["id"] == "smoke-qwen":
                decision = "ready"
            elif case["id"] == self.cases[0]["id"]:
                decision = "not-a-choice"
            elif case["id"] == self.cases[1]["id"]:
                receipt = {**reservation, "http_status": None, "body": None,
                           "body_sha256": None, "error": "TimeoutError", "elapsed_ms": 0}
                buyer_study.append_log(receipts, receipt)
                return "operational_unknown", None
            else:
                decision = case["truth"]
            raw = buyer_study.encode({
                "model": buyer_study.MODEL_IDENTITY[0], "done": True, "done_reason": "stop",
                "message": {"role": "assistant", "content": buyer_study.encode({"decision": decision}).decode("ascii")},
            })
            receipt = {**reservation, "http_status": 200,
                       "body": base64.b64encode(raw).decode("ascii"),
                       "body_sha256": buyer_study.sha(raw), "error": None, "elapsed_ms": 0}
            buyer_study.append_log(receipts, receipt)
            return buyer_study.evaluate_receipt(case, receipt)

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            self._freeze(path)
            with patch.object(buyer_study, "build_cases", return_value=self.cases), \
                    patch.object(buyer_study, "verify_runtime", return_value=buyer_study.EXPECTED_RUNTIME), \
                    patch.object(buyer_study, "record_call", side_effect=fake_record_call):
                result = buyer_study.run(path, self.cases)
                verified = buyer_study.verify(path, self.cases)
            self.assertEqual(result, verified)
            rows = {row["id"]: row for row in result["rows"]}
            self.assertEqual(rows[self.cases[0]["id"]]["status"], "invalid")
            self.assertIsNone(rows[self.cases[0]["id"]]["decision"])
            self.assertEqual(rows[self.cases[1]["id"]]["status"], "operational_unknown")
            self.assertIsNone(rows[self.cases[1]["id"]]["decision"])
            self.assertEqual(result["coverage"]["attempted"], 16)

    def test_verify_rejects_receipt_with_mismatched_request_binding(self):
        def fake_record_call(case, reservations, receipts, timeout):
            payload = buyer_study.request_bytes(case)
            reservation = {
                "id": case["id"], "model": case["model"],
                "request_sha256": buyer_study.sha(payload), "start": buyer_study.utc_now(),
            }
            buyer_study.append_log(reservations, reservation)
            decision = "ready" if case["id"] == "smoke-qwen" else case["truth"]
            raw = buyer_study.encode({
                "model": buyer_study.MODEL_IDENTITY[0], "done": True, "done_reason": "stop",
                "message": {"role": "assistant", "content": buyer_study.encode({"decision": decision}).decode("ascii")},
            })
            receipt = {**reservation, "http_status": 200,
                       "body": base64.b64encode(raw).decode("ascii"),
                       "body_sha256": buyer_study.sha(raw), "error": None, "elapsed_ms": 0}
            buyer_study.append_log(receipts, receipt)
            return buyer_study.evaluate_receipt(case, receipt)

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            self._freeze(path)
            with patch.object(buyer_study, "verify_runtime", return_value=buyer_study.EXPECTED_RUNTIME), \
                    patch.object(buyer_study, "record_call", side_effect=fake_record_call):
                buyer_study.run(path, self.cases)
            lines = (path / "receipts.jsonl").read_bytes().splitlines()
            changed = json.loads(lines[1])
            changed["request_sha256"] = "0" * 64
            lines[1] = buyer_study.encode(changed)
            (path / "receipts.jsonl").write_bytes(b"\n".join(lines) + b"\n")
            with self.assertRaisesRegex(ValueError, "receipt does not match"):
                buyer_study.verify(path, self.cases)


if __name__ == "__main__":
    unittest.main()
