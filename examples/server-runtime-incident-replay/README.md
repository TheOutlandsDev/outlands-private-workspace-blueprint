# Server Runtime Incident Classifier replay

Classify saved fictional observations with the public runtime classifier CLI.

| Seeded case | Expected CLI result |
| --- | --- |
| Outage fallback | A service marked `down` with no runtime status yields one critical incident. |
| Scheduled maintenance | A fictional restart window yields one warning and zero critical incidents, even though the saved health status is `down`. |
| Expected off | The stopped service yields zero incidents. The same service observed online yields one warning. |

All four classifier invocations exit successfully. The replay checks exact
incident counts, codes, severities, summaries, and selected runtime evidence.
For each expected incident it calculates the SHA-256 fingerprint of the fixed
`source|code|summary` text and compares it with the CLI report. The input
fixtures contain only fictional observations. Keep real names, schedules,
and incident evidence private.

## Prepare the public classifier

Use Linux with Python 3.12, `curl`, and `unshare`. Download the
[pinned MIT source and license](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/server-runtime-incident-classifier)
before going offline. The replay verifies each file's length and SHA-256.

```sh
classifier_dir="$(mktemp -d)"
mkdir "$classifier_dir/server_runtime"
classifier_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/server-runtime-incident-classifier'
for file in LICENSE server_runtime/__init__.py server_runtime/__main__.py server_runtime/classifier.py; do
  curl -q --fail --silent --show-error --location \
    --output "$classifier_dir/$file" "$classifier_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/server-runtime-incident-replay/replay.py \
  --classifier-dir "$classifier_dir"
```

Expect `"result": "PASS"` for the three seeded cases. The replay checks
fixture and scratch fingerprints after each invocation and removes the
scratch directory at the end. The downloaded classifier stays in
`classifier_dir`.
