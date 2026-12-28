"""Check the incident advisory fixture and rejection boundaries."""

import copy
import json
import unittest

from replay import SEED, evaluate, replay


class IncidentAdvisoryTests(unittest.TestCase):
    def setUp(self):
        self.seed = json.loads(SEED.read_text(encoding="utf-8"))
        self.misses = [self.seed["polls"][name] for name in ("miss_80", "miss_90", "miss_100")]

    def test_seeded_cases_are_unchanged_and_deterministic(self):
        before = copy.deepcopy(self.seed)
        expected = [{"case": case["id"], **case["expected"]} for case in self.seed["cases"]]
        self.assertEqual(replay(self.seed), expected)
        self.assertEqual(replay(self.seed), expected)
        self.assertEqual(self.seed, before)

    def test_missing_heartbeat_leaves_evidence_unknown(self):
        self.misses[-1].pop("heartbeat")
        result = evaluate(self.misses, 102)
        self.assertEqual((result["decision"], result["reason"]), ("unknown", "evidence_missing"))

    def test_non_boolean_observation_is_unverified(self):
        self.misses[-1]["witnesses"][0]["reachable"] = "false"
        result = evaluate(self.misses, 102)
        self.assertEqual((result["decision"], result["reason"]), ("unknown", "evidence_unverified"))

    def test_stale_or_future_poll_never_advises(self):
        for when in (99, 115):
            with self.subTest(when=when):
                result = evaluate(self.misses, when)
                self.assertEqual(result["decision"], "unknown")
                self.assertEqual(result["reason"], "latest_poll_stale_or_future")
                self.assertIsNone(result["recommendation"])

    def test_replayed_or_reversed_polls_never_count(self):
        for history in ([self.misses[0], self.misses[2], self.misses[2]], list(reversed(self.misses))):
            with self.subTest(history=history):
                result = evaluate(history, 102)
                self.assertEqual(result["reason"], "poll_order_unverified")
                self.assertEqual(result["consecutive_misses"], 0)

    def test_missed_poll_breaks_the_streak(self):
        earlier, _, latest = self.misses
        result = evaluate([earlier, latest], 102)
        self.assertEqual((result["decision"], result["consecutive_misses"]), ("wait", 1))

    def test_observer_change_breaks_the_streak(self):
        self.misses[-1]["witnesses"][0]["source"] = "fixture-observer-c"
        result = evaluate(self.misses, 102)
        self.assertEqual((result["decision"], result["consecutive_misses"]), ("wait", 1))

    def test_witness_order_does_not_change_the_streak(self):
        self.misses[-1]["witnesses"].reverse()
        result = evaluate(self.misses, 102)
        self.assertEqual((result["decision"], result["consecutive_misses"]), ("advisory", 3))

    def test_duplicate_source_is_not_independent(self):
        self.misses[-1]["heartbeat"]["source"] = "fixture-observer-a"
        result = evaluate(self.misses, 102)
        self.assertEqual((result["decision"], result["reason"]), ("unknown", "independence_unverified"))

    def test_advisory_expires_at_the_exact_boundary(self):
        before = evaluate(self.misses, 109)
        self.assertEqual((before["recommendation"], before["expires_at"]), ("inspect_console", 110))
        expired = evaluate(self.misses, 110)
        self.assertEqual((expired["decision"], expired["reason"]), ("unknown", "confirmation_expired"))
        self.assertIsNone(expired["recommendation"])

    def test_received_heartbeat_clears_a_previous_streak(self):
        self.misses[-1]["heartbeat"]["received"] = True
        result = evaluate(self.misses, 102)
        self.assertEqual((result["decision"], result["consecutive_misses"]), ("no_action", 0))

    def test_invalid_clock_leaves_evidence_unknown(self):
        result = evaluate(self.misses, True)
        self.assertEqual((result["decision"], result["reason"]), ("unknown", "clock_unverified"))


if __name__ == "__main__":
    unittest.main()
