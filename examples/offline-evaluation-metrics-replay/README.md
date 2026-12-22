# Offline Evaluation Metrics Calculator replay

Run the public calculator on three fictional confusion matrices. Rows are
expected classes and columns are predicted classes. The replay checks exact
integer ratios for accuracy and each class's precision, recall, and F1.

| Case | Expected CLI result |
| --- | --- |
| Complete counts | Exit 0 and `METRICS_COMPUTED`. Accuracy is `17/20`. Precision, recall, and F1 are `8/9`, `8/10`, and `16/19` for class A and `9/11`, `9/10`, and `18/21` for class B. |
| Unpredicted class | Exit 1 and `REVIEW_REQUIRED`. Class B has undefined precision and retains defined recall and F1 of `0/1`. Accuracy is `2/3`. |
| Empty evaluation | Exit 2 and `TOTAL_COUNT_INVALID`. The report contains no scores. |

## Prepare the public calculator

Use Linux with Python 3.12+, `curl`, and `unshare`. Download these three files
before going offline. The replay checks their byte lengths and SHA-256 hashes
against the pinned public release source.
[Calculator v0.1.0 source and MIT notices](https://github.com/TheOutlandsDev/outlands-public-tools/tree/42d78431e2a9a3383d2b61b334e85b95b754cd8f/tools/evaluation-metrics-calculator)

```sh
calculator_dir="$(mktemp -d)"
calculator_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/42d78431e2a9a3383d2b61b334e85b95b754cd8f/tools/evaluation-metrics-calculator'
for file in evaluation_metrics.py LICENSE THIRD-PARTY-NOTICES.md; do
  curl -q --fail --silent --show-error --location \
    --output "$calculator_dir/$file" "$calculator_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the `calculator_dir` from the download step. The fresh namespace has only
loopback and needs no service or external network interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/offline-evaluation-metrics-replay/replay.py \
  --calculator-dir "$calculator_dir"
```

Expect `"result": "PASS"`. The runner checks the full CLI report for each case,
verifies all three fixture hashes and the scratch tree after every case, and
removes scratch before printing the result. The downloaded public files remain
available in `calculator_dir` for reuse.

The calculator works from declared counts alone. It performs no inference or
model approval. Keep real labels, predictions, counts, and reports private.
