# Evaluation Slice Coverage Checker replay

Check whether a fictional evaluation cohort covers its declared groups before
reviewing model scores. Four invented HVAC bench cases are assigned to the
return-air and supply-air slices. Both slices require two unique cases and
the overall policy requires all four cases.

| Case | Expected CLI result |
| --- | --- |
| Full coverage with overlap | Exit 0 and `PASS`. Five unique memberships cover four cases. Return-air has two cases, supply-air has three, and bench C counts once toward overall coverage. |
| Short coverage with a repeated membership | Exit 1 and `REVIEW_REQUIRED`. Coverage stays at `3/4`, bench D remains unassigned, and return-air stays at one unique case. The repeated membership is reported. |
| Unknown case | Exit 1 and `REVIEW_REQUIRED` with `CASE_UNKNOWN`. Coverage and the cohort, taxonomy, and policy hashes are withheld. |

The checker uses declared memberships and labels. A pass means eligibility for
manual comparison review. Keep actual cohort identifiers, labels, memberships,
and reports private.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the checker
and its MIT license and origins notice before going offline. The replay checks
their byte lengths and SHA-256 hashes against the pinned source.
[Pinned public checker and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/evaluation-slice-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/evaluation-slice-checker'
for file in slices.py dataset_common.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `checker_dir` from the download step. The fresh Linux network namespace
needs only its loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/evaluation-slice-coverage-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` for the replay. It checks all three CLI reports,
including both expected review outcomes, compares fixture and scratch
fingerprints after every case, then removes the scratch directory. The
downloaded public files remain in `checker_dir` for reuse.
