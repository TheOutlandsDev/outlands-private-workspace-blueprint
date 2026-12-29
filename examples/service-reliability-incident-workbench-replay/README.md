# Service Reliability & Incident Workbench replay

Run the public Workbench CLI on fictional service observations. Each case uses
a new disposable SQLite workspace. Observation timestamps are fixed in the
fixtures.

[![OUTLANDS Service Reliability and Incident Workbench showing availability, incident recovery, and eight verified export payloads](../../assets/service-reliability-incident-workbench-branded.jpg)](../../assets/service-reliability-incident-workbench-branded.jpg)

*The fictional replay shows a 100-second availability window, recovery
after a second distinct healthy reading, and eight verified evidence files.
A review of an earlier revision creates no report directory.*

| Seeded case | Expected result |
| --- | --- |
| Availability | The 100-second window has 30 healthy, 25 down, 25 unknown, and 20 maintenance seconds. Known time is 55 seconds and eligible time is 80 seconds. The last snapshot adds no duration. |
| Recovery | The cached copy of a healthy reading leaves the incident in monitoring with a clean count of one. A second distinct healthy reading resolves the same incident. |
| Evidence export | Review tied to the previous case hash exits `2` with `CASE_REVISION_CONFLICT` and creates no report directory. Review of the current revision succeeds. All eight JSON and CSV payloads match the lengths and SHA-256 hashes in the private manifest. |

## Prepare the public Linux CLI

Use Linux with Python 3.12, `curl`, and `unshare`. The replay pins the required
files from the public [MIT Workbench source][source] and checks their lengths
and SHA-256 hashes before execution. The supplied sample recording is required
by the CLI's workspace initializer. The replay imports the Blueprint fixtures.

```sh
workbench_dir="$(mktemp -d)"
mkdir -p "$workbench_dir/examples" "$workbench_dir/reliability/vendor"
workbench_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/reliability-incident-workbench'
for file in LICENSE workbench.py examples/sample-recording.json \
  reliability/__init__.py reliability/application.py reliability/contracts.py \
  reliability/engine.py reliability/runtime.py reliability/schema.sql \
  reliability/vendor/__init__.py reliability/vendor/store_io.py; do
  curl -q --fail --silent --show-error --location \
    --output "$workbench_dir/$file" "$workbench_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use a writable temporary directory outside Git so the Workbench can create its
private instances. This command uses the Linux temporary filesystem.

```sh
TMPDIR=/dev/shm unshare --user --map-root-user --net \
  python3 -I -B examples/service-reliability-incident-workbench-replay/replay.py \
  --workbench-dir "$workbench_dir"
```

Expect `"result": "PASS"`. The replay checks the case and review hashes,
the exact export file set, unchanged fixtures, and scratch cleanup. The
prepared CLI stays in `workbench_dir`. Use only fictional inputs for shared
examples because Workbench exports retain the supplied observations.

[source]: https://github.com/TheOutlandsDev/outlands-public-tools/tree/4c97d9e74bd20bd5607cd76915e4c563b178cb31/systems/reliability-incident-workbench
