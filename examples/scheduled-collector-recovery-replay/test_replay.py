import hashlib
import json
import unittest

from replay import SEED, evaluate, replay


class ScheduledCollectorRecoveryReplayTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SEED.read_text(encoding="utf-8"))
        self.window = self.fixture["window"]
        self.case = next(
            case for case in self.fixture["cases"]
            if case["id"] == "fixture-case-verified-scheduled-run"
        )
        self.receipt = self.case["receipt"]
        self.snapshot = self.case["snapshot"]

    def evaluate_case(self):
        return evaluate(self.window, self.receipt, self.snapshot)

    def test_all_fixtures_match(self):
        report = replay(self.fixture)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(
            [row["decision"] for row in report["cases"]],
            ["VERIFIED", "PENDING", "PENDING"] + ["HOLD"] * 10,
        )
        self.assertTrue(all(row["matches_expected"] for row in report["cases"]))
        self.assertIs(report["fictional_fixture"], True)
        self.assertIs(report["live_checks_performed"], False)
        self.assertTrue(all(
            set(row) == {"case", "decision", "reason", "matches_expected"}
            for row in report["cases"]
        ))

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

    def test_freshness_and_run_start_boundary_are_inclusive(self):
        self.receipt["started_at"] = 95
        self.snapshot["captured_at"] = 95
        self.assertEqual(self.evaluate_case(), ("VERIFIED", "scheduled_snapshot_verified"))

    def test_capture_at_run_finish_and_evaluation_is_valid(self):
        self.receipt["finished_at"] = 125
        self.snapshot["captured_at"] = 125
        self.assertEqual(self.evaluate_case(), ("VERIFIED", "scheduled_snapshot_verified"))

    def test_capture_outside_run_holds(self):
        for timestamp in (93, 111):
            with self.subTest(timestamp=timestamp):
                self.snapshot["captured_at"] = timestamp
                self.assertEqual(self.evaluate_case(), ("HOLD", "snapshot_outside_run"))

    def test_receipt_finishing_in_the_future_holds(self):
        self.receipt["finished_at"] = 126
        self.assertEqual(self.evaluate_case(), ("HOLD", "receipt_outside_recovery_window"))

    def test_receipt_start_at_repair_time_holds(self):
        self.receipt["started_at"] = self.window["repaired_at"]
        self.assertEqual(self.evaluate_case(), ("HOLD", "receipt_outside_recovery_window"))

    def test_receipt_must_name_expected_source(self):
        self.receipt["source_id"] = "fixture-source-b"
        self.snapshot["source_id"] = "fixture-source-b"
        self.assertEqual(self.evaluate_case(), ("HOLD", "receipt_wrong_source"))

    def test_snapshot_must_match_receipt_reference(self):
        self.snapshot["snapshot_id"] = "fixture-snapshot-other"
        self.assertEqual(self.evaluate_case(), ("HOLD", "snapshot_reference_mismatch"))

    def test_malformed_checksum_holds(self):
        self.receipt["sha256"] = "missing"
        self.assertEqual(self.evaluate_case(), ("HOLD", "snapshot_claim_malformed"))

    def test_boolean_is_not_a_valid_byte_count(self):
        self.receipt["byte_count"] = True
        self.assertEqual(self.evaluate_case(), ("HOLD", "snapshot_claim_malformed"))

    def test_byte_count_uses_utf8_bytes(self):
        payload = "fixture-reading: lumière\n"
        raw = payload.encode("utf-8")
        self.snapshot["payload"] = payload
        self.receipt["sha256"] = hashlib.sha256(raw).hexdigest()
        self.receipt["byte_count"] = len(payload)
        self.assertEqual(self.evaluate_case(), ("HOLD", "snapshot_size_mismatch"))
        self.receipt["byte_count"] = len(raw)
        self.assertEqual(self.evaluate_case(), ("VERIFIED", "scheduled_snapshot_verified"))

    def test_invalid_utf8_payload_holds(self):
        self.snapshot["payload"] = "\ud800"
        self.assertEqual(self.evaluate_case(), ("HOLD", "snapshot_malformed"))


if __name__ == "__main__":
    unittest.main()
