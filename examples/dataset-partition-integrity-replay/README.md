# Dataset Partition Integrity Checker replay

Check train, validation, and test declarations for four fictional HVAC
records. The declared content hashes come from the invented strings
`fictional-airflow-sample-a` through `fictional-airflow-sample-d`. The checker
only reads the supplied JSON declarations.

| Case | Expected CLI result |
| --- | --- |
| Clean split | Exit 0 and `PASS`. Partition counts are 2 train, 1 validation, and 1 test. Two training records share one equipment group within train. |
| Cross-partition equipment group | Exit 1 and `REVIEW_REQUIRED` with `GROUP_CROSSES_PARTITIONS`. Distinct declared hashes share an equipment group across train and test. |
| Repeated hash and conflicting labels | Exit 1 and `REVIEW_REQUIRED` with `CONTENT_REPEATED` and `CONTENT_LABEL_CONFLICT`. Two training records share a declared hash and carry different labels. |

Both review cases retain their full assessment and declaration hashes. A pass
checks the supplied declarations. Keep real datasets, hashes, labels, and
equipment identifiers private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the checker
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public checker and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/dataset-partition-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/dataset-partition-checker'
for file in partitions.py dataset_common.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `checker_dir` from the download step. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/dataset-partition-integrity-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the replay. It checks the complete reports, compares
fixture and scratch fingerprints after each case, and removes the scratch
directory. The downloaded public files remain in `checker_dir` for reuse.
