# Program Tracker board handoff replay

Import a fictional program into a local board and compare the three recorded
outcomes. The board is read-only and uses the results of the SQLite replay.

| Case | Expected result |
| --- | --- |
| First handoff | Dune Field Study revision 1 creates two cards. Draft field guide is Planned, and Review sample roster is In progress. |
| Repeat handoff | Reopening the ledger and importing revision 1 again preserves both card IDs and columns. |
| Outdated handoff | Revision 2 has moved Draft field guide to Done. Importing revision 1 again is rejected and leaves the two cards at revision 2. |

Run from the Blueprint root with Python 3.10+ and SQLite.

```sh
python3 -I -B examples/program-tracker-board-handoff/replay.py
board_path="$(mktemp --suffix=.html)"
python3 -I -B examples/program-tracker-board-handoff/replay.py --board > "$board_path"
printf '%s\n' "$board_path"
```

Open the printed file in Chromium and select each handoff outcome. To check
them automatically with an installed Chromium or Chrome:

```sh
python3 -I -B examples/program-tracker-board-handoff/browser_check.py
```

The [fixture](seed.json) pins the program revisions and expected card IDs.
In one transaction the importer compares the incoming revision and a
digest of its normalized content with the saved revision, then upserts
supplied work items by program ID and item ID. Omitted items are retained.
A same-revision repeat returns the existing board, and a conflicting payload
or older revision leaves it intact. The browser check reuses the
[Compute Pool Chromium runner](../compute-pool-dashboard-replay/README.md).
The replay needs no network access, external board, or credentials.
