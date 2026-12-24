# Incident Timeline Checker replay

Validate the declared history of a fictional incident and read its state at a
fixed cutoff. The checker binds the events to an exact incident revision and
uses explicit event ordinals.

| Seeded case | Expected CLI result |
| --- | --- |
| Resolved | Exit 0 and `PASS` at cutoff 25. Open, acknowledgement, and resolution are effective. The state is `resolved`. |
| Reopen at the cutoff | Exit 0 and `PASS` at both cutoffs. At 39 the state is `resolved` and the reopen event is listed as future. At 40 the state is `open` and the reopen event is effective. |
| Invalid transition | Exit 1 and `REVIEW_REQUIRED` with `TRANSITION_INVALID` at event row 3. The reopen comes before any resolution. The checker withholds the assessment and qualified scope hash. |

Successful reports qualify the supplied timeline. The replay checks the report
flags for incident updates, notifications, and recovery. Keep live incident
records and reports private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned MIT checker source and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/incident-timeline-checker)
before going offline. The replay checks the byte length and SHA-256 hash of
each runtime and notice file.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/incident-timeline-checker'
for file in incidents.py health_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/incident-timeline-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the three-case replay. The cutoff case evaluates
its seeded history twice in scratch, once at 39 and once at 40. The replay
compares the complete reports and exit codes, checks fixture and scratch file
fingerprints after each invocation, and removes scratch on exit. The downloaded
checker stays in `checker_dir`.
