# Retrieval Evaluation Calculator replay

Run the public calculator at `k=3` against invented rankings and binary
relevance judgments. Check the exact per-query and aggregate reports.

| Case | Expected result |
| --- | --- |
| Short ranking | Two results are returned, with one hit at rank 2 and two documents judged relevant. Precision is 1/3, recall is 1/2, and reciprocal rank is 1/2. |
| Empty ranking | A relevance judgment is present and no results are returned. All three scores are 0/1. |
| Stale reference below the cutoff | A hit appears at rank 1, but rank 4 references an older revision. The calculator returns `REFERENCE_REVISION_MISMATCH` and withholds per-query and aggregate scores, even for a separate valid query in the same request. |

The calculator scores supplied rankings. The replay performs no search or
model evaluation.

## Prepare the public calculator

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download the six
files before going offline. The replay checks their SHA-256 pins before copying
the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/retrieval-evaluation-calculator)

```sh
calculator_dir="$(mktemp -d)"
calculator_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/retrieval-evaluation-calculator'
for file in retrieval.py knowledge_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$calculator_dir/$file" "$calculator_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `retrieval_python` to the Python executable and use `calculator_dir` from
the download step. Use absolute paths for both.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/retrieval-evaluation-replay/replay.py --calculator-dir "$2"
' sh "$retrieval_python" "$calculator_dir"
```

Expect `result: PASS`. The stale-reference case returns exit 1 from the
calculator. The replay checks input and runtime fingerprints after each case
and removes scratch before printing. The downloaded public files remain in
`calculator_dir` for reuse. Keep real queries, documents, rankings, judgments,
and reports in their private workspace.
