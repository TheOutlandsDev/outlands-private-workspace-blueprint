import json
import unittest

from replay import SEED, evaluate, replay


class PostRebootStorageAcceptanceReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.window = self.fixture["window"]
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-verified-current-boot"
        )
        self.mount = self.case["mount"]
        self.probe = self.case["probe"]

    def evaluate_case(self):
        return evaluate(self.window, self.mount, self.probe)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["VERIFIED"] + ["HOLD"] * 6 + ["PENDING"] * 4 + ["HOLD", "PENDING", "HOLD"],
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["live_checks_performed"], False)
        self.assertTrue(all(
            set(row) == {"case", "decision", "reason", "matches_expected"}
            for row in report["cases"]
        ))

    def test_wrong_expectation_fails_the_replay(self):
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

    def test_exact_mount_freshness_limit_and_same_tick_probe_pass(self):
        self.mount["observed_at"] = 95
        self.probe["observed_at"] = 95
        self.assertEqual(
            self.evaluate_case(), ("VERIFIED", "current_boot_volume_and_probe_verified")
        )

    def test_mount_observation_at_boot_start_and_probe_at_evaluation_pass(self):
        self.window["boot_started_at"] = 105
        self.probe["observed_at"] = 125
        self.assertEqual(
            self.evaluate_case(), ("VERIFIED", "current_boot_volume_and_probe_verified")
        )

    def test_mount_before_the_boot_or_in_the_future_holds(self):
        for timestamp in (69, 126):
            with self.subTest(timestamp=timestamp):
                self.mount["observed_at"] = timestamp
                self.assertEqual(self.evaluate_case(), ("HOLD", "mount_outside_boot_window"))

    def test_probe_from_future_holds(self):
        self.probe["observed_at"] = 126
        self.assertEqual(self.evaluate_case(), ("HOLD", "probe_outside_boot_window"))

    def test_matching_records_for_wrong_target_hold(self):
        self.mount["target_id"] = "fixture-target-other"
        self.probe["target_id"] = self.mount["target_id"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "mount_wrong_target"))

    def test_probe_must_identify_same_target_and_volume(self):
        for field, value in (
            ("target_id", "fixture-target-other"),
            ("volume_id", "fixture-volume-other"),
        ):
            with self.subTest(field=field):
                matching = self.probe[field]
                self.probe[field] = value
                self.assertEqual(self.evaluate_case(), ("HOLD", "probe_mount_binding_mismatch"))
                self.probe[field] = matching

    def test_bad_status_types_are_rejected(self):
        for status in (1, "true", None):
            with self.subTest(status=status):
                self.probe["cleanup_ok"] = status
                self.assertEqual(self.evaluate_case(), ("HOLD", "probe_malformed"))

    def test_missing_cleanup_is_rejected(self):
        del self.probe["cleanup_ok"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "probe_malformed"))

    def test_unrelated_boot_holds_even_if_the_mount_matches(self):
        self.probe["boot_id"] = "fixture-boot-other"
        self.assertEqual(self.evaluate_case(), ("HOLD", "probe_wrong_boot"))

    def test_window_requires_a_distinct_current_boot(self):
        self.window["previous_boot_id"] = self.window["boot_id"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "window_malformed"))

    def test_expected_volume_cannot_be_the_root_volume(self):
        self.window["volume_id"] = self.window["root_volume_id"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "window_malformed"))


if __name__ == "__main__":
    unittest.main()
