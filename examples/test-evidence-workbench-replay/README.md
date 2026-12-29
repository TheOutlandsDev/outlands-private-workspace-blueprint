# Offline Test & Evidence Workbench replay

Exercise the public Workbench CLI with two pinned fictional arithmetic checks.
The replay verifies saved case and trust revisions, the stored SQLite evidence,
and the exact captured stdout and stderr bytes.

[![OUTLANDS Test & Evidence Workbench showing matched output, a mismatch, and a refused stale plan](../../assets/test-evidence-results-branded.jpg)](../../assets/test-evidence-results-branded.jpg)

*The fictional checks both produced `8`. One expected `8` and the other
expected `9`. The stale plan was refused before either check ran again.*

| Seeded case | Expected result |
| --- | --- |
| Matching output | The check adds 3 and 5. Output `8` matches the expected `8`, and the saved capture hash matches its bytes. |
| Mismatched output | The same arithmetic returns `8` where the case expects `9`. The run saves both values and marks the check unmatched. |
| Stale run plan | Revise the second case and resubmit the original two-case plan. The CLI exits 2 with `CASE_REVISION_CONFLICT` before either check is staged. No new run directory or artifact appears, and the prior evidence stays unchanged. |

## Prepare the pinned public CLI

Use Linux with Python 3.12, `curl`, and `unshare` with user and network namespace
support. Preparation downloads the required files from the public [MIT Workbench
source][source]. The replay checks all 12 file lengths and SHA-256 hashes before
and after execution.

```sh
workbench_dir="$(mktemp -d)"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/test-evidence-workbench'
for file in LICENSE workbench.py examples/sample-cases.json evidence/__init__.py \
  evidence/application.py evidence/contracts.py evidence/jobs.py evidence/runner.py \
  evidence/runtime.py evidence/schema.sql evidence/vendor/__init__.py evidence/vendor/store_io.py; do
  mkdir -p "$(dirname "$workbench_dir/$file")"
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use writable temporary storage outside Git. The command runs in a separate
network namespace. Only the two pinned arithmetic checks are approved and run.
The Workbench runs those checks with the local operator's filesystem permissions.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/test-evidence-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"` with one matching and one unmatched check. The
disposable workspace, SQLite database, and staged run files are removed on exit.
The prepared public files stay in `workbench_dir`.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/test-evidence-workbench
