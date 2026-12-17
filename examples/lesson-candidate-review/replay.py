"""Stage fictional lesson candidates and bind review decisions to their bytes."""

from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path


HERE = Path(__file__).resolve().parent
ACCEPTANCE = HERE.parent / "held-out-evaluation-acceptance"


def stage_candidate(lesson, evidence, rubric, evaluate):
    digest = sha256(lesson.encode("utf-8")).hexdigest()
    item = {
        "state": "held",
        "lesson_sha256": digest,
        "failed_checks": [],
        "missing_checks": [],
    }
    if evidence["lesson_sha256"] != digest:
        return {**item, "evaluation_reason": "EVIDENCE_DIGEST_MISMATCH"}
    if evidence["rubric_id"] != rubric["id"]:
        return {**item, "evaluation_reason": "EVIDENCE_RUBRIC_MISMATCH"}

    results = evidence["results"]
    decision = evaluate(rubric, results)
    item["evaluation_reason"] = decision["reason"]
    item["failed_checks"] = sorted(name for name, outcome in results.items() if outcome == "fail")
    item["missing_checks"] = decision["missing_checks"]
    if decision["status"] == "accepted":
        item["state"] = "pending_review"
    return item


def apply_review(item, review):
    if item["state"] != "pending_review":
        return "REVIEW_NOT_PENDING"
    if review["decision"] not in ("approve", "reject"):
        return "INVALID_REVIEW_DECISION"
    if review["lesson_sha256"] != item["lesson_sha256"]:
        return "STALE_REVIEW_DIGEST"

    item["state"] = "approved" if review["decision"] == "approve" else "rejected"
    return "REVIEW_APPLIED"


def run_case(case, rubric, evaluate):
    item = stage_candidate(case["lesson"], case["evidence"], rubric, evaluate)
    outcome = "NO_REVIEW_SUBMITTED"
    if case["review"] is not None:
        outcome = apply_review(item, case["review"])
    result = {"candidate": item, "review_outcome": outcome}
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    acceptance = run_path(str(ACCEPTANCE / "replay.py"))
    unique_keys = acceptance["unique_keys"]
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    policy = json.loads(
        (ACCEPTANCE / "seed.json").read_text(encoding="utf-8"), object_pairs_hook=unique_keys,
    )
    rubric = policy["rubric"]
    cases = [run_case(case, rubric, acceptance["evaluate"]) for case in seed["cases"]]
    print(json.dumps({"rubric": rubric["id"], "cases": cases}, indent=2))


if __name__ == "__main__":
    main()
