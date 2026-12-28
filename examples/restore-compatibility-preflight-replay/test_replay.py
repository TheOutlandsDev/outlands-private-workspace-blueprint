import json
import unittest

from replay import SEED, evaluate, replay


class RestoreCompatibilityPreflightTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.plan = self.fixture["plan"]
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-matching-format-and-pins"
        )
        self.manifest = self.case["manifest"]
        self.runtime = self.case["runtime"]
        self.inventory = self.case["inventory"]

    def evaluate_case(self):
        return evaluate(self.plan, self.manifest, self.runtime, self.inventory)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["READY_FOR_SCRATCH_RESTORE"] + ["HOLD"] * 11
            + ["READY_FOR_SCRATCH_RESTORE", "HOLD", "HOLD"],
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["restore_performed"], False)

    def test_incorrect_expectation_fails_the_replay(self):
        self.case["expected"]["decision"] = "HOLD"
        self.assertEqual(replay(self.fixture)["result"], "FAIL")

    def test_fixture_must_be_marked_fictional(self):
        self.fixture["fictional"] = False
        with self.assertRaisesRegex(ValueError, "fictional fixture"):
            replay(self.fixture)

    def test_empty_fixture_cannot_pass(self):
        self.fixture["cases"] = []
        with self.assertRaisesRegex(ValueError, "fixture cases"):
            replay(self.fixture)

    def test_duplicate_case_cannot_pass(self):
        self.fixture["cases"].append(self.case)
        with self.assertRaisesRegex(ValueError, "unique fictional case ID"):
            replay(self.fixture)

    def test_both_inventory_freshness_boundaries_are_inclusive(self):
        for observed_at in (100, 120):
            with self.subTest(observed_at=observed_at):
                self.inventory["observed_at"] = observed_at
                self.assertEqual(self.evaluate_case()["decision"], "READY_FOR_SCRATCH_RESTORE")

    def test_future_inventory_holds(self):
        self.inventory["observed_at"] = 121
        self.assertEqual(self.evaluate_case()["reason"], "inventory_outside_freshness_window")

    def test_duplicate_manifest_pins_hold(self):
        self.manifest["dependencies"].append(self.manifest["dependencies"][0].copy())
        self.assertEqual(self.evaluate_case()["reason"], "manifest_dependencies_invalid")

    def test_malformed_manifest_checksum_holds(self):
        self.manifest["dependencies"][0]["sha256"] = "invalid"
        self.assertEqual(self.evaluate_case()["reason"], "manifest_dependencies_invalid")

    def test_malformed_inventory_checksum_holds(self):
        self.inventory["dependencies"][0]["sha256"] = None
        self.assertEqual(self.evaluate_case()["reason"], "inventory_dependencies_invalid")

    def test_inventory_from_different_runtime_id_holds_even_with_matching_version(self):
        self.inventory["runtime_id"] = "fixture-runtime-other"
        self.assertEqual(self.evaluate_case()["reason"], "inventory_build_mismatch")

    def test_runtime_version_must_match_selected_version(self):
        self.runtime["version"] = "12.4.1"
        self.assertEqual(self.evaluate_case()["reason"], "runtime_build_mismatch")

    def test_empty_required_list_still_needs_a_complete_inventory(self):
        self.manifest["dependencies"] = []
        self.inventory.update(dependencies=[], complete=False)
        self.assertEqual(self.evaluate_case()["reason"], "inventory_incomplete")
        self.inventory["complete"] = True
        self.assertEqual(self.evaluate_case()["decision"], "READY_FOR_SCRATCH_RESTORE")

    def test_multiple_missing_dependencies_report_first_sorted_id(self):
        self.inventory["dependencies"] = []
        expected = {
            "decision": "HOLD",
            "reason": "required_dependency_missing",
            "dependency_id": "fixture-dependency-catalog",
        }
        self.assertEqual(self.evaluate_case(), expected)
        self.manifest["dependencies"].reverse()
        self.assertEqual(self.evaluate_case(), expected)

    def test_capability_record_requires_fictional_format_ids(self):
        self.runtime["readable_formats"].append("other-format")
        self.assertEqual(self.evaluate_case()["reason"], "runtime_evidence_malformed")

    def test_inventory_requires_boolean_completeness(self):
        self.inventory["complete"] = 1
        self.assertEqual(self.evaluate_case()["reason"], "inventory_malformed")

    def test_dependency_version_must_be_exact_numeric_triplet(self):
        for version in ("2.8", "02.8.1", ">=2.8.1", 2):
            with self.subTest(version=version):
                self.inventory["dependencies"][0]["version"] = version
                self.assertEqual(self.evaluate_case()["reason"], "inventory_dependencies_invalid")

    def test_evaluation_time_requires_nonnegative_integer(self):
        self.plan["evaluated_at"] = True
        self.assertEqual(self.evaluate_case()["reason"], "plan_malformed")


if __name__ == "__main__":
    unittest.main()
