#!/usr/bin/env python3
"""Replay a fictional preview and inspect its approved DOCX offline."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile


PINNED_FILES = {
    "LICENSE": (1071, "59e2d0804192a0babd2b1ea9b00162bf12a8400f940717c0ecbbc186d6511614"),
    "documents/__init__.py": (68, "bbb1ca4416fc838109d241368e641e63f70f25888d106618e8a64978a24da380"),
    "documents/application.py": (9672, "bcd593486b2b7d1c1d9c4621ddac124eaaff51d9dfbdf3f5d38f30e40ad1bda1"),
    "documents/artifacts.py": (3611, "03a985a269dc0a8459cc4a0d2e6afd98fcc969c48082716b218a4d3fe9e7134b"),
    "documents/contracts.py": (7344, "e22a5591053cca72717fb299839b13fc6621e7ef4943d9513a8cc2b514f4887a"),
    "documents/journal.py": (6066, "639b33dc81188c811bf22b3f8b4eb1924aec05b1ec3de8e5cd6fcee08351534c"),
    "documents/model.py": (2117, "2f9e9c1b91bac8166bbea2ca76a9224cc5028ec51e492fd7782fb6bc070bb01a"),
    "documents/ooxml.py": (9569, "8f23abed1289a94b60feaba03fc14ec5ba458b4348a3acbe0305b9bf17af9dec"),
    "documents/runtime.py": (6744, "68925351e61dde376739ac1930e29d5831dde69573fa0a0b2ad94ee1014b3ef0"),
    "documents/schema.sql": (398, "3f9cc678c8ff5abd2c99f74f44263b318dc16e7690eb0fd5745df4b80ed2044f"),
    "documents/vendor/__init__.py": (52, "eb915053ace1e183fa0d7d12bdadb8dc403c8abb4b10f93fb4a003112de19c2c"),
    "documents/vendor/store_io.py": (7899, "0fcb16eecf1abed7d83ec9cf603a7b25cf4bea5e15be301d1ff2e76a67ab81e0"),
    "examples/template-request.json": (2701, "7bfd5617dbd5133e95bd70fb8dfc80dcbcb002a7f1b8050adfc02ce95eb696aa"),
    "examples/template.json": (2089, "1386758fc22ad238e7377e5135fabe627a3a6942e104fb7d84e6242ead4004c9"),
    "examples/values.json": (377, "e7cf6dd95fdadda972b534ed244722496d62cc633068b92f38256f333e6f3e32"),
    "workbench.py": (2914, "e7d807df69690e9d60d8bcf7875d2bdb70c9c13146813247b02ec19e1856e2c6"),
}

FIXTURES = ("template-request.json", "template.json", "values.json")
TITLE = "Service handoff for Sample instrument"
SECTIONS = ["summary", "items"]
HEADINGS = ["Summary", "Requested items"]
ROWS = [["Sample bracket", 3], ["Example cable", 4]]
TOTAL = 7
REFUSAL = "PREVIEW_NOT_REGISTERED_OR_PIN_MISMATCH"
DOCX_PARTS = {
    "[Content_Types].xml", "_rels/.rels", "docProps/core.xml", "docProps/app.xml",
    "word/document.xml", "word/styles.xml", "word/settings.xml", "word/_rels/document.xml.rels",
}
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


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
        stdin=subprocess.DEVNULL, capture_output=True, timeout=25,
    )
    require(run.returncode == exit_code and run.stderr == b"", f"Unexpected status from {command}.")
    lock = workspace / ".session-lock"
    require(not lock.exists() and not lock.is_symlink(), "CLI left a session lock.")
    return json.loads(run.stdout)


def request(runtime, workspace, command, name, head, payload, exit_code=0):
    relative = f"inbox/{name}.json"
    with (workspace / relative).open("xb") as output:
        output.write(canonical(dict(expected_head=head, actor="fictional_reviewer",
                                    reason="Fictional document replay", request=payload)))
    return cli(runtime, workspace, command, "--file", relative, exit_code=exit_code)


def verify_fixtures(runtime, workspace):
    for name in FIXTURES:
        data = regular_bytes(workspace / "inbox" / name)
        require((len(data), sha256(data).hexdigest()) == PINNED_FILES[f"examples/{name}"]
                and data == regular_bytes(runtime / "examples" / name), f"Seeded fixture differed: {name}")


def inspect(runtime, workspace, kind, response):
    job = response["job"]
    result = job["result"]
    identifier = result[f"{kind}_id"]
    require(job["status"] == "completed" and job["kind"] == kind
            and re.fullmatch(r"[0-9a-f]{32}", identifier) and result["target"] == f"{kind}s/{identifier}",
            f"Unexpected {kind} job or target.")
    saved = cli(runtime, workspace, f"inspect-{kind}", "--id", identifier)
    require(saved["result"] == result, f"Saved {kind} receipt differed.")
    return saved


def verify_preview(workspace, saved, template, values):
    preview = saved["preview"]
    result = saved["result"]
    require(preview["format"] == "outlands-document-preview-v1" and saved["docx_pixel_render"] is False
            and preview["title"] == TITLE and preview["included"] == SECTIONS and preview["omitted"] == ["notes"]
            and preview["template_sha256"] == result["template_sha256"] == template["template_sha256"]
            and preview["values_sha256"] == result["values_sha256"] == sha256(canonical(values)).hexdigest()
            and preview["summary"] == result["summary"] == dict(sections=2, paragraphs=2, tables=1, table_rows=2),
            "Preview headings, included sections, counts, or revision pins differed.")
    require([section["id"] for section in preview["sections"]] == SECTIONS
            and [section["title"] for section in preview["sections"]] == HEADINGS,
            "Expected the summary and item sections in order.")
    require(preview["sections"][0]["blocks"] == [
        dict(kind="paragraph", text=values["summary"]),
        dict(kind="paragraph", text="Prepared for Example review team"),
    ], "Expanded paragraph values differed.")
    table, = preview["sections"][1]["blocks"]
    require(table["kind"] == "table" and table["rows"] == ROWS
            and [column["label"] for column in table["columns"]] == ["Item", "Quantity"]
            and table["totals"] == [dict(field="quantity", label="Quantity", quantity=TOTAL)],
            "Fictional table rows or total differed.")
    raw = regular_bytes(workspace / result["target"] / "preview.json")
    require(raw == canonical(preview) and sha256(raw).hexdigest() == result["preview_sha256"],
            "Stored preview bytes or hash differed.")


def word_text(element):
    return "".join(node.text or "" for node in element.iter(WORD + "t"))


def verify_docx(raw, values):
    with ZipFile(BytesIO(raw)) as archive:
        names = archive.namelist()
        require(len(names) == len(DOCX_PARTS) and set(names) == DOCX_PARTS and archive.testzip() is None,
                "DOCX parts or CRC check differed.")
        parts = {name: ElementTree.fromstring(archive.read(name)) for name in names}
    for name in ("_rels/.rels", "word/_rels/document.xml.rels"):
        require(all(node.get("TargetMode", "Internal") == "Internal" for node in parts[name]),
                "Unexpected external DOCX relationship.")
    body = parts["word/document.xml"].find(WORD + "body")
    require(body is not None, "DOCX has no document body.")
    paragraphs = [word_text(node) for node in body.findall(WORD + "p")]
    require(paragraphs == [TITLE, "Summary", values["summary"], "Prepared for Example review team",
                           "Requested items", "Total quantity 7", ""],
            "DOCX paragraphs, section headings, or total differed.")
    table, = body.findall(WORD + "tbl")
    cells = [[word_text(cell) for cell in row.findall(WORD + "tc")] for row in table.findall(WORD + "tr")]
    require(cells == [["Item", "Quantity"], ["Sample bracket", "3"], ["Example cable", "4"]]
            and len(table.findall(".//" + WORD + "tblHeader")) == 1,
            "DOCX table cells or repeated header differed.")


def build_and_refuse(runtime, workspace, ready, preview, values, database):
    payload = dict(preview_id=preview["result"]["preview_id"], preview_sha256=preview["result"]["preview_sha256"],
                   checks=dict(quality=True, privacy=True, rights=True, context=True))
    built = request(runtime, workspace, "build", "build-reviewed", ready["head"], payload)
    saved = inspect(runtime, workspace, "build", built)
    result = saved["result"]
    target = workspace / result["target"]
    raw = regular_bytes(target / "document.docx")
    document_sha = sha256(raw).hexdigest()
    require({file.name for file in target.iterdir()} == {"document.docx", "preview.json", "BUILT.json"}
            and json.loads(regular_bytes(target / "BUILT.json")) == result
            and regular_bytes(target / "preview.json") == canonical(preview["preview"])
            and saved["preview"] == preview["preview"] and saved["docx_pixel_render"] is False
            and (result["document_bytes"], result["document_sha256"], result["parts"]) == (len(raw), document_sha, 8)
            and result["preview_id"] == payload["preview_id"] and result["preview_sha256"] == payload["preview_sha256"]
            and saved["inspection"]["model_matched"] is True, "DOCX receipt, length, hash or preview pin differed.")
    verify_docx(raw, values)

    before = cli(runtime, workspace, "overview")
    require(before["builds"] == [result] and before["unfinished_jobs"] == 0
            and all(job["status"] == "completed" for job in before["jobs"]),
            "Expected one registered build and completed jobs.")
    saved_db = regular_bytes(database)
    saved_files = {file.name: regular_bytes(file) for file in target.iterdir()}
    pin = payload["preview_sha256"]
    wrong_pin = ("1" if pin[0] == "0" else "0") + pin[1:]
    refused = request(runtime, workspace, "build", "build-wrong-pin", built["head"],
                      dict(payload, preview_sha256=wrong_pin), exit_code=2)
    require(refused == {"error": REFUSAL} and cli(runtime, workspace, "overview") == before
            and regular_bytes(database) == saved_db
            and {directory.name for directory in (workspace / "builds").iterdir()} == {result["build_id"]}
            and {file.name: regular_bytes(file) for file in target.iterdir()} == saved_files,
            "Wrong preview hash changed the ledger, existing DOCX or build directories.")
    return document_sha


def replay(runtime, workspace):
    initial = cli(runtime, workspace, "init")
    database = workspace / "database/workbench.sqlite3"
    require(initial["status"] == "INITIALIZED" and initial["sequence"] == 0
            and initial["jobs"] == initial["templates"] == initial["previews"] == initial["builds"] == []
            and stat.S_ISREG(database.lstat().st_mode), "Expected a fresh disposable SQLite store.")
    verify_fixtures(runtime, workspace)
    seeded = json.loads(regular_bytes(workspace / "inbox/template.json"))
    values = json.loads(regular_bytes(workspace / "inbox/values.json"))
    response = cli(runtime, workspace, "save-template", "--file", "inbox/template-request.json")
    template = inspect(runtime, workspace, "template", response)
    result = template["result"]
    require(template["template"] == seeded and result["parent_id"] is None
            and result["template_sha256"] == sha256(canonical(seeded)).hexdigest(), "Saved template differed.")
    ready = request(runtime, workspace, "preview", "preview-selected", response["head"],
                    dict(template_id=result["template_id"], template_sha256=result["template_sha256"],
                         sections=SECTIONS, values=values))
    preview = inspect(runtime, workspace, "preview", ready)
    verify_preview(workspace, preview, result, values)
    require(not any((workspace / "builds").iterdir()), "Preview created a document build.")
    document_sha = build_and_refuse(runtime, workspace, ready, preview, values, database)
    verify_fixtures(runtime, workspace)
    return document_sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbench-dir", type=Path, required=True, help="Prepared public CLI and fictional fixtures")
    source = parser.parse_args().workbench_dir.resolve(strict=True)
    with TemporaryDirectory(prefix="document-template-replay-") as directory:
        scratch = Path(directory).resolve()
        runtime = scratch / "runtime"
        verify_pins(source, stage=runtime)
        document_sha = replay(runtime, scratch / "document-review")
        verify_pins(runtime)
        verify_pins(source)
    require(not scratch.exists(), "Disposable SQLite workspace or runtime was left behind.")
    print(json.dumps({
        "result": "PASS",
        "preview": dict(included=SECTIONS, omitted=["notes"], table_rows=2, total_quantity=TOTAL),
        "build": dict(docx_files=1, docx_parts=8, docx_sha256=document_sha, document_xml_verified=True),
        "wrong_preview_hash": dict(error=REFUSAL, new_builds=0, prior_docx_and_sqlite_unchanged=True),
        "fixture_hashes_unchanged": True,
        "disposable_workspace_cleaned": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
