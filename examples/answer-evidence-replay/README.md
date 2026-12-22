# Answer Evidence Checker replay

Run the public checker against three fictional inputs and compare the exact
report. The source is `Aé🙂BC` at revision 2.

| Case | Expected result |
| --- | --- |
| Exact quote | `🙂B` matches the Unicode code-point span [2, 4). The report includes the span and quote hash. |
| Wrong quote | `🙂C` at the same span returns `QUOTE_MISMATCH` and withholds the evidence list. |
| Stale revision | A citation to revision 1 returns `REFERENCE_REVISION_MISMATCH`. The whole evidence list is withheld, even with a separate valid answer in the same request. |

The stale case uses the same document hash and quote to isolate the revision
check. The success report contains hashes and span metadata. The checker
validates citation structure, with claim support and factual truth unverified.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download the six
files before going offline. The replay verifies their SHA-256 pins before
copying the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/answer-evidence-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/answer-evidence-checker'
for file in evidence.py knowledge_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `evidence_python` to the Python executable and keep `checker_dir` from the
download step. Use absolute paths.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/answer-evidence-replay/replay.py --checker-dir "$2"
' sh "$evidence_python" "$checker_dir"
```

Expect `result: PASS`. The two review-required cases return exit 1 from the
checker. The replay checks input and runtime fingerprints after each case and
removes replay scratch before printing. The separately downloaded public files
remain in `checker_dir` for reuse. Keep real documents, answers, and retrieval
reports in their private workspace.
