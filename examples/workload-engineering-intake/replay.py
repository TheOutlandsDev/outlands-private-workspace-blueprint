"""Admit a fictional board card to a disposable SQLite intake queue."""

from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
TRACKER = HERE.parent / "program-tracker-board-handoff"
SCHEMA = """
CREATE TABLE intake_jobs (
    job_id INTEGER PRIMARY KEY,
    card_id INTEGER NOT NULL UNIQUE REFERENCES cards (card_id),
    board_revision INTEGER NOT NULL CHECK (board_revision > 0),
    workload_kind TEXT NOT NULL,
    proposal_sha256 TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued' CHECK (state = 'queued')
);
CREATE TABLE intake_decisions (
    attempt_id INTEGER PRIMARY KEY,
    program_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    requested_revision INTEGER NOT NULL,
    board_revision INTEGER,
    decision TEXT NOT NULL,
    job_id INTEGER REFERENCES intake_jobs (job_id)
);
"""


def proposal_sha256(request, card):
    proposal = {"request": request, "card": card}
    encoded = json.dumps(proposal, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def decide(database, request, approval, row):
    if row is None:
        return "card_missing", None
    card_id, revision, title, stage = row
    if revision != request["board_revision"]:
        return "stale_approval", None
    card = {"card_id": card_id, "title": title, "stage": stage}
    digest = proposal_sha256(request, card)
    if approval != {"decision": "approve", "proposal_sha256": digest}:
        return "approval_mismatch", None

    previous = database.execute(
        "SELECT job_id, proposal_sha256 FROM intake_jobs WHERE card_id = ?", (card_id,)
    ).fetchone()
    if previous is not None:
        if previous[1] == digest:
            return "already_queued", previous[0]
        return "card_already_queued", None

    inserted = database.execute("""
        INSERT INTO intake_jobs (card_id, board_revision, workload_kind, proposal_sha256)
        VALUES (?, ?, ?, ?)
    """, (card_id, revision, request["workload_kind"], digest))
    return "queued", inserted.lastrowid


def submit(database, request, approval):
    program_id = request["program_id"]
    item_id = request["item_id"]
    with database:
        database.execute("BEGIN IMMEDIATE")
        card = database.execute("""
            SELECT cards.card_id, programs.revision, cards.title, cards.stage
            FROM cards JOIN programs USING (program_id)
            WHERE program_id = ? AND item_id = ?
        """, (program_id, item_id)).fetchone()
        decision, job_id = decide(database, request, approval, card)
        database.execute("""
            INSERT INTO intake_decisions
                (program_id, item_id, requested_revision, board_revision, decision, job_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (program_id, item_id, request["board_revision"], card[1] if card else None, decision, job_id))
    return {"decision": decision, "job_id": job_id}


def snapshot(database):
    queries = {
        "jobs": """SELECT job_id, card_id, board_revision, workload_kind, proposal_sha256, state
                   FROM intake_jobs ORDER BY job_id""",
        "decisions": """SELECT program_id, item_id, requested_revision, board_revision, decision, job_id
                        FROM intake_decisions ORDER BY attempt_id""",
    }
    return {name: [list(row) for row in database.execute(query)] for name, query in queries.items()}


def replay_case(path, tracker, revisions, seed, case):
    request = seed["request"]
    connect = tracker["connect"]
    with connect(path) as database:
        database.executescript(tracker["SCHEMA"] + SCHEMA)
        for revision in revisions:
            if revision["revision"] > case["board_revision"]:
                continue
            if tracker["import_revision"](database, revision) != "imported":
                raise SystemExit("FAIL: board fixture did not import")
        board_before = tracker["snapshot"](database, request["program_id"])
        if board_before["revision"] != case["board_revision"]:
            raise SystemExit("FAIL: board fixture revision is missing")
    outcomes = []
    for _ in range(case["submissions"]):
        with connect(path) as database:
            outcomes.append(submit(database, request, seed["approval"]))
    with connect(path) as database:
        result = {
            "submissions": outcomes,
            "ledger": snapshot(database),
            "board_unchanged": tracker["snapshot"](database, request["program_id"]) == board_before,
        }
    if result != case["expected"]:
        raise SystemExit(f"FAIL: {case['name']}")
    return {"case": case["name"], **result}


def main():
    tracker = run_path(str(TRACKER / "replay.py"))
    revisions = json.loads((TRACKER / "seed.json").read_text(encoding="utf-8"))["revisions"]
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="workload-intake-") as directory:
        scratch = Path(directory)
        cases = [replay_case(scratch / f"case-{index}.sqlite3", tracker, revisions, seed, case)
                 for index, case in enumerate(seed["cases"], start=1)]
    if scratch.exists():
        raise SystemExit("FAIL: intake ledger scratch directory remains")
    print(json.dumps({"cases": cases, "scratch_removed": True}, indent=2))


if __name__ == "__main__":
    main()
