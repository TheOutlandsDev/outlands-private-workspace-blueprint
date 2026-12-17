"""Verify fictional manifest approval and input pins before queue admission."""

from hashlib import sha256
import json
from pathlib import Path
import re
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
TOKEN = re.compile(r"[a-z][a-z0-9-]{0,63}")
DIGEST = re.compile(r"[a-f0-9]{64}")
MANIFEST_FIELDS = {
    "queue_id", "task_ids", "request_limit", "wall_seconds", "source_sha256", "lesson_pack_sha256",
}


def valid_manifest(manifest):
    if not isinstance(manifest, dict) or manifest.keys() != MANIFEST_FIELDS:
        return False
    queue_id = manifest["queue_id"]
    tasks = manifest["task_ids"]
    return (
        isinstance(queue_id, str) and TOKEN.fullmatch(queue_id) is not None
        and isinstance(tasks, list) and bool(tasks)
        and all(isinstance(task, str) and TOKEN.fullmatch(task) for task in tasks)
        and len(tasks) == len(set(tasks))
        and all(type(manifest[field]) is int and manifest[field] > 0 for field in ("request_limit", "wall_seconds"))
        and all(isinstance(manifest[field], str) and DIGEST.fullmatch(manifest[field])
                for field in ("source_sha256", "lesson_pack_sha256"))
    )


def admit(database, manifest_bytes, approval, source, pack, recovery):
    digest = sha256(manifest_bytes).hexdigest()
    if approval["decision"] != "approve" or approval["manifest_sha256"] != digest:
        return "MANIFEST_APPROVAL_MISMATCH"

    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeError, ValueError):
        return "INVALID_MANIFEST"
    if not valid_manifest(manifest):
        return "INVALID_MANIFEST"
    if recovery["manifest_digest"](manifest) != digest:
        return "NON_CANONICAL_MANIFEST"
    if sha256(source).hexdigest() != manifest["source_sha256"]:
        return "SOURCE_DIGEST_MISMATCH"
    if sha256(pack).hexdigest() != manifest["lesson_pack_sha256"]:
        return "LESSON_PACK_DIGEST_MISMATCH"

    with database:
        inserted = recovery["insert_queue"](database, manifest)
    return "ADMITTED" if inserted else "QUEUE_ID_ALREADY_RESERVED"


def replay_case(seed, case, pack, path, recovery):
    source = seed["source_text"].encode("utf-8")
    manifest = case["manifest_text"].encode("utf-8")
    with recovery["connect"](path) as database:
        database.executescript(recovery["SCHEMA"])
        decision = admit(database, manifest, seed["approval"], source,
                         pack + case["pack_suffix"].encode("utf-8"), recovery)

    with recovery["connect"](path) as database:
        result = {
            "decision": decision,
            "admission_records": database.execute("SELECT count(*) FROM queues").fetchone()[0],
            "task_records": database.execute("SELECT count(*) FROM tasks").fetchone()[0],
        }
        if decision == "ADMITTED":
            queue_id, digest = database.execute("SELECT queue_id, manifest_sha256 FROM queues").fetchone()
            result["admission"] = {"queue_id": queue_id, "manifest_sha256": digest,
                                   **recovery["snapshot"](database, queue_id)}
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def replay_pack():
    example = HERE.parent / "reviewed-lesson-pack-assembly"
    pack_tool = run_path(str(example / "replay.py"))
    fixture = json.loads((example / "seed.json").read_text(encoding="utf-8"))
    approved = next(case for case in fixture["cases"] if case["name"] == "approved-pack")
    return pack_tool["pack_bytes"](fixture["pack_id"], approved["lessons"])


def main():
    recovery = run_path(str(HERE.parent / "coding-queue-recovery" / "replay.py"))
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    pack = replay_pack()
    with TemporaryDirectory(prefix="coding-queue-manifest-admission-") as directory:
        scratch = Path(directory)
        cases = [
            replay_case(seed, case, pack, scratch / f"ledger-{index}.sqlite3", recovery)
            for index, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: admission ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
