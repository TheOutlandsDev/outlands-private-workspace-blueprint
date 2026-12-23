# Run Provenance Checker replay

Check the artifact bytes and declared step order for a fictional duct-pressure
run. Its normalize step produces the readings used by the summarize step. The
checker reads all five artifacts as inert bytes.

| Seeded case | Expected CLI result |
| --- | --- |
| Valid lineage | Exit 0 and `PASS`. All five artifact hashes match. The producer appears before the consumer in the declared order. |
| Changed artifact | Exit 1 and `REVIEW_REQUIRED` with only `ARTIFACT_HASH_MISMATCH` for `result`. One byte changes and the artifact size and manifest stay fixed. |
| Out-of-order steps | Exit 1 and `REVIEW_REQUIRED` with only `ARTIFACT_NOT_AVAILABLE` for `summarize`. All artifact bytes match, but the consumer comes before the producer. |

The snapshot passes under the same fixed policy and as-of time in all three
cases. The checker verifies declared lineage and byte bindings. The report keeps
`execution_verified` false.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker, MIT license, and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/run-provenance-checker)
before going offline. The replay checks each file's byte length and SHA-256
hash before running the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/run-provenance-checker'
for file in provenance.py run_core.py snapshot.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/run-provenance-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares each full report and exit
code, verifies the fixture and scratch fingerprints after each case, and removes
the scratch directory. The downloaded public checker files remain in
`checker_dir`. Keep real run artifacts and declarations private.
