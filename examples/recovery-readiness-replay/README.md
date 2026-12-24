# Recovery Readiness Planner replay

Check whether the declared evidence for a fictional game-server incident is
ready for manual recovery review. The policy requires component health,
incident resolution, and a restore drill. Each evidence declaration binds to
the selected check and policy, and each check binds to the incident revision.

| Seeded case | Expected CLI result |
| --- | --- |
| Ready for review | Exit 0 and `PASS`. All three roles have fresh passing evidence. Health evidence is exactly 60 seconds old, the allowed maximum. The planner returns a qualified scope hash. |
| Stale health evidence | Exit 1 and `REVIEW_REQUIRED` with `EVIDENCE_STALE`. Only the health evidence ages to 61 seconds. The planner retains the assessment and withholds the qualified scope hash. |
| Missing restore evidence | Exit 1 and `REVIEW_REQUIRED` with `CHECK_EVIDENCE_MISSING`. The restore check remains declared. The planner retains the assessment and withholds the qualified scope hash. |

The fixtures use fixed time values. The reports set `recovery_authorized`
and `recovery_performed` to false. Keep actual incident records, health
observations, and restore evidence private.

## Prepare the public planner

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned MIT planner source and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/recovery-readiness-planner)
before going offline. The replay checks the byte length and SHA-256 hash of
every runtime and notice file.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/recovery-readiness-planner'
for file in recovery.py health_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/recovery-readiness-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares every complete report and
exit code, verifies the fixture and scratch fingerprints after each case, and
removes the scratch directory. The downloaded tools stay in `checker_dir`.
