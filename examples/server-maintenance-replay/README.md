# Server Maintenance Planner replay

Check whether a fictional running game server is ready for a restart plan.
Each request supplies declarations about the target, player count, observation
age, and backup. The planner prints a checklist or a reason to hold.

| Seeded case | Expected result |
| --- | --- |
| Ready to plan | The observation age is exactly 300 seconds, the configured maximum. The planner returns `PLAN_READY` and an ordered nine-step checklist. |
| Stale observation | Only the observation age changes to 301 seconds. The planner returns `OBSERVATION_STALE_OR_MISSING` with an empty checklist. |
| Unverified backup | The observation stays at 300 seconds and the backup flag changes to false. The planner returns `VERIFIED_BACKUP_REQUIRED` with an empty checklist. |

All three declarations are valid CLI inputs and return exit 0. Check the JSON
status for the plan decision. Every report must have `execution_performed: false`.
Keep actual service details, observations, and backup evidence private.

## Prepare the public tool

Use Linux with Python 3.12–3.15, `curl`, and `unshare`. Download the
[pinned MIT Server Maintenance Planner 0.1.0 source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/ef68892d3f48d52f97708ae6e8ccaa4472542929/tools/server-maintenance)
before going offline. The replay checks each source and notice file's size
and SHA-256 hash before running the planner.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/ef68892d3f48d52f97708ae6e8ccaa4472542929/tools/server-maintenance'
for file in maintenance.py maintenance_windows.py LICENSE THIRD-PARTY-NOTICES.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/server-maintenance-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It checks all three exact reports and
removes the scratch directory. The fixture hashes and staged files stay
unchanged. The downloaded tool files remain in `checker_dir`.
