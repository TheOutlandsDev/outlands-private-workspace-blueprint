# Crash Telemetry Report replay

Run the public report CLI against fictional saved telemetry. The replay builds
a temporary SQLite database and stages three JSON inputs for each case. Every
report uses the same fixed UTC reference, `2042-06-08T12:03:00Z`.

| Seeded case | Expected result |
| --- | --- |
| Fresh at the limit | Exit `0`. Row `19` wins by ID even though row `3` has a later timestamp. The selected row is exactly 180 seconds old and fresh. CPU, GPU, and storage peaks are 52, 43, and 34 °C. The saved guard is armed and quarantine is unlatched. |
| Stale but readable | Exit `0`. Moving the selected row one second earlier gives an age of 181 seconds. The report marks it stale and retains the saved readings and statuses. |
| Unsafe export | Exit `1`. A fictional WAL sidecar makes the report refuse the database. The report contains the refusal and no database snapshot or GPU readings. The other saved JSON remains readable. |

The sidecar is a small fictional marker used to exercise the presence check.
The replay verifies unchanged fixture and staged file hashes, including the
refused database and sidecar. It removes the scratch directory after testing.

## Prepare the public report CLI

Use Linux with Python 3.12, `curl`, and `unshare`. The MIT license and three
runtime files below come from the commit tagged in the [v0.1.0 release][release].
The replay verifies their lengths and SHA-256 hashes before starting the CLI.

```sh
report_dir="$(mktemp -d)"
mkdir "$report_dir/crash_telemetry"
report_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/f889f7362f279f2f36d644ad715252bc144d1bdb/tools/crash-telemetry-report'
for file in LICENSE crash_telemetry/__init__.py crash_telemetry/__main__.py crash_telemetry/report.py; do
  curl -q --fail --silent --show-error --location \
    --output "$report_dir/$file" "$report_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/crash-telemetry-report-replay/replay.py \
  --report-dir "$report_dir"
```

Expect `"result": "PASS"` with checks for the complete reports, exact exit
codes, unchanged inputs, and cleanup. The prepared report CLI stays in
`report_dir`. Share only fictional telemetry because reports can include device
identifiers and recorded system status.

[release]: https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/crash-telemetry-report-v0.1.0
