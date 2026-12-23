# Evidence Completeness Checker replay

Check evidence declarations for a fictional duct-pressure test. The run policy
requires an exit receipt and a stdout capture. Each declaration binds the run,
case, result, and policy to hashes derived from invented data.

| Seeded case | Expected CLI result |
| --- | --- |
| Complete evidence for a mismatch | Exit 0 and `PASS`. Both roles are complete and correctly bound. The case is eligible for manual evidence review, and the declared test result remains a mismatch. |
| Missing evidence role | Exit 1 and `REVIEW_REQUIRED` with `EVIDENCE_ROLE_MISSING`. The stdout capture is missing. The assessment lists the missing role and withholds the qualified scope hash. |
| Stale result binding | Exit 1 and `REVIEW_REQUIRED` with `RESULT_BINDING_MISMATCH`. The stdout capture points to an older result hash. The checker withholds the evidence assessment and cohort hashes. |

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/evidence-completeness-checker)
before going offline. The replay verifies each file's byte length and SHA-256
hash before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/evidence-completeness-checker'
for file in evidence.py test_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/evidence-completeness-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the complete CLI
reports and exit codes, checks the fixture and scratch fingerprints after
each case, and removes the scratch directory. The downloaded public files
remain in `checker_dir`. The checker reviews declarations without opening
artifacts or executing the declared test. Keep real artifacts and records
private.
