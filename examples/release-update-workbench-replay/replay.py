#!/usr/bin/env python3
"""Replay plan approval and private handoff with the pinned public Workbench CLI."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "examples/capture-v1.json": (1339, "8e3c946d22af1308f2803fdf434a6689277ab7a199214ad7b4749cb793b306ef"),
    "examples/capture-v2.json": (1336, "6a881329774bdb31644d2389d99ee6d19bfc2acf63652dfe27e53e5fc38eda7a"),
    "examples/package-v1/bin/component.txt": (34, "9c8a9affdb0710fcd51854ae933e56c54b580815d469674c404f425205f1eac5"),
    "examples/package-v1/obsolete.txt": (23, "2f3b3c2083a32b9ee4f0246db32cbb4ad9025f276978b887856623be9aa4b65a"),
    "examples/package-v1/requirements.lock": (211, "e98787a7a9857d83c6432ad9c8b19735ead649b301c1e7f1c638c2de25c89af8"),
    "examples/package-v1/settings/sample.json": (18, "b172fd8708b3b74b0cbb84d893b75e0c1b8990da247f96556db30cec354ca2be"),
    "examples/package-v2/bin/component.txt": (34, "99bc42c69e8d48a5145bacfd82ba648a3adc1c10890c63a4ef53604e5d61886c"),
    "examples/package-v2/notes.txt": (25, "2693a6c15eb8789dad57bf50841b1ce3529cf89554669e33ba1f8bbccadad541"),
    "examples/package-v2/requirements.lock": (211, "144540980c4becb0306742bebef135398efd4c9f28257199fb6e0909d91f0611"),
    "examples/package-v2/settings/sample.json": (18, "b172fd8708b3b74b0cbb84d893b75e0c1b8990da247f96556db30cec354ca2be"),
    "releases/__init__.py": (63, "66bc44b81e9546fe7f4e0da390d96adc85e80a28f3198885d7e208f2c150910e"),
    "releases/application.py": (8922, "0cbcd304cd4d56fa3af8428616fe18a4315251a761728c5484fcb1bc0f702096"),
    "releases/artifacts.py": (3298, "0f169501bbeeeed5c1e9a35d17ed79e9741d1e89bed723b5af3ba08cc831856a"),
    "releases/contracts.py": (5990, "898f11cc3bd4d6b58d1e14b6a7d9488f935492f9b17a93bae455a61f6576ef36"),
    "releases/engine.py": (5082, "a19605ce56e4f137a4a51029321561dd89de9a4aceb8a3c87bb198c3f4107e19"),
    "releases/journal.py": (6997, "c4b31d1ef78cc247e21bbad05d2108e974aee6eaecb8bffb9b2e896450a8f3b9"),
    "releases/runtime.py": (6742, "e0a2cc1196eee650cb4fb10bae465de83ddfdd6cc67bc8e90170a1ba1cb11015"),
    "releases/schema.sql": (398, "3f9cc678c8ff5abd2c99f74f44263b318dc16e7690eb0fd5745df4b80ed2044f"),
    "releases/vendor/__init__.py": (52, "eb915053ace1e183fa0d7d12bdadb8dc403c8abb4b10f93fb4a003112de19c2c"),
    "releases/vendor/lock_diff.py": (11311, "897efe906c8f7253d3fb2299b53bef628f66fc4bf833d41811ab0f4dc9d3bcf6"),
    "releases/vendor/preflight.py": (20450, "713013b067d694e2b99c4e6679b23203d5f2aaadf03ea6276bb381a7c290a83d"),
    "releases/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "workbench.py": (2673, "7b5cd2683379d97d07af259cfb99b7ce7e61ce68396f8d11485c3ce62a146a62"),
}

BLOCKERS = [
    "BACKUP_ASSERTION_REQUIRED", "DEPENDENCY_REVIEW_REQUIRED", "READINESS_ASSERTION_REQUIRED",
    "REMOVALS_REQUIRE_REVIEW", "STOPPED_ASSERTION_REQUIRED",
]
POLICY_KEYS = (
    "backup_confirmed", "target_stopped_confirmed", "readiness_confirmed", "allow_removals", "dependency_reviewed",
)
CHECKS = dict(quality=True, privacy=True, rights=True, context=True)
ACTIONS = {
    "bin/component.txt": "REPLACE", "notes.txt": "ADD", "obsolete.txt": "REMOVE",
    "requirements.lock": "REPLACE", "settings/sample.json": "UNCHANGED",
}
COUNTS = dict(ADD=1, REMOVE=1, REPLACE=2, UNCHANGED=1)
APPROVAL_REQUIRED = "CURRENT_PLAN_APPROVAL_REQUIRED"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def regular_bytes(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular file: {path.name}")
    return path.read_bytes()


def fingerprint(root):
    entries = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        regular = stat.S_ISREG(info.st_mode)
        require(regular or stat.S_ISDIR(info.st_mode), "Unexpected entry in replay tree.")
        entries[path.relative_to(root).as_posix()] = (
            info.st_mode, info.st_mtime_ns, sha256(path.read_bytes()).hexdigest() if regular else None,
        )
    return entries


def verify_pins(source, stage=None):
    for name, (size, digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular Workbench file: {name}")
        with path.open("rb") as reader:
            data = reader.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public Workbench file differs from its pin: {name}")
        if stage is not None:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def cli(runtime, workspace, command, *args, exit_code=0):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require(run.returncode == exit_code and run.stderr == b"", f"Unexpected status from {command}.")
    lock = workspace / ".session-lock"
    require(not lock.exists() and not lock.is_symlink(), "CLI left a session lock.")
    return json.loads(run.stdout)


def request(runtime, workspace, command, name, head, payload, exit_code=0):
    relative = f"inbox/{name}.json"
    with (workspace / relative).open("xb") as output:
        output.write(canonical(dict(expected_head=head, actor="fictional_reviewer",
                                    reason="Fictional release review replay", **payload)))
    return cli(runtime, workspace, command, "--file", relative, exit_code=exit_code)


def artifact(runtime, workspace, command, kind, name, head, payload):
    output = request(runtime, workspace, command, name, head, dict(request=payload))
    result = output["job"]["result"]
    identifier = result[f"{kind}_id"]
    require(output["job"]["status"] == "completed" and output["job"]["kind"] == kind
            and re.fullmatch(r"[0-9a-f]{32}", identifier) and result["target"] == f"{kind}s/{identifier}",
            f"Unexpected {kind} job or artifact path.")
    inspected = cli(runtime, workspace, "inspect", "--kind", kind, "--id", identifier)
    content = inspected["content"]
    raw = regular_bytes(workspace / result["target"] / f"{kind}.json")
    require(inspected["result"] == result and canonical(content) == raw
            and sha256(raw).hexdigest() == result[f"{kind}_sha256"], f"The pinned {kind} artifact differed.")
    return output["head"], result, content


def payload_inventory(root):
    files = {}
    for path in sorted(root.rglob("*")):
        if not stat.S_ISDIR(path.lstat().st_mode):
            data = regular_bytes(path)
            name = path.relative_to(root).as_posix()
            files[name] = dict(path=name, size=len(data), sha256=sha256(data).hexdigest())
    return list(files.values())


def capture_pair(runtime, workspace, head):
    captures = []
    originals = {}
    parent = None
    for version in ("v1", "v2"):
        fixture = json.loads(regular_bytes(runtime / "examples" / f"capture-{version}.json"))
        seed = workspace / "inbox" / f"capture-{version}.json"
        source = workspace / "inbox" / f"package-{version}"
        require(json.loads(regular_bytes(seed))["request"] == fixture, "Seeded capture request differed.")
        inventory = payload_inventory(source)
        require(inventory == fixture["manifest"]["inventory"], "Seeded package inventory or file hashes differed.")
        originals[seed] = sha256(regular_bytes(seed)).hexdigest()
        originals[source] = fingerprint(source)
        head, result, content = artifact(runtime, workspace, "capture", "candidate", f"capture-request-{version}",
                                         head, dict(fixture, parent_id=parent))
        captured = workspace / result["target"] / "payload"
        require(result["parent_id"] == parent and result["manifest_sha256"] == fixture["manifest_sha256"]
                and content["inventory"] == inventory == payload_inventory(captured)
                and content["runtime_verified"] is False, "Captured package or parent differed.")
        originals[captured] = fingerprint(captured)
        captures.append((result, content))
        parent = result["candidate_id"]
    return head, captures, originals


def compare_and_plan(runtime, workspace, head, captures, ready):
    baseline, candidate = (item[0] for item in captures)
    policy = dict.fromkeys(POLICY_KEYS, ready)
    suffix = "ready" if ready else "blocked"
    expected_status = "READY_FOR_MANUAL_REVIEW" if ready else "REVIEW_REQUIRED"
    expected_blockers = [] if ready else BLOCKERS
    pair = dict(baseline_id=baseline["candidate_id"], baseline_sha256=baseline["candidate_sha256"],
                candidate_id=candidate["candidate_id"], candidate_sha256=candidate["candidate_sha256"])
    head, comparison, content = artifact(runtime, workspace, "compare", "comparison", f"compare-{suffix}",
                                          head, dict(**pair, policy=policy))
    old_inventory, new_inventory = ({item["path"]: item for item in capture[1]["inventory"]}
                                    for capture in captures)
    changes = [dict(path=path, action=action, before=old_inventory.get(path), after=new_inventory.get(path))
               for path, action in ACTIONS.items()]
    require(comparison["counts"] == content["counts"] == COUNTS and content["files"] == changes
            and content["policy"] == policy and content["blockers"] == expected_blockers
            and comparison["blocker_count"] == len(expected_blockers)
            and content["status"] == expected_status
            and content["dependency_lock"]["counts"]["version_text_changed"] == 1
            and all(content[key] is False for key in
                    ("target_updates_performed", "target_state_verified", "network_probed", "programs_executed")),
            "Comparison paths, lock change, blockers or execution claims differed.")
    pin = dict(comparison_id=comparison["comparison_id"], comparison_sha256=comparison["comparison_sha256"])
    head, plan, plan_content = artifact(runtime, workspace, "make-plan", "plan", f"plan-{suffix}", head, pin)
    require(plan["status"] == plan_content["status"] == expected_status
            and plan_content["blockers"] == expected_blockers and plan_content["counts"] == COUNTS
            and {key: plan_content[key] for key in pin} == pin
            and [step["id"] for step in plan_content["steps"]] == ["review", "backup", "update", "acceptance", "recovery"]
            and all(step["status"] == "NOT_PERFORMED" for step in plan_content["steps"])
            and plan_content["plan_only"] is True
            and all(plan_content[key] is False for key in
                    ("execution_authorized", "public_release_authorized", "runtime_verified")),
            "Plan did not match comparison or plan-only checkpoints.")
    return head, content, plan, plan_content


def approval_request(plan, approve):
    return dict(plan_id=plan["plan_id"], plan_sha256=plan["plan_sha256"], approve=approve,
                checks=dict.fromkeys(CHECKS, approve))


def verify_handoff(workspace, exported, head, contents):
    require(re.fullmatch(r"reports/[0-9a-f]{32}", exported["directory"]), "Unexpected handoff path.")
    target = workspace / exported["directory"]
    require({p.name for p in target.iterdir()} == set(contents) | {"manifest.json"},
            "Handoff has unexpected or missing files.")
    files = {}
    for name, expected in contents.items():
        data = regular_bytes(target / name)
        require(data == canonical(expected), f"Exported {name} differed from its reviewed content.")
        files[name] = dict(bytes=len(data), sha256=sha256(data).hexdigest())
    manifest = json.loads(regular_bytes(target / "manifest.json"))
    require(manifest == exported["manifest"] == dict(
        format="outlands-private-release-handoff-v1", journal_head=head, contains_private_inputs=True,
        payload_files_included=False, public_release_authorized=False, execution_authorized=False,
        target_updates_plan_only=True, files=files,
    ), "Handoff manifest lengths, hashes, policy or journal pin differed.")
    return fingerprint(workspace / "reports")


def replay(runtime, workspace):
    initial = cli(runtime, workspace, "init")
    database = workspace / "database/workbench.sqlite3"
    require(initial["status"] == "INITIALIZED" and initial["sequence"] == 0
            and initial["jobs"] == initial["plans"] == initial["candidates"] == initial["comparisons"] == []
            and stat.S_ISREG(database.lstat().st_mode), "Expected a fresh disposable SQLite index.")
    head, captures, originals = capture_pair(runtime, workspace, initial["head"])

    head, _, blocked, _ = compare_and_plan(runtime, workspace, head, captures, ready=False)
    before = cli(runtime, workspace, "overview")
    blocked_review = request(runtime, workspace, "review", "blocked-approval", head,
                             approval_request(blocked, True), exit_code=2)
    blocked_export = request(runtime, workspace, "export", "blocked-export", head,
                             dict(plan_id=blocked["plan_id"], checks=CHECKS), exit_code=2)
    require(blocked_review == {"error": "BLOCKED_PLAN_CANNOT_BE_APPROVED"}
            and blocked_export == {"error": APPROVAL_REQUIRED}
            and cli(runtime, workspace, "overview") == before and not any((workspace / "reports").iterdir()),
            "Blocked approval or export changed state or created a handoff.")

    head, comparison, plan, plan_content = compare_and_plan(runtime, workspace, head, captures, ready=True)
    approval = request(runtime, workspace, "review", "approved-review", head, approval_request(plan, True))
    decision = approval["review"]
    require(decision["status"] == "APPROVED_FOR_PRIVATE_HANDOFF" and decision["plan_id"] == plan["plan_id"]
            and decision["plan_sha256"] == plan["plan_sha256"] and decision["checks"] == CHECKS
            and approval["target_updates_performed"] is False, "Approval differed from the reviewed plan pin.")
    export_payload = dict(plan_id=plan["plan_id"], checks=CHECKS)
    exported = request(runtime, workspace, "export", "approved-export", approval["head"], export_payload)
    journal = cli(runtime, workspace, "history")
    require(journal["head"] == approval["head"], "Export changed the approved journal head.")
    contents = {
        "baseline.json": captures[0][1], "candidate.json": captures[1][1], "comparison.json": comparison,
        "plan.json": plan_content, "approval.json": decision, "journal.json": journal,
        "export-review.json": json.loads(regular_bytes(workspace / "inbox/approved-export.json")),
    }
    reports_before = verify_handoff(workspace, exported, approval["head"], contents)

    revoked = request(runtime, workspace, "review", "revoke-approval", approval["head"], approval_request(plan, False))
    require(revoked["review"]["status"] == "REVOKED" and revoked["review"]["plan_id"] == plan["plan_id"]
            and revoked["review"]["plan_sha256"] == plan["plan_sha256"]
            and revoked["target_updates_performed"] is False and revoked["head"] != approval["head"],
            "The scoped revocation did not persist.")
    before = cli(runtime, workspace, "overview")
    saved_database = regular_bytes(database)
    refused = request(runtime, workspace, "export", "revoked-export", revoked["head"], export_payload, exit_code=2)
    after = cli(runtime, workspace, "overview")
    require(refused == {"error": APPROVAL_REQUIRED} and before == after
            and after["reviews"][plan["plan_id"]] == revoked["review"] and after["unfinished_jobs"] == 0
            and regular_bytes(database) == saved_database and fingerprint(workspace / "reports") == reports_before,
            "Export after revocation changed the ledger or the existing handoff.")
    for path, expected in originals.items():
        current = fingerprint(path) if path.is_dir() else sha256(regular_bytes(path)).hexdigest()
        require(current == expected, f"The seeded package, request or captured payload changed: {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared public CLI and fictional packages")
    args = parser.parse_args()
    source = args.workbench_dir.resolve(strict=True)
    with TemporaryDirectory(prefix="release-update-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        verify_pins(source, stage=runtime)
        replay(runtime, scratch / "release-review")
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable runtime and SQLite workspace were left behind.")
    print(json.dumps({
        "result": "PASS",
        "blocked_plan": dict(blockers=BLOCKERS, approval_error="BLOCKED_PLAN_CANNOT_BE_APPROVED", handoffs=0),
        "approved_plan": dict(file_counts=COUNTS, lock_version_changes=1, handoff_files=8, payload_files=0),
        "revoked_approval": dict(export_error=APPROVAL_REQUIRED, handoffs=1, original_handoff_unchanged=True),
        "target_updates_performed": False,
        "fixture_hashes_unchanged": True,
        "disposable_workspace_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
