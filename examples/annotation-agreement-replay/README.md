# Annotation Agreement Reporter replay

Compare label agreement and review coverage for three fictional HVAC bench
items and two invented reviewers. Pairwise agreement uses only items that both
reviewers reviewed. Review coverage counts every expected item and reviewer
slot.

| Case | Expected CLI result |
| --- | --- |
| Complete agreement | Exit 0 and `PASS`. All six review slots are filled, and the two reviewers agree on all three items. |
| Missing review and disagreement | Exit 1 and `REVIEW_REQUIRED` with `REVIEWS_MISSING` and `LABEL_DISAGREEMENTS`. Five of six slots are filled. The reviewers agree on one of two jointly reviewed items, so pairwise agreement is `1/2`. |
| Stale review | Exit 1 and `REVIEW_REQUIRED` with `ITEM_REVISION_MISMATCH`. A review points to revision 1 of bench C while the selected item is revision 2. The assessment and its item and taxonomy hashes are withheld. |

Agreement describes the supplied labels. Keep real reviewer identities,
annotations, and reports private.

## Prepare the public reporter

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the reporter
and its MIT license and origins notice before going offline. The replay checks
file lengths and SHA-256 hashes against the pinned source.
[Pinned public reporter and notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/annotation-agreement-reporter)

```sh
reporter_dir="$(mktemp -d)"
reporter_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/annotation-agreement-reporter'
for file in agreement.py dataset_common.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$reporter_dir/$file" "$reporter_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `reporter_dir` from the download step. The fresh Linux network namespace
has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/annotation-agreement-replay/replay.py \
  --reporter-dir "$reporter_dir"
```

Expect `"result": "PASS"` for the replay. It checks all three CLI reports and
compares fixture and scratch fingerprints after every case. It removes the
scratch directory and leaves the downloaded public files in `reporter_dir`.
