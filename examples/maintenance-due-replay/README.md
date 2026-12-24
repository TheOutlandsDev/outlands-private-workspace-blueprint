# Maintenance Due Planner replay

Evaluate fictional service intervals using a declared cutoff and a cumulative
usage snapshot. The seeded time threshold is tick 120, the usage threshold is
150 hours, and meter readings may be up to 10 ticks old.

| Seeded case | Expected result |
| --- | --- |
| Usage threshold | At tick 100, a reading of exactly 150 hours is 10 ticks old. Service is `due` by usage and the time interval is still open. |
| Stale usage | The same amount is one tick too old and the time interval is still open. The planner returns `METER_STALE`, a null usage decision, and an `unknown` due state. |
| Time threshold | At tick 120, service is `due` by time. The meter is still stale and the usage decision stays null. |

The planner returns exit 1 and `REVIEW_REQUIRED` for all three cases because
either service is due or the input leaves the due state uncertain. The replay
compares each full report and requires `schedule_created` and
`service_performed` to be false. Keep actual meter readings and service records
private.

## Prepare the public planner

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned MIT planner source and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/maintenance-due-planner)
before going offline. The replay verifies the length and SHA-256 of each file.

```sh
planner_dir="$(mktemp -d)"
planner_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/maintenance-due-planner'
for file in due.py service_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$planner_dir/$file" "$planner_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/maintenance-due-replay/replay.py \
  --planner-dir "$planner_dir"
```

Expect `"result": "PASS"` for the three-case replay. The harness checks fixture
and scratch fingerprints after each invocation and removes its scratch
directory at the end. The downloaded planner stays in `planner_dir`.
