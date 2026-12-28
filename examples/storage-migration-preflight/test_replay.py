"""Verify the fictional migration preflight and its refusal boundaries."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from replay import SEED, load_manifest_scanner, materialize, replay, replay_case


class MigrationPreflightTests(unittest.TestCase):
    def setUp(self):
        self.seed = json.loads(SEED.read_text(encoding="utf-8"))
        self.release = load_manifest_scanner()
        scratch = TemporaryDirectory(prefix="storage-migration-test-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        approved_root = self.root / "approval"
        files = self.seed["approved_files"]
        materialize(approved_root, files, self.release["valid_path"])
        self.approved, _ = self.release["scan_export"](approved_root, set(files))

    def evaluate(self, case_id="verified_handoff", **overrides):
        case = deepcopy(next(case for case in self.seed["cases"] if case["id"] == case_id))
        case.update(overrides)
        with TemporaryDirectory(dir=self.root) as scratch:
            return replay_case(Path(scratch), self.seed, self.approved, case, self.release)

    def test_seeded_outcomes_are_deterministic_and_leave_seed_unchanged(self):
        before = deepcopy(self.seed)
        expected = [{"case": case["id"], **case["expected"]} for case in self.seed["cases"]]
        for _ in range(2):
            with TemporaryDirectory(dir=self.root) as scratch:
                self.assertEqual(replay(Path(scratch), self.seed, self.release), expected)
        self.assertEqual(self.seed, before)

    def test_matching_copy_on_root_volume_is_held(self):
        self.assertEqual(self.evaluate("destination_on_root"),
                         {"decision": "HOLD", "reason": "destination_volume_mismatch"})

    def test_wrong_copy_time_volume_is_held_even_after_review_mount_matches(self):
        volume = {"at_copy": "fixture-root-volume", "at_review": self.seed["archive_volume"]}
        self.assertEqual(self.evaluate(destination_volume=volume)["reason"], "destination_volume_mismatch")

    def test_missing_review_volume_is_unverified(self):
        self.assertEqual(self.evaluate("mount_evidence_missing")["reason"], "destination_mount_unverified")

    def test_equal_length_copy_change_is_held(self):
        source = self.seed["approved_files"]["ledger/transfer.note"].encode("utf-8")
        case = next(case for case in self.seed["cases"] if case["id"] == "same_size_copy_mismatch")
        changed = case["destination_changes"]["ledger/transfer.note"].encode("utf-8")
        self.assertEqual(len(changed), len(source))
        self.assertNotEqual(changed, source)
        self.assertEqual(self.evaluate("same_size_copy_mismatch")["reason"], "copy_unverified")

    def test_matching_changed_source_and_copy_still_require_new_approval(self):
        changed = {"notes/readme.txt": "Reed packet opened.\n"}
        result = self.evaluate(source_changes=changed, destination_changes=changed)
        self.assertEqual(result, {"decision": "HOLD", "reason": "source_changed_since_verification"})

    def test_unlisted_file_blocks_the_copy(self):
        result = self.evaluate(destination_changes={"extra.txt": "Fictional extra file.\n"})
        self.assertEqual(result["reason"], "copy_unverified")

    def test_active_parent_reference_blocks_the_handoff(self):
        self.assertEqual(self.evaluate("active_reference")["reason"], "active_source_reference")

    def test_protected_exact_path_blocks_the_handoff(self):
        self.assertEqual(self.evaluate("protected_reference")["reason"], "protected_source_reference")

    def test_similar_named_reference_is_not_an_ancestor(self):
        self.assertEqual(self.evaluate()["decision"], "READY_FOR_REVIEW")

    def test_incomplete_or_invalid_dependency_evidence_is_held(self):
        for evidence in ({"complete": False, "active": [], "protected": []},
                         {"complete": True, "active": ["../fixture"], "protected": []},
                         {"complete": True, "active": []}):
            with self.subTest(evidence=evidence):
                self.assertEqual(self.evaluate(dependencies=evidence)["reason"], "dependency_review_incomplete")

    def test_invalid_fixture_path_is_rejected_before_materialization(self):
        target = self.root / "fixture"
        files = {"valid.txt": "Fixture\n", "../escaped.txt": "Fixture\n"}
        with self.assertRaises(self.release["CreateError"]):
            materialize(target, files, self.release["valid_path"])
        self.assertFalse(target.exists())
        self.assertFalse((self.root / "escaped.txt").exists())


if __name__ == "__main__":
    unittest.main()
