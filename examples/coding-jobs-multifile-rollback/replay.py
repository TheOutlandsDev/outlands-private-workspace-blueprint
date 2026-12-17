"""Replay a fictional release switch and rollback in disposable directories."""

from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
from shutil import rmtree
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


class Refused(Exception):
    """A release check refused the switch."""


class StagingInterrupted(Exception):
    """The fixture stopped staging after a file was written."""


def activate(root, release):
    pending = root / "current.next"
    pending.symlink_to(release, target_is_directory=True)
    try:
        pending.replace(root / "current")
    except OSError:
        pending.unlink()
        raise


def verify_release(verifier, manifest, directory, refusal):
    try:
        verifier["verify"](manifest, directory)
    except verifier["ReleaseError"] as error:
        raise Refused(f"{refusal}:{error}") from error


def verify_current(root, release, verifier, manifest, refusal):
    if (root / "current").readlink() != Path(release):
        raise Refused(f"{refusal}:POINTER_MISMATCH")
    verify_release(verifier, manifest, root / release, refusal)


def write_release(directory, contents, after_write=None):
    for name, text in contents.items():
        (directory / name).write_bytes(text.encode("utf-8"))
        if after_write is not None:
            after_write(name)


def install(root, verifier, manifests, contents, after_write):
    candidate = root / "candidate"
    with TemporaryDirectory(prefix="stage-", dir=root) as work:
        staged = Path(work) / "release"
        staged.mkdir()
        write_release(staged, contents, after_write)
        verify_release(verifier, manifests["candidate"], staged, "STAGED_RELEASE_CHANGED")
        verify_current(root, "baseline", verifier, manifests["baseline"], "BASELINE_CHANGED")

        staged.rename(candidate)
    try:
        activate(root, "candidate")
    except OSError:
        rmtree(candidate)
        raise


def rollback(root, verifier, manifests):
    verify_current(root, "candidate", verifier, manifests["candidate"], "INSTALLED_RELEASE_CHANGED")
    verify_release(verifier, manifests["baseline"], root / "baseline", "ROLLBACK_IMAGE_CHANGED")
    activate(root, "baseline")


def prepare_baseline(root, verifier, seed):
    manifests = {}
    for release in ("baseline", "candidate"):
        manifest = root / f"{release}.json"
        manifest.write_text(json.dumps(seed["approval"][release]), encoding="utf-8")
        # The fixture's approved paths constrain all writes in both versions.
        approved = verifier["read_manifest"](manifest)
        if any("/" in name for name in approved) or set(approved) != seed["contents"][release].keys():
            raise SystemExit("FAIL: fixture paths differ from the approved flat file list")
        manifests[release] = manifest

    baseline = root / "baseline"
    baseline.mkdir()
    write_release(baseline, seed["contents"]["baseline"])
    verify_release(verifier, manifests["baseline"], baseline, "BASELINE_CHANGED")
    activate(root, "baseline")
    return manifests


def active_snapshot(root):
    release = (root / "current").readlink()
    directory = root / release
    return {
        "release": release.as_posix(),
        "hashes": {path.name: sha256(path.read_bytes()).hexdigest()
                   for path in sorted(directory.iterdir())},
    }


def run_case(root, case, seed, verifier):
    root.mkdir()
    manifests = prepare_baseline(root, verifier, seed)
    baseline = active_snapshot(root)
    staged_files = []
    staging_views = []

    def after_write(name):
        staged_files.append(name)
        staging_views.append(active_snapshot(root))
        if len(staged_files) == case.get("interrupt_after"):
            raise StagingInterrupted

    try:
        install(root, verifier, manifests, seed["contents"]["candidate"], after_write)
    except StagingInterrupted:
        result = {"decision": "STAGING_INTERRUPTED", "candidate_present": (root / "candidate").exists()}
    else:
        verify_current(root, "candidate", verifier, manifests["candidate"], "INSTALLED_RELEASE_CHANGED")
        result = {"installed": active_snapshot(root)}
        edit = case.get("edit")
        if edit:
            approved_text = seed["contents"]["candidate"][edit["path"]]
            changed = edit["text"].encode("utf-8")
            if len(changed) != len(approved_text.encode("utf-8")):
                raise SystemExit("FAIL: the fictional edit must preserve file size")
            (root / "candidate" / edit["path"]).write_bytes(changed)
        before_rollback = active_snapshot(root)
        try:
            rollback(root, verifier, manifests)
        except Refused as error:
            result.update(decision=str(error), edit_preserved=active_snapshot(root) == before_rollback)
        else:
            result["decision"] = "INSTALLED_AND_RESTORED"

    result.update(
        staged_files=staged_files,
        baseline_active_during_staging=bool(staging_views) and all(view == baseline for view in staging_views),
        active_after=active_snapshot(root),
        staging_removed=not any(root.glob("stage-*")) and not (root / "current.next").is_symlink(),
    )
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    verifier = run_path(str(HERE.parent / "release-manifest" / "verify_release.py"))
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="coding-jobs-multifile-") as scratch:
        root = Path(scratch)
        results = [run_case(root / str(index), case, seed, verifier)
                   for index, case in enumerate(seed["cases"], start=1)]
    if root.exists():
        raise SystemExit("FAIL: replay scratch directory remains")
    print(json.dumps({"cases": results, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
