#!/usr/bin/env python3
"""Verify a fictional export and project revision-bound checks into a dashboard."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from runpy import run_path

HERE = Path(__file__).resolve().parent
CHECKS = {
    "source-check": ("source", "Source check", "Review the release source."),
    "browser-check": ("browser", "Browser check", "Verify the release in Chromium."),
    "restore-check": ("restore", "Restore check", "Verify a disposable restore."),
}
CASES = {"ready": "Current evidence", "stale": "Stale evidence", "incomplete": "Incomplete evidence"}


def manifest_result(fixtures, expected_digest, verifier):
    manifest = fixtures / "manifest.example.json"
    try:
        report = verifier["verify"](manifest, fixtures / "export")
        if sha256(manifest.read_bytes()).hexdigest() != expected_digest:
            return {"verified": False, "files_checked": report["files_checked"]}
    except (verifier["ReleaseError"], OSError, ValueError):
        return {"verified": False, "files_checked": 0}
    return {"verified": True, "files_checked": report["files_checked"]}


def seed_ledger(case, candidate, previous, stage_kinds):
    if set(case) != set(CHECKS):
        raise ValueError("Unexpected fictional evidence coverage.")
    revisions = {"candidate": candidate, "previous": previous}
    checks, observed = [], {}
    for check_id, (stage, _, claim) in CHECKS.items():
        selected = case[check_id]
        row = {"id": check_id, "stage": stage, "claim": claim, "status": "NOT_RUN", "evidence": None}
        if selected != "not-run":
            reference = f"fictional-{check_id}-{selected}"
            row.update(status="PASS", evidence={"kind": stage_kinds[stage], "reference": reference})
            observed[reference] = revisions[selected]
        checks.append(row)
    return {"schema_version": 1, "project": "paper-finch", "checks": checks}, observed


def readiness(ledger, observed, candidate, manifest):
    rows = []
    holds = [] if manifest["verified"] else ["Release file verification failed."]
    recorded = {check["id"]: check for check in ledger["checks"]}
    for check_id, (_, label, _) in CHECKS.items():
        check = recorded.get(check_id, {"status": "NOT_RUN", "evidence": None})
        status, evidence = check["status"], check["evidence"]
        revision = observed.get(evidence["reference"]) if evidence else None
        state = status
        if status == "PASS" and revision != candidate:
            state = "STALE" if revision else "UNBOUND"
            holds.append(f"Rerun {label.lower()} for the candidate revision.")
        elif status != "PASS":
            holds.append(f"{label} is {status}.")
        rows.append({"check": label, "status": status, "state": state, "revision": revision})
    return {"decision": "Hold for review" if holds else "Ready for review", "holds": holds, "checks": rows}


def replay(seed):
    candidate, previous = seed["candidate_revision"], seed["previous_revision"]
    if (candidate == previous or any(not re.fullmatch(r"[0-9a-f]{40}", r) for r in (candidate, previous))
            or set(seed["cases"]) != set(CASES)):
        raise ValueError("Invalid fictional revisions or cases.")
    release = HERE.parent / "release-manifest"
    verifier = run_path(str(release / "verify_release.py"))
    manifest = manifest_result(release / "fixtures", seed["manifest_sha256"], verifier)
    ledger_tool = run_path(str(HERE.parent / "evidence-ledger" / "check_ledger.py"))
    snapshots = {}
    for name in CASES:
        ledger, observed = seed_ledger(seed["cases"][name], candidate, previous, ledger_tool["STAGE_KIND"])
        ledger_tool["validate"](ledger)
        snapshots[name] = readiness(ledger, observed, candidate, manifest)
    return {"project": seed["project"], "candidate_revision": candidate, "manifest": manifest, "cases": snapshots}


def render(report):
    file_count = report["manifest"]["files_checked"]
    unit = "file" if file_count == 1 else "files"
    values = {
        "PROJECT": escape(report["project"]),
        "REVISION": escape(report["candidate_revision"]),
        "MANIFEST": ("Verified · " if report["manifest"]["verified"] else "Verification failed · ")
                    + f"{file_count} {unit} checked",
    }
    buttons, panels = [], []
    for name, title in CASES.items():
        case = report["cases"][name]
        active = name == "ready"
        buttons.append(f'<button type="button" aria-controls="{name}" aria-pressed="{str(active).lower()}">{title}</button>')
        rows = []
        for row in case["checks"]:
            revision = row["revision"] or "No observation"
            rows.append(
                f'<tr><th scope="row">{escape(row["check"])}</th><td>{escape(row["status"])}</td>'
                f'<td>{escape(row["state"])}</td><td><code>{escape(revision)}</code></td></tr>'
            )
        holds = ''.join(f'<li>{escape(reason)}</li>' for reason in case["holds"])
        action = f'<ul class="holds">{holds}</ul>' if holds else '<p class="summary">All required checks passed for this revision.</p>'
        panels.append(
            f'<section class="snapshot" id="{name}" data-held="{str(bool(holds)).lower()}"'
            f' aria-labelledby="{name}-heading"{" hidden" if not active else ""}>'
            f'<h2 id="{name}-heading" class="decision">{escape(case["decision"])}</h2>{action}'
            '<table><caption>Required checks</caption><thead><tr><th scope="col">Check</th>'
            '<th scope="col">Result</th><th scope="col">Readiness</th><th scope="col">Observed revision</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></section>'
        )
    values.update(BUTTONS="".join(buttons), PANELS="".join(panels))
    template = (HERE / "dashboard.html").read_text(encoding="utf-8")
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda match: values[match[1]], template)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", action="store_true", help="Write the self-contained dashboard to stdout.")
    args = parser.parse_args()
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    report = replay(seed)
    print(render(report) if args.dashboard else json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
