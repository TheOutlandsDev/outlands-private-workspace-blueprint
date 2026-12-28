"""Check fictional archive handoff evidence before human review."""

import argparse
import json
from pathlib import Path, PurePosixPath
import runpy
import stat
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
SEED = HERE / "seed.json"


def load_manifest_scanner():
    return runpy.run_path(str(HERE.parent / "release-manifest" / "create_manifest.py"))


def materialize(root, files, valid_path):
    for name in files:
        valid_path(name)
    root.mkdir()
    for name, text in sorted(files.items()):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def with_changes(files, changes):
    result = files.copy()
    for name, content in changes.items():
        if content is None:
            result.pop(name)
        else:
            result[name] = content
    return result


def tree_state(root):
    result = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        content = path.read_bytes() if stat.S_ISREG(info.st_mode) else None
        result[path.relative_to(root).as_posix()] = (info.st_mode, info.st_ino, info.st_mtime_ns, content)
    return result


def matches_approved(root, approved, selected, release):
    try:
        manifest, _ = release["scan_export"](root, selected)
    except (OSError, release["CreateError"]):
        return False
    return manifest == approved


def hold(reason):
    return {"decision": "HOLD", "reason": reason}


def review_dependencies(evidence, selected, release):
    if not isinstance(evidence, dict) or evidence.get("complete") is not True:
        return hold("dependency_review_incomplete")
    active, protected = evidence.get("active"), evidence.get("protected")
    if not isinstance(active, list) or not isinstance(protected, list):
        return hold("dependency_review_incomplete")
    try:
        active = [PurePosixPath(release["valid_path"](path)) for path in active]
        protected = [PurePosixPath(release["valid_path"](path)) for path in protected]
    except release["CreateError"]:
        return hold("dependency_review_incomplete")
    selected = [PurePosixPath(path) for path in selected]
    if any(path.is_relative_to(reference) for path in selected for reference in active):
        return hold("active_source_reference")
    if any(path.is_relative_to(reference) for path in selected for reference in protected):
        return hold("protected_source_reference")
    return {"decision": "READY_FOR_REVIEW", "reason": "handoff_evidence_verified"}


def assess(expected_volume, approved, source, destination, case, release):
    volume = case.get("destination_volume", {})
    if not isinstance(volume, dict):
        return hold("destination_mount_unverified")
    observations = (volume.get("at_copy"), volume.get("at_review"))
    if any(not isinstance(value, str) or not value.strip() for value in observations):
        return hold("destination_mount_unverified")
    if observations != (expected_volume, expected_volume):
        return hold("destination_volume_mismatch")

    selected = {entry["path"] for entry in approved["files"]}
    if not matches_approved(source, approved, selected, release):
        return hold("source_changed_since_verification")
    if not matches_approved(destination, approved, selected, release):
        return hold("copy_unverified")
    return review_dependencies(case.get("dependencies"), selected, release)


def replay_case(root, seed, approved, case, release):
    source, destination = root / "source", root / "destination"
    files = seed["approved_files"]
    materialize(source, with_changes(files, case.get("source_changes", {})), release["valid_path"])
    materialize(destination, with_changes(files, case.get("destination_changes", {})), release["valid_path"])
    before = tree_state(source), tree_state(destination)
    decision = assess(seed["archive_volume"], approved, source, destination, case, release)
    if (tree_state(source), tree_state(destination)) != before:
        raise ValueError("The fictional file trees changed during review.")
    return decision


def replay(root, seed, release):
    if seed.get("fictional") is not True or not seed.get("cases"):
        raise ValueError("Expected a fictional fixture with cases.")
    volume, files = seed["archive_volume"], seed["approved_files"]
    if not isinstance(volume, str) or not volume.strip() or not isinstance(files, dict) or not files:
        raise ValueError("Expected an archive volume and a nonempty approved file set.")

    approval_root = root / "approved"
    materialize(approval_root, files, release["valid_path"])
    approved, _ = release["scan_export"](approval_root, set(files))
    results = []
    seen = set()
    for index, case in enumerate(seed["cases"], 1):
        case_id = case["id"]
        if not isinstance(case_id, str) or not case_id or case_id in seen:
            raise ValueError("Expected unique case IDs.")
        seen.add(case_id)
        scratch = root / f"case-{index}"
        scratch.mkdir()
        decision = replay_case(scratch, seed, approved, case, release)
        if decision != case["expected"]:
            raise ValueError(f"{case_id} did not match its expected decision.")
        results.append({"case": case_id, **decision})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    release = load_manifest_scanner()
    try:
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="storage-migration-preflight-") as scratch:
            results = replay(Path(scratch), seed, release)
        if Path(scratch).exists():
            raise ValueError("Temporary replay files remained on disk.")
    except (OSError, TypeError, ValueError, KeyError, release["CreateError"]) as error:
        raise SystemExit(f"Storage Migration Preflight replay failed: {error}") from None
    print(json.dumps({"result": "PASS", "fictional_fixture": True, "cases": results,
                      "retirement_authorized": False, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
