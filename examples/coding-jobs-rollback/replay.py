"""Replay a fictional Coding Jobs approval, install, and rollback offline."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


FIXTURES = Path(__file__).resolve().parent / "fixtures"
TARGET = "slug.py"
GIT_ENV = {
    "PATH": os.defpath,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "LC_ALL": "C",
}


class Rejected(Exception):
    """An integrity check rejected the requested file change."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def install_patch(checkout, staging, patch, approval):
    target = checkout / TARGET
    if digest(patch) != approval["patch_sha256"]:
        raise Rejected("patch_changed")
    baseline = target.read_bytes()
    if digest(baseline) != approval["baseline_sha256"]:
        raise Rejected("stale_checkout")

    candidate = staging / TARGET
    candidate.write_bytes(baseline)
    subprocess.run(
        ["git", "apply", f"--include={TARGET}", "--whitespace=nowarn", "-"],
        cwd=staging,
        input=patch,
        env=GIT_ENV,
        check=True,
        capture_output=True,
    )
    if digest(candidate.read_bytes()) != approval["candidate_sha256"]:
        raise Rejected("candidate_changed")

    rollback_image = staging / "original"
    rollback_image.write_bytes(baseline)
    if target.read_bytes() != baseline:
        raise Rejected("stale_checkout")
    candidate.replace(target)
    return rollback_image


def rollback_patch(checkout, rollback_image, approval):
    target = checkout / TARGET
    if digest(target.read_bytes()) != approval["candidate_sha256"]:
        raise Rejected("installed_source_changed")
    if digest(rollback_image.read_bytes()) != approval["baseline_sha256"]:
        raise Rejected("rollback_image_changed")
    rollback_image.replace(target)


def snapshot(checkout):
    return {
        path.relative_to(checkout).as_posix(): digest(path.read_bytes())
        for path in checkout.rglob("*")
        if path.is_file()
    }


def slug(checkout):
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checkout / TARGET), "Copper Finch"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def run_case(root, case, baseline, patch, approval):
    checkout = root / "checkout"
    staging = root / "staging"
    checkout.mkdir(parents=True)
    staging.mkdir()
    (checkout / TARGET).write_bytes(baseline)
    (checkout / "notes.txt").write_bytes(b"Fictional Copper Finch dispatch\n")
    initial = snapshot(checkout)
    before = slug(checkout)

    if case == "changed_patch":
        patch = patch.replace(b'print("-"', b'print("."')
    if case == "stale_checkout":
        (checkout / TARGET).write_bytes(baseline + b"\n# Later fictional edit.\n")
    before_install = snapshot(checkout)

    try:
        rollback_image = install_patch(checkout, staging, patch, approval)
    except Rejected as error:
        return {
            "case": case,
            "result": str(error),
            "checkout_unchanged": snapshot(checkout) == before_install,
        }

    installed = slug(checkout)
    installed_digest = snapshot(checkout)[TARGET]
    rollback_patch(checkout, rollback_image, approval)
    return {
        "case": case,
        "result": "installed_and_restored",
        "baseline_slug": before,
        "installed_slug": installed,
        "installed_hash_matches_approval": installed_digest == approval["candidate_sha256"],
        "restored_slug": slug(checkout),
        "baseline_hashes_restored": snapshot(checkout) == initial,
    }


def main():
    baseline = (FIXTURES / TARGET).read_bytes()
    patch = (FIXTURES / "slug-separator.patch").read_bytes()
    approval = json.loads((FIXTURES / "approval.example.json").read_text(encoding="utf-8"))
    expected = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="coding-jobs-rollback-") as scratch:
        root = Path(scratch)
        cases = [
            run_case(root / case, case, baseline, patch, approval)
            for case in ("approved_patch", "changed_patch", "stale_checkout")
        ]

    passed = cases == expected
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": cases}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
