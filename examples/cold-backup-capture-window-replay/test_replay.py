import json
import unittest

from replay import SEED, evaluate, replay


class ColdBackupCaptureWindowReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.request = self.fixture["request"]
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-completed-cold-capture"
        )
        self.shutdown = self.case["shutdown"]
        self.capture = self.case["capture"]
        self.coverage = self.case["coverage"]

    def evaluate_case(self):
        return evaluate(self.request, self.shutdown, self.capture, self.coverage)

    def set_writer_interval(self, start, stop):
        self.coverage["writer_intervals"] = [{
            "writer_id": "fixture-writer-test", "started_at": start, "stopped_at": stop
        }]

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["READY_FOR_REVIEW"] + ["HOLD"] * 14,
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["execution_performed"], False)

    def test_incorrect_expected_decision_fails_the_replay(self):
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

    def test_coverage_can_match_both_capture_endpoints_exactly(self):
        self.coverage.update(observed_from=85, observed_through=100, writer_intervals=[])
        self.assertEqual(
            self.evaluate_case(), ("READY_FOR_REVIEW", "stopped_capture_window_verified")
        )

    def test_capture_start_at_shutdown_tick_holds(self):
        self.capture["started_at"] = self.shutdown["exited_at"]
        self.assertEqual(
            self.evaluate_case(), ("HOLD", "capture_started_before_confirmed_stop")
        )

    def test_writer_stop_at_capture_start_holds(self):
        self.set_writer_interval(75, self.capture["started_at"])
        self.assertEqual(self.evaluate_case(), ("HOLD", "writer_active_during_capture"))

    def test_writer_start_at_capture_finish_holds(self):
        self.set_writer_interval(self.capture["finished_at"], None)
        self.assertEqual(self.evaluate_case(), ("HOLD", "writer_active_during_capture"))

    def test_active_writer_from_before_observation_holds(self):
        self.set_writer_interval(60, None)
        self.assertEqual(self.evaluate_case(), ("HOLD", "writer_active_during_capture"))

    def test_wrong_shutdown_checkpoint_holds_even_with_matching_backup(self):
        self.shutdown["checkpoint_id"] = "fixture-checkpoint-older"
        self.assertEqual(self.evaluate_case(), ("HOLD", "shutdown_checkpoint_mismatch"))

    def test_missing_capture_holds(self):
        self.assertEqual(
            evaluate(self.request, self.shutdown, None, self.coverage),
            ("HOLD", "capture_missing"),
        )

    def test_capture_finishing_after_evaluation_holds(self):
        self.capture["finished_at"] = 121
        self.assertEqual(self.evaluate_case(), ("HOLD", "capture_malformed"))

    def test_future_writer_coverage_holds(self):
        self.coverage["observed_through"] = 121
        self.assertEqual(self.evaluate_case(), ("HOLD", "coverage_malformed"))

    def test_wrong_volume_writer_coverage_holds(self):
        self.coverage["volume_id"] = "fixture-volume-other"
        self.assertEqual(self.evaluate_case(), ("HOLD", "coverage_scope_mismatch"))

    def test_inverted_or_future_writer_interval_holds(self):
        for start, stop in ((90, 89), (111, None), (104, 111)):
            with self.subTest(start=start, stop=stop):
                self.set_writer_interval(start, stop)
                self.assertEqual(self.evaluate_case(), ("HOLD", "writer_interval_malformed"))

    def test_writer_interval_requires_explicit_stop_or_open_state(self):
        del self.coverage["writer_intervals"][1]["stopped_at"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "writer_interval_malformed"))

    def test_coverage_completeness_requires_boolean(self):
        self.coverage["complete"] = 1
        self.assertEqual(self.evaluate_case(), ("HOLD", "coverage_malformed"))


if __name__ == "__main__":
    unittest.main()
