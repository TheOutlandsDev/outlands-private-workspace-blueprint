"""Replay a fictional Program Tracker import into a disposable SQLite board."""

import argparse
from contextlib import closing
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
STAGES = {"planned": "Planned", "in_progress": "In progress", "done": "Done"}
CASES = {
    "first": ("First handoff", "imported", "Imported two work items"),
    "repeat": ("Repeat handoff", "already_imported", "Revision already imported"),
    "outdated": ("Outdated handoff", "stale_revision", "Stale revision rejected"),
}
SCHEMA = """
CREATE TABLE programs (
    program_id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    payload_sha256 TEXT NOT NULL
);
CREATE TABLE cards (
    card_id INTEGER PRIMARY KEY,
    program_id TEXT NOT NULL REFERENCES programs (program_id),
    item_id TEXT NOT NULL,
    title TEXT NOT NULL,
    stage TEXT NOT NULL CHECK (stage IN ('planned', 'in_progress', 'done')),
    UNIQUE (program_id, item_id)
);
"""


def connect(path):
    database = sqlite3.connect(path)
    database.execute("PRAGMA foreign_keys = ON")
    return closing(database)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def import_revision(database, payload):
    if payload.keys() != {"program_id", "title", "revision", "items"}:
        raise ValueError("Unexpected program fields")
    program, title, revision, items = (payload[key] for key in ("program_id", "title", "revision", "items"))
    if not nonempty(program) or not nonempty(title) or type(revision) is not int or revision < 1:
        raise ValueError("Invalid program identity or revision")
    if not isinstance(items, list) or any(
        not isinstance(item, dict) or item.keys() != {"item_id", "title", "stage"}
        or not nonempty(item["item_id"]) or not nonempty(item["title"])
        or not isinstance(item["stage"], str) or item["stage"] not in STAGES
        for item in items
    ):
        raise ValueError("Invalid work items")
    if len(items) != len({item["item_id"] for item in items}):
        raise ValueError("Duplicate work item")
    items = sorted(items, key=lambda item: item["item_id"])
    normalized = json.dumps({**payload, "items": items}, sort_keys=True, separators=(",", ":"))
    digest = sha256(normalized.encode("utf-8")).hexdigest()
    with database:
        database.execute("BEGIN IMMEDIATE")
        current = database.execute(
            "SELECT revision, payload_sha256 FROM programs WHERE program_id = ?", (program,)
        ).fetchone()
        if current is not None:
            if revision < current[0]:
                return "stale_revision"
            if revision == current[0]:
                return "already_imported" if digest == current[1] else "revision_conflict"
        database.execute("""
            INSERT INTO programs VALUES (?, ?, ?, ?)
            ON CONFLICT (program_id) DO UPDATE SET title=excluded.title, revision=excluded.revision,
                                                   payload_sha256=excluded.payload_sha256
        """, (program, title, revision, digest))
        database.executemany("""
            INSERT INTO cards (program_id, item_id, title, stage) VALUES (?, ?, ?, ?)
            ON CONFLICT (program_id, item_id) DO UPDATE SET title=excluded.title, stage=excluded.stage
        """, [(program, item["item_id"], item["title"], item["stage"]) for item in items])
    return "imported"


def snapshot(database, program_id):
    title, revision = database.execute(
        "SELECT title, revision FROM programs WHERE program_id = ?", (program_id,)
    ).fetchone()
    cards = [
        {"card_id": card_id, "item_id": item, "title": name, "stage": stage}
        for card_id, item, name, stage in database.execute("""
            SELECT card_id, item_id, title, stage FROM cards
            WHERE program_id = ? ORDER BY card_id
        """, (program_id,))
    ]
    return {"program_id": program_id, "title": title, "revision": revision, "cards": cards}


def import_and_read(path, payload):
    with connect(path) as database:
        outcome = import_revision(database, payload)
    with connect(path) as database:
        return {"incoming_revision": payload["revision"], "outcome": outcome,
                "board": snapshot(database, payload["program_id"])}


def replay(seed):
    original, newer = seed["revisions"]
    with TemporaryDirectory(prefix="program-tracker-") as directory:
        scratch = Path(directory)
        ledger = scratch / "board.sqlite3"
        with connect(ledger) as database:
            database.executescript(SCHEMA)
        first = import_and_read(ledger, original)
        repeated = import_and_read(ledger, original)
        advanced = import_and_read(ledger, newer)
        if advanced["outcome"] != "imported" or advanced["board"]["revision"] != newer["revision"]:
            raise SystemExit("FAIL: newer revision did not advance the board")
        outdated = import_and_read(ledger, original)
    if scratch.exists():
        raise SystemExit("FAIL: program ledger scratch directory remains")
    results = dict(zip(CASES, (first, repeated, outdated)))
    if results != seed["expected"] or outdated["board"] != advanced["board"]:
        raise SystemExit("FAIL: unexpected board handoff result")
    return {"cases": results, "scratch_removed": True}


def render(report):
    controls = []
    panels = []
    for index, (key, outcome) in enumerate(report["cases"].items()):
        label, decision, message = CASES[key]
        if outcome["outcome"] != decision:
            raise SystemExit("FAIL: cannot render unexpected handoff decision")
        pressed = "true" if index == 0 else "false"
        hidden = "" if index == 0 else " hidden"
        controls.append(f'<button type="button" aria-controls="{key}" aria-pressed="{pressed}">{label}</button>')
        board = outcome["board"]
        columns = []
        for stage, heading in STAGES.items():
            cards = [
                f'<li data-card-id="{card["card_id"]}">{escape(card["title"])}</li>'
                for card in board["cards"] if card["stage"] == stage
            ]
            items = "".join(cards) or '<li class="empty">No cards</li>'
            columns.append(f'<section aria-label="{heading}" class="column"><h3>{heading}</h3><ul>{items}</ul></section>')
        panels.append(f'''
<section id="{key}" class="snapshot" aria-label="{label}"{hidden}>
  <div class="program">
    <div><h2>{escape(board["title"])}</h2><p>Board revision <strong class="revision">{board["revision"]}</strong></p></div>
    <div class="handoff"><strong class="decision {decision}">{message}</strong>
      <p>Incoming revision <span class="incoming">{outcome["incoming_revision"]}</span></p></div>
  </div>
  <div class="columns">{"".join(columns)}</div>
</section>''')
    return (HERE / "board.html").read_text(encoding="utf-8").replace(
        "<!-- handoff-controls -->", "\n".join(controls)
    ).replace("<!-- handoff-panels -->", "\n".join(panels))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", action="store_true", help="Print the read-only HTML board.")
    args = parser.parse_args()
    report = replay(json.loads((HERE / "seed.json").read_text(encoding="utf-8")))
    print(render(report) if args.board else json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
