# Service Availability Incident Tracker replay

Replay saved fictional check results through the public tracker CLI. The
tracker classifies each snapshot and can carry an active incident between
invocations using a disposable state file.

| Seeded case | Expected CLI result |
| --- | --- |
| Optional check fails | Exit 0. All required checks pass, so the service stays `online` and no incident opens. |
| Incident resumes and recovers | Exit 0 on both runs. The first run saves a `degraded` incident. The second run loads it, records an `offline` observation, and closes the incident on recovery. The report records `offline` as the worst state and a duration of 420 seconds. |
| Repeated observation | Exit 2. An observation at the last saved timestamp is rejected. The existing state file and its SHA-256 hash stay unchanged. |

The replay stages separate input and state files, checks full reports and
checks the saved state after each stateful run. It uses saved fictional
observations and leaves actual monitoring records private.

## Prepare the public tracker

Use Linux with Python 3.12, `curl`, and `unshare`. Download the
[pinned MIT source and license](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/service-availability-incident-tracker)
before going offline. The replay verifies the length and SHA-256 of each
downloaded file.

```sh
tracker_dir="$(mktemp -d)"
mkdir "$tracker_dir/availability_tracker"
tracker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/service-availability-incident-tracker'
for file in LICENSE availability_tracker/__init__.py availability_tracker/__main__.py availability_tracker/tracker.py; do
  curl -q --fail --silent --show-error --location \
    --output "$tracker_dir/$file" "$tracker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/service-availability-incident-replay/replay.py \
  --tracker-dir "$tracker_dir"
```

Expect `"result": "PASS"`. The replay checks that fixture bytes stay unchanged
and removes its disposable scratch and state after the run. The downloaded
tracker stays in `tracker_dir`.
