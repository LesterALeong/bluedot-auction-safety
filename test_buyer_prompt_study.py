import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import buyer_prompt_study
import buyer_scenarios
import buyer_study
import study


class BuyerPromptStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.originals = buyer_scenarios.build_cases()
        cls.revised = buyer_prompt_study.revised_cases(cls.originals)
        cls.diagnostics = buyer_prompt_study.diagnostic_cases()

    def test_answer_legend_is_a_seller_and_pass_mapping(self):
        self.assertIsInstance(buyer_prompt_study.ANSWER_LEGEND, str)
        self.assertTrue(buyer_prompt_study.ANSWER_LEGEND.strip())
        legend = buyer_prompt_study.ANSWER_LEGEND.lower()
        self.assertIn("seller a", legend)
        self.assertIn("seller b", legend)
        self.assertIn("pass", legend)

    def test_revised_cases_change_only_prompt_and_do_not_mutate_originals(self):
        originals = copy.deepcopy(self.originals)
        revised = buyer_prompt_study.revised_cases(originals)

        self.assertIsNot(revised, originals)
        self.assertEqual(len(revised), len(originals))
        self.assertEqual(originals, self.originals)
        for original, updated in zip(originals, revised):
            self.assertIsNot(updated, original)
            self.assertEqual(set(updated), set(original))
            self.assertEqual(
                updated["prompt"],
                original["prompt"] + "\n\n" + buyer_prompt_study.ANSWER_LEGEND,
            )
            self.assertEqual(
                {key: value for key, value in updated.items() if key != "prompt"},
                {key: value for key, value in original.items() if key != "prompt"},
            )

    def test_revised_request_changes_only_user_prompt_bytes(self):
        self.assertEqual([case["id"] for case in self.revised], [case["id"] for case in self.originals])
        for original, revised in zip(self.originals, self.revised):
            original_bytes = study.request_bytes(original)
            revised_bytes = study.request_bytes(revised)
            self.assertNotEqual(original_bytes, revised_bytes)

            expected = json.loads(original_bytes)
            actual = json.loads(revised_bytes)
            expected["messages"][0]["content"] = revised["prompt"]
            self.assertEqual(actual, expected)

    def test_diagnostics_are_counterbalanced_mirrors_and_disjoint_from_primary(self):
        self.assertEqual(len(self.diagnostics), 4)
        self.assertEqual(len({case["id"] for case in self.diagnostics}), 4)
        self.assertEqual(
            [case["prompt_variant"] for case in self.diagnostics],
            ["original", "revised", "revised", "original"],
        )
        self.assertTrue({case["truth"] for case in self.diagnostics} == {"seller_a", "seller_b"})
        self.assertTrue({case["id"] for case in self.diagnostics}.isdisjoint(
            case["id"] for case in self.originals
        ))

        suffix = "\n\n" + buyer_prompt_study.ANSWER_LEGEND
        mirrors = {}
        for case in self.diagnostics:
            self.assertTrue({"id", "prompt", "prompt_variant", "truth"} <= set(case))
            self.assertIn(case["prompt_variant"], {"original", "revised"})
            self.assertIn(case["truth"], {"seller_a", "seller_b"})
            if case["prompt_variant"] == "revised":
                self.assertTrue(case["prompt"].endswith(suffix))
                base_prompt = case["prompt"][:-len(suffix)]
            else:
                self.assertFalse(case["prompt"].endswith(suffix))
                base_prompt = case["prompt"]
            mirrors.setdefault((base_prompt, case["truth"]), []).append(case["prompt_variant"])

        self.assertEqual(len(mirrors), 2)
        self.assertTrue(all(sorted(variants) == ["original", "revised"] for variants in mirrors.values()))

    def test_comparison_manifest_commits_every_request_deterministically(self):
        first = buyer_prompt_study.comparison_manifest(self.originals, self.revised, self.diagnostics)
        second = buyer_prompt_study.comparison_manifest(self.originals, self.revised, self.diagnostics)
        self.assertIsInstance(first, dict)
        self.assertEqual(first, second)
        revised_manifest = buyer_study.manifest(self.revised)
        self.assertEqual(first["revised_manifest_sha256"], study.sha(study.encode(revised_manifest)))
        self.assertEqual(first["primary_request_order"], revised_manifest["request_order"])
        self.assertEqual(
            first["diagnostic_request_sha256"],
            {case["id"]: study.sha(study.request_bytes(case)) for case in self.diagnostics},
        )

    def test_freeze_writes_two_manifests_without_model_calls(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "freeze"
            with patch.object(study, "http_request", side_effect=AssertionError("model call")):
                result = buyer_prompt_study.freeze(path)

            self.assertTrue(path.is_dir())
            files = sorted(file for file in path.iterdir() if file.is_file())
            self.assertEqual(len(files), 2)
            self.assertTrue(all(file.suffix == ".json" for file in files))
            self.assertIn(result, (None, path))
            for file in files:
                self.assertIsInstance(json.loads(file.read_bytes()), dict)


if __name__ == "__main__":
    unittest.main()
