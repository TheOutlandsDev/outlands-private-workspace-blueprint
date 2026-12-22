#!/usr/bin/env python3
"""Exercise the released Package Layout Checker on disposable fictional packages."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
RELEASE = "package-layout-checker-0.1.0"
RELEASE_SIZE = 170312
RELEASE_SHA256 = "959065e5fa0760c7bfe1efc85dbaca77b4475417403c3a07bd67850aee817f8c"
CASES = ("valid_package", "missing_readme", "draft_marker")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_checker(archive, scratch):
    with archive.open("rb") as handle:
        package_bytes = handle.read(RELEASE_SIZE + 1)
    require(len(package_bytes) == RELEASE_SIZE and sha256(package_bytes).hexdigest() == RELEASE_SHA256,
            "Package Layout Checker archive does not match the pinned release.")
    runtime = scratch / "runtime"
    runtime.mkdir()
    with ZipFile(BytesIO(package_bytes)) as package:
        for member in ("layout_check.py", "layout_windows.py", "LICENSE"):
            (runtime / member).write_bytes(package.read(f"{RELEASE}/{member}"))
    return runtime / "layout_check.py"


def fingerprint(root):
    result = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode), "Unexpected fixture entry type.")
        digest = sha256(path.read_bytes()).hexdigest() if stat.S_ISREG(info.st_mode) else None
        result[path.relative_to(root).as_posix()] = (
            info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, digest,
        )
    return result


def write_case(scratch, seed, name):
    root = scratch / name
    (root / "src").mkdir(parents=True)
    case = seed["cases"][name]
    if case["include_readme"]:
        (root / "README.md").write_text(seed["readme"], encoding="utf-8")
    (root / "src" / "demo.py").write_text(seed["python"] + case["python_suffix"], encoding="utf-8")
    return root


def expected_report(manifest, codes):
    rows = []
    for entry in manifest["files"]:
        path = entry["path"]
        findings = codes[path]
        rows.append({"path": path, "status": "FAIL" if findings else "PASS", "codes": findings})
    failed = sum(row["status"] == "FAIL" for row in rows)
    return {"schema_version": 1, "status": "FAIL" if failed else "PASS",
            "checked_files": len(rows), "failed_files": failed, "results": rows}


def replay(scratch, checker, seed):
    manifest = scratch / "layout.json"
    manifest.write_text(json.dumps(seed["manifest"], indent=2) + "\n", encoding="utf-8")
    roots = {name: write_case(scratch, seed, name) for name in CASES}
    before = fingerprint(scratch)
    literals = [literal.casefold() for entry in seed["manifest"]["files"]
                for literal in entry.get("forbidden_literals", ())]
    results = {}
    for name in CASES:
        case = seed["cases"][name]
        expected = expected_report(seed["manifest"], case["codes"])
        run = subprocess.run(
            [sys.executable, "-I", "-B", str(checker), "--root", str(roots[name]), "--manifest", str(manifest)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=20,
        )
        require(fingerprint(scratch) == before, f"{name}: the checker changed the fixture or runtime tree.")
        require(run.returncode == case["exit_code"] and not run.stderr and len(run.stdout.splitlines()) == 1,
                f"{name}: unexpected CLI exit or output.")
        require(str(scratch) not in run.stdout and "FIXTURE_MODULE_WAS_EXECUTED" not in run.stdout
                and not any(literal in run.stdout.casefold() for literal in literals),
                f"{name}: the CLI output included fixture input text.")
        report = json.loads(run.stdout)
        require(report == expected, f"{name}: the checker report differed from the seed.")
        results[name] = {"exit_code": run.returncode, "report": report, "fixture_unchanged": True,
                         "runtime_unchanged": True, "diagnostics_omitted_input_text": True}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checker-zip", type=Path, required=True)
    args = parser.parse_args()
    if not (3, 12) <= sys.version_info[:2] <= (3, 15):
        parser.error("Use Python 3.12 through 3.15 for the pinned tool release.")
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="package-layout-replay-", dir="/tmp") as directory:
        scratch = Path(directory)
        checker = load_checker(args.checker_zip, scratch)
        results = replay(scratch, checker, seed)
    require(not scratch.exists(), "The disposable package directory was not removed.")
    print(json.dumps({"result": "PASS", "cases": results, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
