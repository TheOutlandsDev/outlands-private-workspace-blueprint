import json
import unittest

from replay import SEED, evaluate, replay


class ClientAcceptanceReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-verified-reconnect"
        )
        self.maintenance = self.case["maintenance"]
        self.join = self.case["join"]
        self.reconnect = self.case["reconnect"]

    def evaluate_case(self):
        return evaluate(self.maintenance, self.join, self.reconnect)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["live_checks_performed"], False)
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["PENDING", "PENDING", "HOLD", "HOLD", "ACCEPTED"] + ["HOLD"] * 7,
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))

    def test_wrong_expectation_fails(self):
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

    def test_freshness_and_evaluation_limits_are_inclusive(self):
        self.maintenance["finished_at"] = 95
        self.join["observed_at"] = 95
        self.reconnect["observed_at"] = 125
        self.assertEqual(self.evaluate_case(), ("ACCEPTED", "client_checkpoint_verified"))

    def test_recent_join_before_maintenance_completion_holds(self):
        self.maintenance["finished_at"] = 111
        self.assertEqual(self.evaluate_case(), ("HOLD", "join_outside_window"))

    def test_matching_join_and_reconnect_timestamp_holds(self):
        self.reconnect["observed_at"] = self.join["observed_at"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "reconnect_not_after_join"))

    def test_earlier_run_join_holds_even_with_current_reconnect(self):
        self.join["run_id"] = "fixture-run-earlier"
        self.assertEqual(self.evaluate_case(), ("HOLD", "join_wrong_run"))

    def test_missing_join_cannot_be_replaced_by_reconnect(self):
        self.assertEqual(
            evaluate(self.maintenance, None, self.reconnect), ("PENDING", "join_missing")
        )

    def test_missing_or_invalid_checkpoint_holds(self):
        for checkpoint in (None, True, "", "unknown"):
            with self.subTest(checkpoint=checkpoint):
                self.reconnect["checkpoint"] = checkpoint
                self.assertEqual(
                    self.evaluate_case(), ("HOLD", "reconnect_checkpoint_malformed")
                )

    def test_malformed_evidence_holds(self):
        for timestamp in (True, "110", -1, None):
            with self.subTest(timestamp=timestamp):
                self.join["observed_at"] = timestamp
                self.assertEqual(self.evaluate_case(), ("HOLD", "join_malformed"))

    def test_inverted_maintenance_window_holds(self):
        self.maintenance["evaluated_at"] = 89
        self.assertEqual(self.evaluate_case(), ("HOLD", "maintenance_malformed"))

    def test_service_health_requires_boolean(self):
        self.maintenance["service_healthy"] = "healthy"
        self.assertEqual(self.evaluate_case(), ("HOLD", "maintenance_malformed"))


if __name__ == "__main__":
    unittest.main()
