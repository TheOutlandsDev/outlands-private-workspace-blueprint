import json
import unittest

from replay import SEED, evaluate, replay


class ShutdownSaveConfirmationReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.request = self.fixture["request"]
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-final-save-and-graceful-exit"
        )
        self.save = self.case["save"]
        self.runtime = self.case["runtime"]

    def evaluate_case(self):
        return evaluate(self.request, self.save, self.runtime)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["READY_FOR_BACKUP_REVIEW", "PENDING"] + ["HOLD"] * 12,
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

    def test_runtime_observation_at_exact_freshness_limit_is_accepted(self):
        self.runtime["observed_at"] = 90
        self.assertEqual(
            self.evaluate_case(),
            ("READY_FOR_BACKUP_REVIEW", "final_save_and_graceful_exit_confirmed"),
        )

    def test_save_at_request_and_exit_at_same_tick_are_accepted(self):
        self.save["committed_at"] = self.request["requested_at"]
        self.runtime["exited_at"] = self.request["requested_at"]
        self.assertEqual(self.evaluate_case()[0], "READY_FOR_BACKUP_REVIEW")

    def test_exit_observation_at_exact_evaluation_time_is_accepted(self):
        self.runtime.update(observed_at=100, exited_at=100)
        self.assertEqual(self.evaluate_case()[0], "READY_FOR_BACKUP_REVIEW")

    def test_future_runtime_observation_holds(self):
        self.runtime["observed_at"] = 101
        self.assertEqual(
            self.evaluate_case(), ("HOLD", "runtime_observation_outside_freshness_window")
        )

    def test_exit_outside_observed_shutdown_interval_holds(self):
        for timestamp in (69, 99):
            with self.subTest(timestamp=timestamp):
                self.runtime["exited_at"] = timestamp
                self.assertEqual(self.evaluate_case(), ("HOLD", "exit_outside_shutdown_window"))

    def test_save_from_other_instance_holds(self):
        self.save["instance_id"] = "fixture-instance-other"
        self.assertEqual(self.evaluate_case(), ("HOLD", "save_scope_mismatch"))

    def test_runtime_from_other_run_holds(self):
        self.runtime["run_id"] = "fixture-run-other"
        self.assertEqual(self.evaluate_case(), ("HOLD", "runtime_scope_mismatch"))

    def test_running_state_cannot_carry_exit_details(self):
        self.runtime["state"] = "running"
        self.assertEqual(self.evaluate_case(), ("HOLD", "runtime_observation_malformed"))

    def test_forced_exit_holds_even_with_zero_code(self):
        self.runtime["exit_kind"] = "forced"
        self.assertEqual(self.evaluate_case(), ("HOLD", "forced_exit"))

    def test_save_commit_receipt_requires_boolean(self):
        self.save["committed"] = 1
        self.assertEqual(self.evaluate_case(), ("HOLD", "save_malformed"))

    def test_exit_code_requires_nonnegative_integer(self):
        for code in (False, "0", -1, None):
            with self.subTest(code=code):
                self.runtime["exit_code"] = code
                self.assertEqual(self.evaluate_case(), ("HOLD", "runtime_observation_malformed"))

    def test_request_time_cannot_be_in_the_future(self):
        self.request["requested_at"] = 101
        self.assertEqual(self.evaluate_case(), ("HOLD", "request_malformed"))


if __name__ == "__main__":
    unittest.main()
