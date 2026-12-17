"""Validate frozen fictional fixtures and detect exact cross-split duplicates."""

import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
VERIFIER = HERE.parent / "release-manifest" / "verify_release.py"


def check_splits(expected):
    hashes = {"development": set(), "held-out": set()}
    for name, entry in expected.items():
        split, separator, _ = name.partition("/")
        if not separator or split not in hashes:
            return "UNKNOWN_SPLIT"
        hashes[split].add(entry["sha256"])

    if not all(hashes.values()):
        return "EMPTY_SPLIT"
    if hashes["development"] & hashes["held-out"]:
        return "CROSS_SPLIT_DUPLICATE"
    return None


def run_case(case, directory, verifier):
    root = directory / "fixtures"
    root.mkdir(parents=True)
    for name, contents in case["files"].items():
        path = root / verifier["validate_path"](name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(contents.encode("utf-8"))

    manifest_path = directory / "manifest.json"
    manifest_path.write_text(json.dumps(case["manifest"]), encoding="utf-8")
    try:
        summary = verifier["verify"](manifest_path, root)
    except verifier["ReleaseError"] as error:
        result = {"status": "rejected", "reason": str(error)}
    else:
        expected = verifier["read_manifest"](manifest_path)
        reason = check_splits(expected)
        result = {"status": "rejected", "reason": reason} if reason else {"status": "passed"}
        result["verified_files"] = summary["files_checked"]

    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    verifier = run_path(str(VERIFIER))
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="evaluation-fixture-split-") as directory:
        scratch = Path(directory)
        results = [
            run_case(case, scratch / f"case-{number}", verifier)
            for number, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: fixture scratch directory remains")
    print(json.dumps({"cases": results, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
