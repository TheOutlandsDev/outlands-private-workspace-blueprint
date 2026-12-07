#!/usr/bin/env python3
"""Reconcile fictional Git, source, and delivery observations by project."""

import json
from pathlib import Path


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "project-metrics.json"


def by_project(rows):
    projects = {}
    for row in rows:
        project = row["project"]
        if project in projects:
            raise ValueError("Duplicate project observation in one evidence group")
        projects[project] = row
    return projects


def optional_flag(row, field):
    value = row.get(field)
    if value is not None and type(value) is not bool:
        raise ValueError(f"{field} must be a boolean or null")
    return value


def reconcile(groups):
    git = by_project(groups["git"])
    source = by_project(groups["source"])
    delivery = by_project(groups["delivery"])
    projects = []
    for project in sorted(git.keys() | source.keys() | delivery.keys()):
        git_report = git.get(project, {})
        source_report = source.get(project, {})
        scan_ok = optional_flag(source_report, "scan_ok")
        files = source_report.get("files")
        if files is not None and (type(files) is not int or files < 0):
            raise ValueError("File count must be a nonnegative integer or null")

        checks_reporting = None
        if project in delivery:
            reports = delivery[project]["reports"]
            if not isinstance(reports, list) or any(type(item) is not bool for item in reports):
                raise ValueError("Delivery observations must be a list of booleans")
            checks_reporting = sum(reports)

        projects.append({
            "project": project,
            "git_initialized": optional_flag(git_report, "initialized"),
            "git_clean": optional_flag(git_report, "clean"),
            "source_scan_ok": scan_ok,
            "source_files": files if scan_ok is True else None,
            "delivery_checks_reporting": checks_reporting,
        })
    return {"projects": projects}


def main():
    groups = json.loads(FIXTURE.read_text(encoding="utf-8"))
    print(json.dumps(reconcile(groups), indent=2))


if __name__ == "__main__":
    main()
