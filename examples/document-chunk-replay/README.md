# Document Chunk Planner replay

Run the public planner against three fictional inputs and check its exact report.
The replay verifies character windows, byte lengths, source and chunk hashes, and
the decision to withhold a plan when one source changes.

| Case | Expected result |
| --- | --- |
| Exact overlap | Width 5 and overlap 2 produce [0, 5), [3, 8), and [6, 11) for an 11-character source. |
| Unicode offsets | For `Aé🙂BC`, [0, 3) and [2, 5) each span three code points. Their UTF-8 lengths are 7 and 6 bytes. |
| Changed source | The second row's text fails its recorded hash. The first row is accepted for accounting, and the whole plan is withheld. |

The seed lists each expected window as `[start, end, utf8_bytes]`. Starts
are zero-based and ends are exclusive.

## Prepare the public planner

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download the six
files before going offline. The replay checks their SHA-256 pins before copying
the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/document-chunk-planner)

```sh
planner_dir="$(mktemp -d)"
planner_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/document-chunk-planner'
for file in chunks.py knowledge_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$planner_dir/$file" "$planner_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `chunk_python` to the Python executable and keep `planner_dir` from the
download step. Use absolute paths.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/document-chunk-replay/replay.py --planner-dir "$2"
' sh "$chunk_python" "$planner_dir"
```

Expect `result: PASS`. The changed-source case returns exit 1 from the planner
with `DOCUMENT_PIN_MISMATCH` and null chunks and count. The replay verifies
input and runtime fingerprints after each case and removes its scratch
directory before printing results. The separately downloaded planner files
remain in `planner_dir` for reuse.

The replay plans windows for invented text. Keep real documents, source hashes,
and retrieval reports in their private workspace.
