# Rolling-Origin Backtest Planner replay

Plan folds on a fictional duct-pressure grid with a one-period gap from the
last training point to each forecast origin. The origin is excluded from
training. The planner requires at least three training points, advances two
periods between origins, and includes a fold only when both targets fit.

| Seeded case | Expected CLI result |
| --- | --- |
| Expanding history | Exit 0 and `PASS`. Origins 3, 5, and 7 use training windows [0, 2], [0, 4], and [0, 6]. Targets are [4, 6], [6, 8], and [8, 10]. |
| Capped history | Exit 0 and `PASS`. The same origins and targets use three-point training windows [0, 2], [2, 4], and [4, 6]. |
| Grid too short | Exit 1 and `REVIEW_REQUIRED` with `NO_EVALUATION_FOLDS`. The grid ends at 5. Origin 3 can reach the one-period target at 4, but the three-period target at 6 is outside the grid. No plan is returned. |

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public planner, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/rolling-origin-backtest-planner)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it runs the planner.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/rolling-origin-backtest-planner'
for file in backtests.py temporal_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/rolling-origin-backtest-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the complete CLI
reports and exit codes, checks the fixture and scratch fingerprints after each
case, and removes the scratch directory. The downloaded public files remain
in `checker_dir`. The fixtures contain grid and policy declarations. The
planner reads no observations, trains no model, and generates no forecast.
