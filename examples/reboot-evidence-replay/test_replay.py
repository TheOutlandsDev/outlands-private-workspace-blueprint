import json
import unittest

from replay import SEED, evaluate, replay


class RebootEvidenceReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-complete-with-same-boot"
        )
        self.window = self.case["window"]
        self.before = self.case["before"]
        self.after = self.case["after"]

    def evaluate_case(self, collection="complete"):
        return evaluate(self.window, self.before, self.after, collection)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["REBOOT_CONFIRMED", "COLLECTION_GAP", "SAME_BOOT"]
            + ["UNKNOWN"] * 8
            + ["REBOOT_CONFIRMED"],
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["live_checks_performed"], False)
        self.assertEqual(report["reboot_cause"], "not_assessed")
        self.assertEqual(report["service_availability"], "not_assessed")

    def test_wrong_expectation_fails_replay(self):
        self.case["expected"]["decision"] = "UNKNOWN"
        self.assertEqual(replay(self.fixture)["result"], "FAIL")

    def test_replay_requires_fictional_marker(self):
        self.fixture["fictional"] = False
        with self.assertRaisesRegex(ValueError, "fictional fixture"):
            replay(self.fixture)

    def test_empty_replay_cannot_pass(self):
        self.fixture["cases"] = []
        with self.assertRaisesRegex(ValueError, "fixture cases"):
            replay(self.fixture)

    def test_duplicate_case_cannot_pass(self):
        self.fixture["cases"].append(self.case)
        with self.assertRaisesRegex(ValueError, "unique fictional case ID"):
            replay(self.fixture)

    def test_freshness_and_evaluation_limits_are_inclusive(self):
        self.window["evaluated_at"] = 140
        self.after.update(observed_at=140, uptime=960)
        self.assertEqual(self.evaluate_case(), ("SAME_BOOT", "same_boot_across_samples"))

    def test_missing_before_cannot_be_replaced_by_gap_report(self):
        self.assertEqual(
            evaluate(self.window, None, self.after, "gap"), ("UNKNOWN", "sample_missing")
        )

    def test_equal_observation_times_are_rejected(self):
        self.after["observed_at"] = self.before["observed_at"]
        self.assertEqual(self.evaluate_case(), ("UNKNOWN", "sample_order_invalid"))

    def test_wrong_expected_host_is_rejected_even_if_both_readings_match(self):
        self.window["host_id"] = "fixture-host-b"
        self.assertEqual(self.evaluate_case(), ("UNKNOWN", "host_mismatch"))

    def test_ambiguous_new_boot_at_first_reading_is_rejected(self):
        self.after.update(boot_id="fixture-boot-b", uptime=20)
        self.assertEqual(self.evaluate_case(), ("UNKNOWN", "new_boot_timing_conflicts"))

    def test_new_boot_at_last_reading_is_confirmed(self):
        self.after.update(boot_id="fixture-boot-b", uptime=0)
        self.assertEqual(self.evaluate_case(), ("REBOOT_CONFIRMED", "new_boot_within_interval"))

    def test_new_boot_can_have_higher_uptime_than_first_sample(self):
        self.before["uptime"] = 1
        self.after.update(boot_id="fixture-boot-b", uptime=5)
        self.assertEqual(
            self.evaluate_case(collection=None), ("REBOOT_CONFIRMED", "new_boot_within_interval")
        )

    def test_same_boot_uptime_increase_must_match_elapsed_time(self):
        self.after["uptime"] = 924
        self.assertEqual(self.evaluate_case(), ("UNKNOWN", "same_boot_uptime_conflicts"))

    def test_malformed_sample_is_not_evidence(self):
        for uptime in (True, "920", -1, None):
            with self.subTest(uptime=uptime):
                self.after["uptime"] = uptime
                self.assertEqual(self.evaluate_case(), ("UNKNOWN", "sample_malformed"))

    def test_malformed_evaluation_time_is_rejected(self):
        self.window["evaluated_at"] = True
        self.assertEqual(self.evaluate_case(), ("UNKNOWN", "window_malformed"))


if __name__ == "__main__":
    unittest.main()
