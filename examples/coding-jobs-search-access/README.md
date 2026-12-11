# Coding Jobs FTS5 search access replay

Test a fictional job search endpoint against a real SQLite FTS5 index. The
replay checks the result and the access decision at the WSGI application
boundary. A SQLite trace verifies whether each request reaches the database.

## Run offline

Use Python 3.10 or later with SQLite compiled with FTS5. Run from the
Blueprint root.

```sh
python3 -I -B examples/coding-jobs-search-access/replay.py
```

The replay invokes the application in-process with an in-memory database.
It uses no network, credentials, or existing search index.

| Case | Expected result |
| --- | --- |
| Authorized | A query for `cedartrace` returns only job `CJ-101`. A query for `lilacband` returns an empty list. Both return HTTP 200 and reach SQLite. |
| Signed out | The same matching query returns HTTP 401, a generic denial, and zero SQLite statements. |
| Signed in without permission | The matching query returns HTTP 403, the same generic denial, and zero SQLite statements. |

## How it works

The [seed](seed.json) supplies fictional job records, accounts, search grants,
and expected responses. The fixture supplies the WSGI `REMOTE_USER` variable
for signed-in accounts. In a deployed WSGI application, that variable comes
from trusted authentication infrastructure. The example checks the grant
before it parses the query or accesses SQLite.

The endpoint binds the search phrase as a parameter to the FTS5 `MATCH`
query and returns only the job ID and title. The replay validates the WSGI
responses and attaches a SQLite trace after seeding. It counts statements per
request and prints case results without storing the statements. The replay
covers the application boundary with fictional identities.

See [SQLite FTS5 query syntax](https://www.sqlite.org/fts5.html#full_text_query_syntax)
and the [WSGI specification](https://peps.python.org/pep-3333/).
