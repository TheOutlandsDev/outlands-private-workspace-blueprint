"""Verify the seeded round trip and fail-closed trace boundaries."""

from copy import deepcopy
import json
import unittest

from replay import SEED, replay, verify


class ToolCallVerificationTests(unittest.TestCase):
    def setUp(self):
        self.seed = json.loads(SEED.read_text(encoding="utf-8"))
        self.contract = self.seed["contract"]
        self.trace = [deepcopy(self.seed["events"][name]) for name in ("request", "result", "answer")]

    def expect_hold(self, reason, trace=None):
        actual = verify(self.contract, self.trace if trace is None else trace)
        self.assertEqual(actual, {"decision": "HOLD", "reason": reason})

    def test_seeded_cases_are_deterministic_and_leave_input_unchanged(self):
        before = deepcopy(self.seed)
        expected = [{"case": case["id"], **case["expected"]} for case in self.seed["cases"]]
        self.assertEqual(replay(self.seed), expected)
        self.assertEqual(replay(self.seed), expected)
        self.assertEqual(self.seed, before)

    def test_exact_answer_without_receipt_is_held(self):
        self.expect_hold("execution_receipt_missing", [self.trace[0], self.trace[2]])

    def test_completed_read_without_final_answer_is_held(self):
        self.expect_hold("final_answer_missing", self.trace[:2])

    def test_matching_out_of_scope_request_and_receipt_are_held(self):
        self.trace[0]["fixture_id"] = "orchid-card"
        self.trace[1]["fixture_id"] = "orchid-card"
        self.expect_hold("request_outside_scope")

    def test_receipt_must_match_the_approved_fixture(self):
        self.trace[1]["fixture_id"] = "orchid-card"
        self.expect_hold("execution_scope_mismatch")

    def test_receipt_from_another_attempt_is_held(self):
        self.trace[1]["attempt_id"] = "fictional-garden-attempt"
        self.expect_hold("attempt_mismatch")

    def test_answer_from_another_call_is_held(self):
        self.trace[2]["call_id"] = "fictional-read-2"
        self.expect_hold("call_id_mismatch")

    def test_exact_answer_does_not_clear_mismatched_read_content(self):
        self.trace[1]["content"] = self.contract["expected_read"].rstrip("\n")
        self.expect_hold("fixture_content_mismatch")

    def test_answer_whitespace_and_case_are_significant(self):
        expected = self.contract["expected_answer"]
        for answer in (expected + "\n", " " + expected, expected.lower()):
            with self.subTest(answer=answer):
                self.trace[2]["text"] = answer
                self.expect_hold("answer_mismatch")

    def test_reordered_or_duplicate_receipts_are_held(self):
        request, receipt, answer = self.trace
        for trace in ([receipt, request, answer], [request, receipt, receipt, answer]):
            self.expect_hold("event_order_unverified", trace)

    def test_unconfirmed_execution_is_held(self):
        self.trace[1]["status"] = "failed"
        self.expect_hold("tool_execution_unconfirmed")

    def test_empty_expected_answer_cannot_authorize_a_trace(self):
        self.contract["expected_answer"] = ""
        self.expect_hold("contract_unverified")

    def test_unexpected_fields_and_invalid_call_ids_are_held(self):
        self.expect_hold("trace_record_unverified", [{**self.trace[0], "extra": True}, *self.trace[1:]])
        self.trace[0]["call_id"] = "../fixture"
        self.expect_hold("trace_record_unverified")


if __name__ == "__main__":
    unittest.main()
