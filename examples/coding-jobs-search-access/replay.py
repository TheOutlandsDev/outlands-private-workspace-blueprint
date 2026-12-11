"""Verify a fictional Coding Jobs search endpoint against SQLite FTS5."""
import argparse
from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlencode
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator


SEED = Path(__file__).with_name("seed.json")
DENIAL = {"error": "Search unavailable for this account."}
CASES = {
    "authorized": "found the exact job and returned an empty result for the missing term",
    "signed_out": "returned 401 and executed zero SQLite statements",
    "signed_in_without_permission": "returned 403, exposed no jobs, and executed zero SQLite statements",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def respond(start_response, status, payload, *extra_headers):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
        *extra_headers,
    ]
    start_response(status, headers)
    return [body]


def search_app(db, grants):
    def app(environ, start_response):
        if environ["PATH_INFO"] != "/search":
            return respond(start_response, "404 Not Found", {"error": "Not found."})
        if environ["REQUEST_METHOD"] != "GET":
            return respond(start_response, "405 Method Not Allowed",
                           {"error": "Use GET."}, ("Allow", "GET"))
        actor = environ.get("REMOTE_USER")
        if not actor:
            return respond(start_response, "401 Unauthorized", DENIAL,
                           ("WWW-Authenticate", 'Bearer realm="fictional-coding-jobs"'))
        if grants.get(actor) is not True:
            return respond(start_response, "403 Forbidden", DENIAL)

        queries = parse_qs(environ["QUERY_STRING"], keep_blank_values=True).get("q", [])
        if len(queries) != 1 or not queries[0].strip() or "\x00" in queries[0]:
            return respond(start_response, "400 Bad Request", {"error": "Supply one search phrase."})
        phrase = '"' + queries[0].strip().replace('"', '""') + '"'
        rows = db.execute(
            "SELECT job_id, title FROM jobs WHERE jobs MATCH ? ORDER BY job_id",
            (phrase,),
        )
        return respond(start_response, "200 OK",
                       {"jobs": [{"job_id": job_id, "title": title} for job_id, title in rows]})

    return app


def request(app, actor, term):
    environ = {
        "REQUEST_METHOD": "GET",
        "SCRIPT_NAME": "",
        "PATH_INFO": "/search",
        "QUERY_STRING": urlencode({"q": term}),
        "wsgi.input": BytesIO(),
    }
    setup_testing_defaults(environ)
    if actor is not None:
        environ["REMOTE_USER"] = actor
    received = {}
    chunks = []

    def capture(status, headers, exc_info=None):
        received.update(status=status, headers=dict(headers))
        return chunks.append

    result = app(environ, capture)
    try:
        chunks.extend(result)
    finally:
        result.close()
    require(received["headers"]["Cache-Control"] == "no-store", "Response cache policy differs.")
    return received["status"], json.loads(b"".join(chunks))


def replay(db, seed):
    db.execute("CREATE VIRTUAL TABLE jobs USING fts5(job_id UNINDEXED, title, summary)")
    db.executemany("INSERT INTO jobs(job_id, title, summary) VALUES (?, ?, ?)", seed["jobs"])
    db.commit()
    app = validator(search_app(db, seed["grants"]))
    cases = seed["cases"]
    require(cases.keys() == CASES.keys(), "The seed must contain all three cases.")
    statement_count = 0

    def count_statement(_statement):
        nonlocal statement_count
        statement_count += 1

    db.set_trace_callback(count_statement)
    for name, description in CASES.items():
        case = cases[name]
        require(len(case["requests"]) == (2 if name == "authorized" else 1),
                "Unexpected number of requests for the seeded case.")
        for expected in case["requests"]:
            before = statement_count
            status, body = request(app, case["remote_user"], expected["term"])
            require(status == expected["status"] and body == expected["body"],
                    f"Unexpected response for {name}.")
            queried = statement_count > before
            require(queried == expected["uses_sqlite"], f"Unexpected SQLite access for {name}.")
        print(f"PASS {name}: {description}.")


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with closing(sqlite3.connect(":memory:")) as db:
            replay(db, seed)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, sqlite3.Error):
        raise SystemExit("Replay failed while reading the fictional seed or running SQLite FTS5 search.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS Coding Jobs FTS5 search access: 3/3 cases.")


if __name__ == "__main__":
    main()
