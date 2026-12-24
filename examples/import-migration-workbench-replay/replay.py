#!/usr/bin/env python3
"""Replay reviewed imports with the pinned public Workbench CLI."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "examples/conflicts.jsonl": (86, "efe0dca90987252ed0babacadb331aad4ac6cc62ecdec229c53effb16af7472f"),
    "examples/contract.json": (713, "78e0804cf28f7871778b40a97b0aab269a5774d397b22a16175d915d645e7054"),
    "examples/orders.csv": (161, "e45973a8bf270f51b5042be7d2ed8cf83016a505e99b01ccd9027049cf89af67"),
    "examples/preview-request.json": (1245, "12f623e780a6bc57d34da69eff0e20c805c5dab101e0ea748c9ab0fd000b86cf"),
    "examples/supplement.jsonl": (248, "ebd18cbd8e461d155b1f29a57a79a04a28f88ba7690572c3d9ff4856bca76720"),
    "migration/__init__.py": (71, "258b58099b1ed490bd8cd916c8be68c7b47112ad946ab9746ec0a29be1bf3d1e"),
    "migration/application.py": (9006, "259c1d357fdb30cda94464300ecc28133c0ffcb8699fc9cfe6e5f017b13364ff"),
    "migration/contracts.py": (6043, "21b533dbabf9eaaceebeefe78899403de8bc024f33df9f603eccbcd4d65cf407"),
    "migration/destination.py": (5700, "9f051d4aea3e4620b0d49d6f96ff9105d3c75e1e56062f6fdc31f05739bf2c6d"),
    "migration/engine.py": (6145, "6096f67fd807fb9712688b16052806742090630259d891762bd56bfd6abb4b52"),
    "migration/journal.py": (6117, "af7d0484c45da28a6ee2da08c4e42e7938604813c3461d6759f15fdc57d73c58"),
    "migration/runtime.py": (6723, "c4b3df99765ab670fc0e5c39c83c6df3401fc27bbbc94d3a4c397299882a51b6"),
    "migration/schema.sql": (398, "3f9cc678c8ff5abd2c99f74f44263b318dc16e7690eb0fd5745df4b80ed2044f"),
    "migration/vendor/__init__.py": (52, "eb915053ace1e183fa0d7d12bdadb8dc403c8abb4b10f93fb4a003112de19c2c"),
    "migration/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "workbench.py": (2672, "3cd7446598e48fcdb07b8203e218ae42f41fa0545c9d6d41d1715aba7c1cd0dd"),
}

ORDERS = "inbox/orders.csv"
SUPPLEMENT = "inbox/supplement.jsonl"
CONFLICTS = "inbox/conflicts.jsonl"
EXPECTED_ROWS = [
    dict(id="sample-a", quantity=3, amount="12.5", active=True, note="alpha"),
    dict(id="sample-b", quantity=7, amount="2", active=False, note="=SUM(1)"),
    dict(id="sample-c", quantity=0, amount="0", active=True, note=None),
]
ACCEPTED_SUMMARY = dict(input_rows=7, accepted_rows=3, duplicate_rows=2, rejected_rows=2,
                        conflict_rows=0, conflicting_keys=0)
CONFLICT_SUMMARY = dict(input_rows=5, accepted_rows=1, duplicate_rows=0, rejected_rows=1,
                        conflict_rows=3, conflicting_keys=1)
EXACT_REPEAT = "EXACT_PLAN_ALREADY_IMPORTED"
CONFLICT_ERROR = "CONFLICTING_KEYS_REQUIRE_NEW_PLAN"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))


def regular_bytes(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular file: {path.name}")
    return path.read_bytes()


def verify_pins(source, stage=None):
    for name, (size, digest) in PINNED_FILES.items():
        path = source / name
        require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular Workbench file: {name}")
        with path.open("rb") as reader:
            data = reader.read(size + 1)
        require(len(data) == size and sha256(data).hexdigest() == digest,
                f"Public Workbench file differs from its pin: {name}")
        if stage is not None:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def cli(runtime, workspace, command, *args, exit_code=0):
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "workbench.py", "--workspace", str(workspace), command, *args],
        cwd=runtime, env={"LC_ALL": "C.UTF-8", "PATH": str(runtime)},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
    )
    require(run.returncode == exit_code and run.stderr == b"",
            f"{workspace.name}: unexpected status from {command}.")
    lock = workspace / ".session-lock"
    require(not lock.exists() and not lock.is_symlink(), f"{workspace.name}: CLI left a session lock.")
    return json.loads(run.stdout)


def initialize(runtime, workspace):
    state = cli(runtime, workspace, "init")
    require(state["status"] == "INITIALIZED" and state["sequence"] == 0
            and state["jobs"] == state["plans"] == state["imports"] == [],
            f"{workspace.name}: expected an empty ledger.")
    require(stat.S_ISREG((workspace / "database/workbench.sqlite3").lstat().st_mode),
            "Expected a disposable SQLite index.")
    fixtures = sorted(name.removeprefix("examples/") for name in PINNED_FILES if name.startswith("examples/"))
    verify_fixtures(runtime, workspace, fixtures)
    return state["head"], fixtures


def verify_fixtures(runtime, workspace, fixtures):
    for name in fixtures:
        original = regular_bytes(runtime / "examples" / name)
        raw = regular_bytes(workspace / "inbox" / name)
        require((len(raw), sha256(raw).hexdigest()) == PINNED_FILES[f"examples/{name}"] and raw == original,
                f"{workspace.name}: seeded fixture changed: {name}")


def request(runtime, workspace, command, name, head, payload, exit_code=0):
    relative = f"inbox/{name}.json"
    with (workspace / relative).open("x", encoding="utf-8") as output:
        json.dump(dict(expected_head=head, actor="fictional_operator",
                       reason="Fictional import and migration replay", request=payload), output)
    return cli(runtime, workspace, command, "--file", relative, exit_code=exit_code)


def make_plan(runtime, workspace, name, head, sources, summary):
    contract = json.loads(regular_bytes(workspace / "inbox/contract.json"))
    output = request(runtime, workspace, "plan", name, head, dict(sources=sources, contract=contract))
    require(output["job"]["status"] == "completed", "Expected a completed preview job.")
    result = output["job"]["result"]
    plan_id = result["plan_id"]
    require(re.fullmatch(r"[0-9a-f]{32}", plan_id) and result["target"] == f"plans/{plan_id}",
            "Unexpected preview path.")
    inspected = cli(runtime, workspace, "inspect-plan", "--id", plan_id)
    plan = inspected["plan"]
    raw = regular_bytes(workspace / "plans" / plan_id / "plan.json")
    require(sha256(raw).hexdigest() == result["plan_sha256"] and json.loads(raw) == plan
            and inspected["result"] == result and plan["contract"] == contract
            and result["summary"] == plan["summary"] == summary, "Preview, pin, or exact counts differed.")
    return output["head"], result, plan


def import_request(plan):
    return dict(plan_id=plan["plan_id"], plan_sha256=plan["plan_sha256"], accept_rejections=True,
                checks=dict(quality=True, privacy=True, rights=True, context=True))


def source_pin(path):
    return PINNED_FILES["examples/" + path.removeprefix("inbox/")]


def verify_store(workspace, imported, plan):
    identifier = imported["import_id"]
    require(re.fullmatch(r"[0-9a-f]{32}", identifier) and imported["target"] == f"stores/{identifier}",
            "Unexpected store path.")
    root = workspace / "stores" / identifier
    path = root / "data.sqlite3"
    raw = regular_bytes(path)
    require({p.name for p in root.iterdir()} == {"data.sqlite3", "READY.json"}
            and json.loads(regular_bytes(root / "READY.json")) == imported
            and (len(raw), sha256(raw).hexdigest()) == (imported["database_bytes"], imported["database_sha256"])
            and all(imported[key] == plan[key] for key in ("plan_id", "plan_sha256", "fingerprint"))
            and (imported["record_count"], imported["provenance_count"], imported["rejected_count"]) == (3, 5, 2),
            "Ready marker, database digest, counts, or plan binding differed.")
    rows = []
    for number, record in enumerate(EXPECTED_ROWS, 1):
        encoded = canonical(record)
        rows.append((number, canonical(record["id"]), encoded, sha256(encoded.encode("utf-8")).hexdigest()))
    provenance = [
        (1, ORDERS, 2, 2, source_pin(ORDERS)[1]), (2, ORDERS, 3, 3, source_pin(ORDERS)[1]),
        (1, ORDERS, 4, 4, source_pin(ORDERS)[1]), (2, SUPPLEMENT, 1, 1, source_pin(SUPPLEMENT)[1]),
        (3, SUPPLEMENT, 2, 2, source_pin(SUPPLEMENT)[1]),
    ]
    rejected = [
        (ORDERS, 5, 5, source_pin(ORDERS)[1], "INTEGER_VALUE_INVALID"),
        (SUPPLEMENT, 3, 3, source_pin(SUPPLEMENT)[1], "REQUIRED_VALUE_MISSING"),
    ]
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        require(db.execute("SELECT record_id,key_json,data_json,sha256 FROM records ORDER BY record_id").fetchall()
                == rows, "Normalized rows or row hashes differed.")
        require(db.execute("SELECT path,format,bytes,sha256 FROM sources ORDER BY path").fetchall()
                == [(ORDERS, "csv", *source_pin(ORDERS)), (SUPPLEMENT, "jsonl", *source_pin(SUPPLEMENT))],
                "Source lengths or hashes differed.")
        require(db.execute("SELECT record_id,source,first_line,last_line,source_sha256 FROM provenance "
                           "ORDER BY source,first_line,last_line").fetchall() == provenance,
                "Accepted source provenance differed.")
        require(db.execute("SELECT source,first_line,last_line,source_sha256,code FROM rejected "
                           "ORDER BY source,first_line,last_line").fetchall() == rejected,
                "Rejection codes or provenance differed.")
        require(db.execute("PRAGMA foreign_key_check").fetchall() == [], "Broken store foreign keys.")


def acceptance_and_repeat(runtime, workspace):
    head, fixtures = initialize(runtime, workspace)
    sources = [dict(path=ORDERS, format="csv"), dict(path=SUPPLEMENT, format="jsonl")]
    head, plan, _ = make_plan(runtime, workspace, "review", head, sources, ACCEPTED_SUMMARY)
    response = request(runtime, workspace, "import", "approved", head, import_request(plan))
    require(response["job"]["status"] == "completed", "Reviewed import did not complete.")
    imported = response["job"]["result"]
    inspected = cli(runtime, workspace, "inspect-import", "--id", imported["import_id"])
    require(inspected["result"] == imported and inspected["destination_verified"]
            and inspected["records"] == EXPECTED_ROWS, "CLI readback differed from the reviewed import.")
    verify_store(workspace, imported, plan)

    head, repeated_plan, _ = make_plan(runtime, workspace, "repeat-plan", response["head"],
                                       sources, ACCEPTED_SUMMARY)
    require(repeated_plan["plan_id"] != plan["plan_id"] and repeated_plan["fingerprint"] == plan["fingerprint"],
            "Exact repeat did not use a fresh plan with the original fingerprint.")
    before = cli(runtime, workspace, "overview")
    refusal = request(runtime, workspace, "import", "repeat-import", head, import_request(repeated_plan), exit_code=2)
    after = cli(runtime, workspace, "overview")
    require(refusal == {"error": EXACT_REPEAT} and before == after and after["imports"] == [imported]
            and {p.name for p in (workspace / "stores").iterdir()} == {imported["import_id"]},
            "Exact repeat changed the ledger or created a second store.")
    verify_store(workspace, imported, plan)
    verify_fixtures(runtime, workspace, fixtures)


def conflicting_key(runtime, workspace):
    head, fixtures = initialize(runtime, workspace)
    sources = [dict(path=ORDERS, format="csv"), dict(path=CONFLICTS, format="jsonl")]
    head, result, plan = make_plan(runtime, workspace, "conflict-plan", head, sources, CONFLICT_SUMMARY)
    conflict, = plan["conflicts"]
    require(conflict["key"] == "sample-a" and conflict["rows"] == 3, "Unexpected conflicting key.")
    variants = sorted(conflict["variants"], key=lambda row: row["data"]["quantity"])
    expected = [
        (EXPECTED_ROWS[0], ORDERS, [2, 4]),
        (dict(EXPECTED_ROWS[0], quantity=9), CONFLICTS, [1]),
    ]
    require(len(variants) == len(expected), "Wrong number of conflicting values.")
    for variant, (data, path, lines) in zip(variants, expected):
        require(variant["data"] == data
                and variant["sha256"] == sha256(canonical(data).encode("utf-8")).hexdigest()
                and variant["provenance"] == [
                    dict(source=path, first_line=line, last_line=line, source_sha256=source_pin(path)[1])
                    for line in lines
                ], "Conflicting values, hashes, or provenance differed.")
    before = cli(runtime, workspace, "overview")
    refusal = request(runtime, workspace, "import", "conflict-import", head, import_request(result), exit_code=2)
    after = cli(runtime, workspace, "overview")
    require(refusal == {"error": CONFLICT_ERROR} and before == after and after["imports"] == []
            and not any((workspace / "stores").iterdir()), "Conflict changed the ledger or created a store.")
    verify_fixtures(runtime, workspace, fixtures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared public CLI and fictional inputs")
    args = parser.parse_args()
    source = args.workbench_dir.resolve(strict=True)
    with TemporaryDirectory(prefix="import-migration-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        verify_pins(source, stage=runtime)
        acceptance_and_repeat(runtime, scratch / "reviewed-import")
        conflicting_key(runtime, scratch / "conflicting-key")
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable runtime and SQLite workspaces were left behind.")
    print(json.dumps({
        "result": "PASS",
        "reviewed_import": dict(**ACCEPTED_SUMMARY, stored_rows=3, accepted_provenance_locations=5),
        "exact_repeat": dict(error=EXACT_REPEAT, registered_imports=1, store_directories=1, ledger_unchanged=True),
        "conflicting_key": dict(error=CONFLICT_ERROR, variants=2, source_locations=3,
                                registered_imports=0, store_directories=0, ledger_unchanged=True),
        "fixture_hashes_unchanged": True,
        "disposable_workspaces_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
