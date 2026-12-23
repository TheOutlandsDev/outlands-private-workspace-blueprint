# Inference Receipt Reconciler replay

Check whether recorded attempts and a final result agree with a pinned fallback
plan for a fictional HVAC classifier. The replay uses declared receipts and
hashes. It makes no provider calls, loads no model, and reads no prompts,
payloads, or output bytes.

| Seeded case | Expected CLI result |
| --- | --- |
| Fallback succeeds | Exit 0 and `PASS`. The primary attempt records a timeout, the allowed reserve attempt succeeds, and the final result matches its output hash. |
| Fallback receipt missing | Exit 1 and `REVIEW_REQUIRED`. The checker reports `FALLBACK_RECEIPT_MISSING` and `TERMINAL_OUTCOME_UNKNOWN`. The last recorded attempt is the primary. |
| Final output hash differs | Exit 1 and `REVIEW_REQUIRED` with `RESULT_OUTPUT_PIN_MISMATCH`. The checker retains the successful reserve receipt and the output hash it declares. |

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the
[pinned public checker and its MIT license and origins notice](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/inference-receipt-reconciler)
before going offline. The replay verifies each file's length and SHA-256 hash
before it runs the checker.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/inference-receipt-reconciler'
for file in receipts.py routing_core.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay commands. The fresh Linux
network namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/inference-receipt-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It compares the full CLI reports and
exit codes, verifies the fixture and scratch fingerprints after each case, and
removes the scratch directory. The downloaded public files remain in
`checker_dir`. A consistent receipt leaves the occurrence of inference and the
output content unverified. Keep real receipts and production logs private.
