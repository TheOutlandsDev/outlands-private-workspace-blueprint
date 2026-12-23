# Training Selection Contract Checker replay

Check a fictional training selection against declared approvals, exclusions,
and a label policy. The cohort contains one training record and one unselected
test record. Content hashes come from the invented strings
`fictional-airflow-sample-a` and `fictional-airflow-sample-d`. Approval and
selection links pin the complete record declaration, including its revision.

| Case | Expected CLI result |
| --- | --- |
| Approved training record | Exit 0 and `PASS`. The selected record is eligible for manual export review. The selected-records hash covers only the training record. |
| Approved but excluded | Exit 1 and `REVIEW_REQUIRED` with `RECORD_EXCLUDED`. The assessment reports zero eligible records and withholds the selected-records hash. |
| Stale approval | Exit 1 and `REVIEW_REQUIRED` with `RECORD_SNAPSHOT_MISMATCH` on the approval. The record and selection point to revision 2. The approval still pins revision 1. The assessment and all declaration hashes are withheld. |

The checker compares supplied declarations for manual review. It performs no
export or training. Keep real records, labels, approvals, and reports private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the checker
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public checker and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/training-selection-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/training-selection-checker'
for file in selection.py dataset_common.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `checker_dir` from the download step. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/training-selection-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the replay. It checks the complete reports, compares
fixture and scratch fingerprints after each case, and removes the scratch
directory. The downloaded public files remain in `checker_dir` for reuse.
