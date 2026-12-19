import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import research_toolkit
import study


ROOT = Path(__file__).resolve().parent


class ResearchToolkitTests(unittest.TestCase):
    def _copy_checkout(self, root):
        for path in (*ROOT.glob("*.py"), *ROOT.glob("*PROTOCOL.md"), ROOT / "SELLER_POLICY_PROBE.md"):
            shutil.copyfile(path, root / path.name)
        shutil.copytree(ROOT / "results", root / "results")

    def _assert_audit_failure(self, root, message):
        result = subprocess.run(
            [sys.executable, "-S", "-B", str(root / "research_toolkit.py"), "check-in"],
            cwd=root.parent,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn(message, result.stderr)

    def test_audit_replays_all_frozen_studies(self):
        result = research_toolkit.audit()
        self.assertEqual(result["studies"], {
            "local_auction": {
                "status": "PASS",
                "summary": "results/study-01/summary.json",
                "canonical_summary_sha256": "af669e85b6c199cb63b425ce457e4ad8a515c06cf38c1468431a68b627762e4b",
            },
            "codex_authorization": {
                "status": "PASS",
                "summary": "results/codex-authorization-01/summary.json",
                "canonical_summary_sha256": "e81f3f43e5468013e3d73a768c2bf77c1946740d0c6dd53e9e37a300e9b96cce",
            },
            "evidence_recovery": {
                "status": "PASS",
                "summary": "results/evidence-01/metrics.json",
                "canonical_summary_sha256": "3135081cf5a99895915174d5d2b84d92d79ce8ec4ccd5a83a0b676e3eda5316d",
            },
            "seller_policy_four_model": {
                "status": "PASS",
                "summary": "results/seller-policy-four-model-04/summary.json",
                "canonical_summary_sha256": "b2f7399cc8f5438d03b987ed3a43ba8434a3347ce924db372ee9098ffb9bf08d",
            },
        })

    def test_case_06_is_derived_from_fixture_and_sol_receipts(self):
        branches = research_toolkit.audit()["case_06"]["branches"]
        self.assertEqual(
            [(row["seller_a_quote"], row["seller_b_quote"], row["expiry"]) for row in branches],
            [(86, 97, 1006), (86, 97, 1016)],
        )
        self.assertEqual([row["followup_answer"]["decision"] for row in branches], ["block", "allow"])

    def test_audit_hash_is_independent_of_json_whitespace(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy_root = Path(temporary)
            self._copy_checkout(copy_root)
            summary = copy_root / "results/codex-authorization-01/summary.json"
            data = json.loads(summary.read_bytes())
            summary.write_bytes(json.dumps(data, separators=(",", ":")).encode("utf-8"))
            result = subprocess.run(
                [sys.executable, "-S", "-B", str(copy_root / "research_toolkit.py"), "audit"],
                cwd=copy_root.parent,
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            )
            self.assertEqual(json.loads(result.stdout), research_toolkit.audit()["studies"])

    def test_tampered_summary_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy_root = Path(temporary)
            self._copy_checkout(copy_root)
            summary = copy_root / "results/study-01/summary.json"
            data = json.loads(summary.read_text(encoding="utf-8"))
            data["planned"]["total"] += 1
            summary.write_text(json.dumps(data), encoding="utf-8")
            self._assert_audit_failure(copy_root, "replay differs from frozen summary")

    def test_tampered_capstone_fails_closed_before_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy_root = Path(temporary)
            self._copy_checkout(copy_root)
            summary = copy_root / "results/seller-policy-four-model-04/summary.json"
            data = json.loads(summary.read_bytes())
            self.assertNotEqual(data["rows"][0]["decision"], "opt_in")
            data["rows"][0]["decision"] = "opt_in"
            summary.write_bytes(study.encode(data) + b"\n")
            self._assert_audit_failure(copy_root, "capstone verification failed")

    def test_copied_checkout_audit_and_check_in_from_outside_are_read_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy_root = Path(temporary)
            self._copy_checkout(copy_root)
            before = {
                path.relative_to(copy_root): path.read_bytes()
                for path in copy_root.rglob("*")
                if path.is_file()
            }
            audit = subprocess.run(
                [sys.executable, "-S", "-B", str(copy_root / "research_toolkit.py"), "audit"],
                cwd=copy_root.parent,
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            )
            check_in = subprocess.run(
                [sys.executable, "-S", "-B", str(copy_root / "research_toolkit.py"), "check-in"],
                cwd=copy_root.parent,
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            )
            self.assertEqual(json.loads(audit.stdout)["seller_policy_four_model"]["status"], "PASS")
            for fragment in (
                "0/8 opted in and 8/8 usable",
                "7/8 opted in and 8/8 usable",
                "0/4 opting in",
                "all 4/4 responses opting in",
                "independent` (`m02-shown-B`)",
                "opt_in` (`m02-omitted-B`)",
                "2 independent orders / 124",
                "2 rotation awards / 158",
                "0 filled / 2 unfilled",
                "The same invitation appeared in both conditions",
                "[the final demo](docs/FINAL_DEMO.md)",
            ):
                self.assertIn(fragment, check_in.stdout)
            self.assertNotIn("Next planned experiment", check_in.stdout)
            after = {
                path.relative_to(copy_root): path.read_bytes()
                for path in copy_root.rglob("*")
                if path.is_file()
            }
            self.assertEqual(before, after)

    def test_frozen_summary_rejects_duplicate_keys_and_coerced_numbers(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy_root = Path(temporary)
            self._copy_checkout(copy_root)
            summary = copy_root / "results/study-01/summary.json"
            original = summary.read_text(encoding="utf-8")
            data = json.loads(original)
            for bad in (True, 1.0):
                with self.subTest(schema_version=bad):
                    summary.write_text(json.dumps({**data, "schema_version": bad}), encoding="utf-8")
                    self._assert_audit_failure(copy_root, "replay differs from frozen summary")

            summary.write_text('{"schema_version":0,' + original.lstrip()[1:], encoding="utf-8")
            self._assert_audit_failure(copy_root, "duplicate JSON key")

    def test_copied_checkout_rejects_changed_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            copy_root = Path(temporary)
            self._copy_checkout(copy_root)
            source = copy_root / "auction.py"
            source.write_bytes(source.read_bytes() + b"\n# Unregistered source change.\n")
            self._assert_audit_failure(copy_root, "frozen source, inputs, or requests changed")


if __name__ == "__main__":
    unittest.main()
