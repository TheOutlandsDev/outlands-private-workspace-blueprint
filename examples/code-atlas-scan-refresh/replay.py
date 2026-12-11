"""Run the pinned public Code Atlas scanner against a generated project."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


PINNED_FILES = {
    "tools/configure.py": "9c696b43c55bbc722e792421b8e0e36089e0f35cc8d0f278c8cefed798b0450c",
    "tools/scan.py": "e0ca23fa04f3d3c67f564c593d9f0f0180831310351d017b48af298e124f73ca",
    "examples/policy.example.json": "55c3cb6689174b5c46d5fa6df0fdacaebf713f860dddc5d157002e94e80000ca",
}
SEED = Path(__file__).with_name("seed.json")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def stage_atlas(checkout, runtime):
    for name, digest in PINNED_FILES.items():
        data = (checkout / name).read_bytes()
        require(sha256(data).hexdigest() == digest, f"Code Atlas v0.1.3 pin mismatch for {name}.")
        target = runtime / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def run_atlas(lab, script, *args):
    env = {
        "HOME": str(lab / "empty-home"),
        "CODE_ATLAS_HOME": str(lab / "atlas-state"),
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
    }
    result = subprocess.run(
        [sys.executable, "-I", "-B", lab / "runtime" / "tools" / script, *args],
        cwd=lab, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
    )
    require(result.returncode == 0, f"Code Atlas {script} failed (exit {result.returncode}).")


def scan(lab, project, sources, *, excluded=0):
    stamps = []
    for name, text in sorted(sources.items()):
        path = project / name
        info = path.stat()
        require(path.read_bytes() == text.encode("utf-8"), "Generated source bytes differ.")
        stamps.append([name, info.st_size, info.st_mtime_ns, info.st_ino])
    encoded = json.dumps(stamps, separators=(",", ":")).encode("utf-8")
    expected_fingerprint = sha256(encoded).hexdigest()

    run_atlas(lab, "scan.py")
    catalog = json.loads((lab / "atlas-state/state/catalog.json").read_text(encoding="utf-8"))
    coverage = catalog["coverage"]
    validation = catalog["validation"]
    require(
        coverage["complete"] and not coverage["limited"]
        and coverage["codeFiles"] == validation["checkedThisScan"] == len(sources)
        and validation["errors"] == validation["pending"] == 0
        and coverage["excludedDirectories"] == excluded,
        "Unexpected scan coverage or static validation result.",
    )
    require(len(catalog["projects"]) == 1, "Unexpected catalog project count.")
    project_row = catalog["projects"][0]
    require(
        project_row["rootPath"] == str(project)
        and project_row["status"] == "READ_ONLY_SOURCE"
        and project_row["testStatus"] == "NOT_CONFIGURED"
        and project_row["fileCount"] == len(sources)
        and project_row["sampleFiles"] == [
            {"relativePath": name, "language": "Python"} for name in sorted(sources)
        ],
        "Unexpected root or source list in the catalog.",
    )
    require(project_row["sourceFingerprint"] == expected_fingerprint, "Project fingerprint differs.")
    for name, text in sources.items():
        require((project / name).read_bytes() == text.encode("utf-8"), "Scanner changed generated source.")
    return expected_fingerprint


def replay(checkout, lab):
    stage_atlas(checkout, lab / "runtime")
    (lab / "empty-home").mkdir()
    project = lab / "paper-kite"
    project.mkdir()
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    first = project / "fold.py"
    second = project / "tail.py"
    first.write_bytes(seed["fold_initial"].encode("utf-8"))
    second.write_bytes(seed["tail_initial"].encode("utf-8"))
    run_atlas(lab, "configure.py", "--root", project)

    sources = {first.name: seed["fold_initial"], second.name: seed["tail_initial"]}
    baseline = scan(lab, project, sources)
    print("PASS first scan: two exact Python paths and matching project fingerprint.")

    sources[first.name] = seed["fold_edited"]
    first.write_bytes(sources[first.name].encode("utf-8"))
    edited = scan(lab, project, sources)
    require(edited != baseline, "Editing a file did not change the fingerprint.")
    second.unlink()
    del sources[second.name]
    refreshed = scan(lab, project, sources)
    require(refreshed != edited and not second.exists(), "Refresh retained the removed file.")
    print("PASS refresh: edit changed the fingerprint and deletion removed one path.")

    outside = lab / "outside.py"
    outside_bytes = seed["outside_canary"].encode("utf-8")
    outside.write_bytes(outside_bytes)
    (project / "outside-alias.py").symlink_to(outside)
    bounded = scan(lab, project, sources, excluded=1)
    require(bounded == refreshed, "Outside symlink changed the project fingerprint.")
    require(outside.read_bytes() == outside_bytes, "Outside fixture was modified.")
    print("PASS scope: one outside symlink excluded and catalog fingerprint unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atlas_checkout", type=Path, help="local public Code Atlas v0.1.3 checkout")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="atlas-replay-", dir="/tmp") as temporary:
            replay(args.atlas_checkout, Path(temporary).resolve())
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        raise SystemExit("Replay failed while reading inputs, running Code Atlas, or checking its catalog.") from None
    print("PASS Code Atlas scoped scan and refresh: 3/3 cases.")


if __name__ == "__main__":
    main()
