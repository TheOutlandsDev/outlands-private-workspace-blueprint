import json
import unittest

from replay import SEED, evaluate, replay


class AdmissionReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.case = self.fixture["cases"][0]

    def evaluate_case(self):
        return evaluate(
            self.fixture["enrolled_devices"],
            self.case["request"],
            self.case["identity"],
            self.case["network"],
        )

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(len(report["cases"]), 11)
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["ALLOW", "DENY", "DENY"] + ["HOLD"] * 8,
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["live_access_changed"], False)

    def test_mismatched_expectation_fails_replay(self):
        self.case["expected"]["decision"] = "DENY"
        self.assertEqual(replay(self.fixture)["result"], "FAIL")

    def test_requires_fictional_fixture(self):
        self.fixture["fictional"] = False
        with self.assertRaisesRegex(ValueError, "fictional fixture"):
            replay(self.fixture)

    def test_empty_replay_fails(self):
        self.fixture["cases"] = []
        with self.assertRaisesRegex(ValueError, "fixture cases"):
            replay(self.fixture)

    def test_rejects_malformed_enrollment_list(self):
        self.fixture["enrolled_devices"] = "fixture-device-a"
        with self.assertRaisesRegex(ValueError, "fixture enrollment"):
            replay(self.fixture)

    def test_exact_freshness_limits_are_accepted(self):
        self.case["identity"]["observed_at"] = 70
        self.case["network"]["observed_at"] = 90
        self.assertEqual(self.evaluate_case(), ("ALLOW", "enrolled_device_on_local_path"))

    def test_new_observations_are_accepted(self):
        self.case["identity"]["observed_at"] = 100
        self.case["network"]["observed_at"] = 100
        self.assertEqual(self.evaluate_case(), ("ALLOW", "enrolled_device_on_local_path"))

    def test_stale_and_future_identity_hold(self):
        for timestamp in (69, 101):
            with self.subTest(timestamp=timestamp):
                self.case["identity"]["observed_at"] = timestamp
                self.assertEqual(
                    self.evaluate_case(), ("HOLD", "identity_outside_freshness_window")
                )

    def test_identity_from_the_network_observer_holds(self):
        self.case["identity"]["source"] = "fixture-site-observer"
        self.assertEqual(self.evaluate_case(), ("HOLD", "identity_untrusted_source"))

    def test_identity_for_another_request_holds(self):
        self.case["identity"]["request_id"] = "fixture-request-separate"
        self.assertEqual(self.evaluate_case(), ("HOLD", "identity_request_mismatch"))

    def test_malformed_network_evidence_holds(self):
        for timestamp in (True, "96", -1, None):
            with self.subTest(timestamp=timestamp):
                self.case["network"]["observed_at"] = timestamp
                self.assertEqual(self.evaluate_case(), ("HOLD", "network_malformed"))

    def test_malformed_request_cannot_use_valid_evidence(self):
        self.case["request"]["evaluated_at"] = True
        self.assertEqual(self.evaluate_case(), ("HOLD", "request_malformed"))

    def test_empty_enrollment_does_not_admit_local_device(self):
        self.fixture["enrolled_devices"] = []
        self.assertEqual(self.evaluate_case(), ("DENY", "device_not_enrolled"))


if __name__ == "__main__":
    unittest.main()
