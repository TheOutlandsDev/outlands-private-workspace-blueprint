"""Assemble deterministic packs from fictional digest-bound lesson reviews."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


class PackError(ValueError):
    """A fixed refusal code for a lesson pack that cannot be assembled."""


def pack_bytes(pack_id, lessons):
    ordered = sorted(lessons, key=lambda row: row["lesson_id"])
    if not ordered:
        raise PackError("EMPTY_PACK")

    texts = {}
    entries = []
    for lesson in ordered:
        lesson_id = lesson["lesson_id"]
        if lesson_id in texts:
            raise PackError("DUPLICATE_LESSON")
        review = lesson["review"]
        if review["state"] != "approved":
            raise PackError("LESSON_NOT_APPROVED")
        if review["lesson_id"] != lesson_id:
            raise PackError("REVIEW_LESSON_MISMATCH")
        data = lesson["text"].encode("utf-8")
        digest = sha256(data).hexdigest()
        if review["lesson_sha256"] != digest:
            raise PackError("LESSON_DIGEST_MISMATCH")

        texts[lesson_id] = lesson["text"]
        entries.append({"lesson_id": lesson_id, "bytes": len(data), "sha256": digest})

    manifest = {"schema_version": 1, "pack_id": pack_id, "lessons": entries}
    pack = {"manifest": manifest, "lesson_texts": texts}
    return (json.dumps(pack, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def write_pack(pack_id, lessons, destination):
    data = pack_bytes(pack_id, lessons)
    # Publish a complete file without replacing an existing pack.
    with TemporaryDirectory(prefix=".lesson-pack-", dir=destination.parent) as directory:
        staged = Path(directory) / "pack.json"
        staged.write_bytes(data)
        os.link(staged, destination)


def run_case(pack_id, case, directory):
    directory.mkdir()
    output = directory / "forward.json"
    lessons = case["lessons"]
    try:
        write_pack(pack_id, lessons, output)
    except PackError as error:
        result = {
            "status": "rejected", "reason": str(error),
            "output_entries": len(list(directory.iterdir())),
        }
    else:
        reverse = directory / "reverse.json"
        write_pack(pack_id, reversed(lessons), reverse)
        data = output.read_bytes()
        result = {
            "status": "assembled",
            "manifest": json.loads(data)["manifest"],
            "pack_sha256": sha256(data).hexdigest(),
            "reverse_bytes_match": data == reverse.read_bytes(),
        }

    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    fixture = Path(__file__).with_name("seed.json")
    seed = json.loads(fixture.read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="reviewed-lesson-pack-") as directory:
        scratch = Path(directory)
        cases = [
            run_case(seed["pack_id"], case, scratch / f"case-{number}")
            for number, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: pack scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
