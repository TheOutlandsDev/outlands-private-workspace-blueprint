# Alert Correlation Planner replay

Group fictional alerts for manual review. The planner uses a fixed window
anchored to the first alert in each group and binds every alert to an exact
component snapshot.

| Seeded case | Expected CLI result |
| --- | --- |
| Fixed window | Exit 0 and `PASS`. With a 10-tick window, alerts at 0 and 10 group together and the alert at 20 starts a second group. The first group's highest severity is critical. |
| Partition isolation | Exit 0 and `PASS`. Three alerts at tick 10 stay in separate groups because their component or key differs. |
| Stale component revision | Exit 1 and `REVIEW_REQUIRED` with `SNAPSHOT_MISMATCH` at alert row 1. The planner withholds the grouping plan and qualified scope hash. |

The replay checks `notifications_sent` and `alerts_suppressed` in every report.
Both must be false. Each successful plan must account for all three alerts and
report `suppressed_alerts` as zero. Keep live alerts and component snapshots private.

## Prepare the public planner

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned MIT planner source and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/alert-correlation-planner)
before going offline. The replay checks each downloaded file's byte length and
SHA-256 hash.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/alert-correlation-planner'
for file in alerts.py health_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/alert-correlation-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the three-case replay. It compares the complete
reports and exit codes, checks fixture and scratch file fingerprints after each
invocation, and removes scratch on exit. The downloaded planner stays in
`checker_dir`.
