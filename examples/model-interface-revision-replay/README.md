# Model Interface Revision Checker replay

Compare two pinned interface declarations for a fictional HVAC classifier.
The baseline takes a batch of feature vectors and declares three probability
values per example. The replay uses JSON declarations and fictional artifact
digests. It loads no model, runs no inference, and grants no deployment approval.

| Case | Expected CLI result |
| --- | --- |
| Optional input | Exit 0 and `PASS`. The candidate adds the optional `diagnostics` input and preserves the three-value output. |
| Output width change | Exit 1 and `REVIEW_REQUIRED`. The candidate widens `probabilities` from three to four values, and the checker reports `SHAPE_CHANGED` for that output. |
| Stale candidate pin | Exit 2 and `MANIFEST_PIN_INVALID`. The fixture uses the widened declaration with the old candidate pin. The checker rejects the request before comparing ports. |

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/model-interface-revision-checker)
before going offline. The replay verifies every downloaded file's byte length
and SHA-256 hash against this revision before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/model-interface-revision-checker'
for file in revisions.py model_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The new network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/model-interface-revision-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It checks the full CLI report and
exit code for each case, verifies the fixture and scratch fingerprints after
each run, and removes scratch files. The downloaded public checker files remain
in `checker_dir`. A passing declaration check leaves artifact bytes and runtime
compatibility unverified.
