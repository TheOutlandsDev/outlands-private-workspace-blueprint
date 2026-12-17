"""Replay the Blueprint's fictional evaluation-to-lesson-pack handoff."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent
SPLIT = EXAMPLES / "evaluation-fixture-split-validation"
ACCEPTANCE = EXAMPLES / "held-out-evaluation-acceptance"


def bind_receipt(binding, context, receipt):
    with closing(sqlite3.connect(":memory:")) as database:
        database.row_factory = sqlite3.Row
        binding["create_table"](database)
        result = binding["record_receipt"](database, context, receipt)
        rows = [dict(row) for row in database.execute("SELECT * FROM acceptance")]
    expected = [context] if result["status"] == "accepted" else []
    if rows != expected:
        raise SystemExit("FAIL: receipt binding recorded unexpected rows")
    return {**result, "acceptance_records": len(rows)}


def handoff(seed, case, directory, output, stages):
    fixture_dir = directory / "split"
    split = stages["split"]["run_case"](stages["clean_split"], fixture_dir, stages["verifier"])
    trace = {"fixture_split": split["status"]}
    if split["status"] != "passed":
        return {**trace, "stopped_at": "fixture-split", "reason": split["reason"]}

    lesson = seed["lesson"]
    lesson_sha256 = sha256(lesson["text"].encode("utf-8")).hexdigest()
    context = {**seed["expected_run"], "candidate_sha256": lesson_sha256}
    bound = bind_receipt(stages["binding"], context, case["receipt"])
    trace.update(receipt_status=bound["status"], acceptance_records=bound["acceptance_records"])
    if bound["status"] != "accepted":
        return {**trace, "stopped_at": "receipt-binding", "reason": bound["reason"]}

    evidence = seed["held_out_evidence"]
    manifest_sha256 = sha256((fixture_dir / "manifest.json").read_bytes()).hexdigest()
    if evidence["fixture_manifest_sha256"] != manifest_sha256:
        return {**trace, "stopped_at": "held-out-evidence", "reason": "FIXTURE_MANIFEST_MISMATCH"}
    item = stages["review"]["stage_candidate"](
        lesson["text"], evidence, stages["rubric"], stages["acceptance"]["evaluate"],
    )
    trace.update(evaluation_reason=item["evaluation_reason"], review_state=item["state"])
    if item["state"] != "pending_review":
        return {**trace, "stopped_at": "held-out-evidence", "reason": item["evaluation_reason"]}

    decision = stages["review"]["apply_review"](item, case["review"])
    trace.update(review_outcome=decision, review_state=item["state"])
    if item["state"] != "approved":
        reason = "REVIEW_REJECTED" if item["state"] == "rejected" else decision
        return {**trace, "stopped_at": "lesson-review", "reason": reason}

    lesson_id = lesson["lesson_id"]
    approved_lesson = {
        **lesson,
        "review": {"lesson_id": lesson_id, "state": item["state"], "lesson_sha256": item["lesson_sha256"]},
    }
    stages["pack"]["write_pack"](seed["pack_id"], [approved_lesson], output)
    return {**trace, "pack_sha256": sha256(output.read_bytes()).hexdigest()}


def run_case(seed, case, directory, stages):
    output = directory / "pack.json"
    trace = handoff(seed, case, directory, output, stages)
    result = {**trace, "pack_written": output.is_file()}
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    acceptance = run_path(str(ACCEPTANCE / "replay.py"))

    def read_seed(root):
        return json.loads(
            (root / "seed.json").read_text(encoding="utf-8"),
            object_pairs_hook=acceptance["unique_keys"],
        )

    stages = {
        "acceptance": acceptance,
        "rubric": read_seed(ACCEPTANCE)["rubric"],
        "split": run_path(str(SPLIT / "replay.py")),
        "clean_split": next(case for case in read_seed(SPLIT)["cases"] if case["name"] == "clean-split"),
        "verifier": run_path(str(EXAMPLES / "release-manifest" / "verify_release.py")),
        "binding": run_path(str(EXAMPLES / "model-evaluation-receipt-binding" / "replay.py")),
        "review": run_path(str(EXAMPLES / "lesson-candidate-review" / "replay.py")),
        "pack": run_path(str(EXAMPLES / "reviewed-lesson-pack-assembly" / "replay.py")),
    }
    seed = read_seed(HERE)
    with TemporaryDirectory(prefix="lesson-evaluation-handoff-") as directory:
        scratch = Path(directory)
        results = [
            run_case(seed, case, scratch / f"case-{number}", stages)
            for number, case in enumerate(seed["cases"], start=1)
        ]
    if scratch.exists():
        raise SystemExit("FAIL: handoff scratch directory remains")
    print(json.dumps({"cases": results, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
