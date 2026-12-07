"""Tests for the fictional project coverage report."""

import json
from pathlib import Path
import unittest

from replay import reconcile


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def read_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class CoverageTests(unittest.TestCase):
    def test_frozen_report(self):
        groups = read_fixture("project-metrics.json")
        self.assertEqual(reconcile(groups), read_fixture("expected-report.json"))

    def test_measured_zero_and_missing_source_are_distinct(self):
        groups = read_fixture("project-metrics.json")
        _, juniper, willow = reconcile(groups)["projects"]
        self.assertIs(juniper["git_clean"], False)
        self.assertIs(juniper["source_scan_ok"], True)
        self.assertIs(type(juniper["source_files"]), int)
        self.assertEqual(juniper["source_files"], 0)
        self.assertIs(willow["git_initialized"], True)
        self.assertIsNone(willow["git_clean"])
        self.assertIsNone(willow["source_scan_ok"])
        self.assertIsNone(willow["source_files"])
        self.assertIsNone(willow["delivery_checks_reporting"])

    def test_failed_source_scan_does_not_publish_a_file_count(self):
        groups = read_fixture("project-metrics.json")
        groups["source"][1]["scan_ok"] = False
        juniper = reconcile(groups)["projects"][1]
        self.assertIs(juniper["source_scan_ok"], False)
        self.assertIsNone(juniper["source_files"])

    def test_delivery_evidence_can_report_zero(self):
        groups = read_fixture("project-metrics.json")
        groups["delivery"].append({"project": "Juniper", "reports": [False]})
        _, juniper, willow = reconcile(groups)["projects"]
        self.assertEqual(juniper["delivery_checks_reporting"], 0)
        self.assertIsNone(willow["delivery_checks_reporting"])

    def test_duplicate_observations_are_rejected(self):
        groups = read_fixture("project-metrics.json")
        groups["source"].append(groups["source"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate project observation"):
            reconcile(groups)


if __name__ == "__main__":
    unittest.main()
