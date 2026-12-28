import json
import unittest

from replay import SEED, evaluate, replay


class MaintenanceStartRecheckReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.request = self.fixture["request"]
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-approved-empty-recheck"
        )
        self.approval = self.case["approval"]
        self.recheck = self.case["recheck"]

    def evaluate_case(self):
        return evaluate(self.request, self.approval, self.recheck)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["READY_FOR_REVIEW", "DEFER"] + ["HOLD"] * 12,
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["execution_performed"], False)

    def test_wrong_expectation_fails_replay(self):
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

    def test_recheck_at_exact_freshness_limit_can_pass(self):
        self.recheck["observed_at"] = 95
        self.assertEqual(
            self.evaluate_case(), ("READY_FOR_REVIEW", "approved_target_rechecked_empty")
        )

    def test_window_opening_and_recheck_at_evaluation_are_inclusive(self):
        self.approval["opens_at"] = 100
        self.recheck["observed_at"] = 100
        self.assertEqual(
            self.evaluate_case(), ("READY_FOR_REVIEW", "approved_target_rechecked_empty")
        )

    def test_approval_and_observation_in_same_tick_can_pass(self):
        self.approval["issued_at"] = 98
        self.assertEqual(
            self.evaluate_case(), ("READY_FOR_REVIEW", "approved_target_rechecked_empty")
        )

    def test_fresh_recheck_before_approval_or_opening_holds(self):
        for field in ("issued_at", "opens_at"):
            with self.subTest(field=field):
                earlier = self.approval[field]
                self.approval[field] = 99
                self.assertEqual(
                    self.evaluate_case(), ("HOLD", "recheck_predates_start_window")
                )
                self.approval[field] = earlier

    def test_approval_expiration_is_exclusive(self):
        self.approval["expires_at"] = 101
        self.assertEqual(self.evaluate_case()[0], "READY_FOR_REVIEW")
        self.approval["expires_at"] = 100
        self.assertEqual(self.evaluate_case(), ("HOLD", "approval_expired"))

    def test_approval_must_be_issued_after_plan_and_by_evaluation(self):
        for issued in (49, 101):
            with self.subTest(issued=issued):
                self.approval["issued_at"] = issued
                self.assertEqual(self.evaluate_case(), ("HOLD", "approval_issue_time_invalid"))

    def test_approval_must_match_target_and_instance(self):
        for field, value in (
            ("target_id", "fixture-target-other"),
            ("instance_id", "fixture-instance-other"),
        ):
            with self.subTest(field=field):
                matching = self.approval[field]
                self.approval[field] = value
                self.assertEqual(self.evaluate_case(), ("HOLD", "approval_scope_mismatch"))
                self.approval[field] = matching

    def test_recheck_must_match_plan(self):
        self.recheck["plan_id"] = "fixture-plan-other"
        self.assertEqual(self.evaluate_case(), ("HOLD", "recheck_scope_mismatch"))

    def test_planning_count_does_not_override_fresh_count(self):
        self.request["planned_sessions"] = 1
        self.assertEqual(
            self.evaluate_case(), ("READY_FOR_REVIEW", "approved_target_rechecked_empty")
        )

    def test_unusable_session_counts_hold(self):
        for count in (False, -1, "0", None):
            with self.subTest(count=count):
                self.recheck["active_sessions"] = count
                self.assertEqual(self.evaluate_case(), ("HOLD", "recheck_malformed"))

    def test_inverted_approval_window_holds(self):
        self.approval["expires_at"] = self.approval["opens_at"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "approval_malformed"))

    def test_future_plan_is_invalid(self):
        self.request["planned_at"] = 101
        self.assertEqual(self.evaluate_case(), ("HOLD", "request_malformed"))


if __name__ == "__main__":
    unittest.main()
