"""Adapt the pinned public library to the replay's bounded fixture input."""

from dataclasses import asdict
import json
import sys

from evaluator import rolling_score
from ingestion import MAX_BYTES, ReferenceError, ingest_jsonl


def evaluate(text):
    batch = ingest_jsonl(text)
    ingestion = dict(
        accepted_records=len(batch.records),
        duplicates=batch.duplicates,
        issues=[asdict(issue) for issue in batch.issues],
    )
    try:
        scores = {
            method: asdict(rolling_score(batch, min_history=2, method=method, window=2, season=2))
            for method in ("last", "mean", "seasonal")
        }
    except ReferenceError as error:
        return dict(status="REVIEW_REQUIRED", code=str(error), ingestion=ingestion, scores=None)
    return dict(status="PASS", code=None, ingestion=ingestion, scores=scores)


def main():
    try:
        text = sys.stdin.buffer.read(MAX_BYTES + 1).decode("utf-8")
        report = evaluate(text)
    except UnicodeDecodeError:
        report = dict(status="ERROR", code="INPUT_TEXT_INVALID")
    except ReferenceError as error:
        report = dict(status="ERROR", code=str(error))

    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return {"PASS": 0, "REVIEW_REQUIRED": 1, "ERROR": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
