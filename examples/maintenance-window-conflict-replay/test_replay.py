import json
import unittest

from replay import SEED, evaluate, replay


class MaintenanceWindowConflictReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.request = self.fixture["request"]
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-same-volume-overlap"
        )
        self.inventory = self.case["inventory"]
        self.job = self.inventory["jobs"][0]

    def evaluate_case(self):
        return evaluate(self.request, self.inventory)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["READY_FOR_REVIEW"] * 3 + ["DEFER", "DEFER", "HOLD", "READY_FOR_REVIEW"]
            + ["HOLD"] * 4 + ["DEFER"],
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

    def test_inventory_at_exact_freshness_limit_is_accepted(self):
        self.inventory["observed_at"] = 80
        self.assertEqual(self.evaluate_case()["decision"], "DEFER")

    def test_future_inventory_cannot_clear_the_window(self):
        self.inventory.update(observed_at=96, jobs=[])
        self.assertEqual(self.evaluate_case()["reason"], "inventory_outside_freshness_window")

    def test_duplicate_jobs_are_rejected(self):
        self.inventory["jobs"].append(self.job.copy())
        self.assertEqual(self.evaluate_case()["reason"], "duplicate_job")

    def test_job_starting_at_the_requested_end_is_clear(self):
        self.job.update(start=130, end=140)
        self.assertEqual(self.evaluate_case()["decision"], "READY_FOR_REVIEW")

    def test_job_starting_one_tick_before_the_requested_end_conflicts(self):
        self.job.update(start=129, end=140)
        self.assertEqual(
            self.evaluate_case(),
            {
                "decision": "DEFER",
                "reason": "shared_volume_conflict",
                "jobs": ["fixture-job-backup"],
            },
        )

    def test_running_job_remains_a_conflict_without_a_confirmed_end(self):
        self.job.update(state="running", start=90, end=106)
        self.assertEqual(self.evaluate_case()["decision"], "DEFER")

    def test_incomplete_inventory_keeps_empty_volume_uncertain(self):
        self.inventory.update(complete=False, jobs=[])
        self.assertEqual(self.evaluate_case()["decision"], "HOLD")

    def test_finished_job_requires_completion_in_the_observed_window(self):
        self.job.update(state="finished", start=80, end=115)
        for timestamp in (79, 94, True, None):
            with self.subTest(timestamp=timestamp):
                self.job["completed_at"] = timestamp
                self.assertEqual(self.evaluate_case()["reason"], "job_state_unverified")
        self.job["completed_at"] = 93
        self.assertEqual(self.evaluate_case()["decision"], "READY_FOR_REVIEW")

    def test_stale_scheduled_state_on_other_volume_does_not_block(self):
        self.job.update(start=70, end=85, volume_id="fixture-volume-other")
        self.assertEqual(self.evaluate_case()["decision"], "READY_FOR_REVIEW")

    def test_invalid_requested_window_holds(self):
        for start in (94, 130, True):
            with self.subTest(start=start):
                self.request["start"] = start
                self.assertEqual(self.evaluate_case()["reason"], "request_window_invalid")

    def test_malformed_job_window_blocks_clearance(self):
        self.job["end"] = self.job["start"]
        self.assertEqual(self.evaluate_case()["reason"], "job_malformed")

    def test_unverified_state_takes_precedence_over_a_known_conflict(self):
        self.inventory["jobs"].append({
            **self.job, "job_id": "fixture-job-restore", "start": 80, "end": 90
        })
        self.assertEqual(
            self.evaluate_case(),
            {
                "decision": "HOLD",
                "reason": "job_state_unverified",
                "jobs": ["fixture-job-restore"],
            },
        )


if __name__ == "__main__":
    unittest.main()
