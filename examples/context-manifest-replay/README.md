# Context Manifest Checker replay

Run the public checker against three fictional document dependency cases.

| Case | Expected result |
| --- | --- |
| Valid chain | The order is `cedar-base`, `cedar-rules`, `cedar-guide`. Reformatting only the input JSON changes the input hash and preserves the manifest hash. |
| Stale prerequisite | A prerequisite points to revision 1 when the selected document is revision 2. The checker returns `REFERENCE_REVISION_MISMATCH` and withholds the manifest, its hash, and the order. |
| Dependency cycle | The rules and guide depend on each other. The checker returns `DEPENDENCY_CYCLE` and withholds the whole order, including the independent base document. |

The manifest holds document IDs, selected revisions, hashes, lengths, and
resolved relationships. The replay checks the full report, including that the
checker performs no execution.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download the six
files before going offline. The replay checks their SHA-256 pins before copying
the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/context-manifest-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/93dbe66a4d94a871b39fe77a71d072417a93bb70/tools/context-manifest-checker'
for file in context_manifest.py knowledge_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `manifest_python` to the Python executable and keep `checker_dir` from the
download step. Use absolute paths.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/context-manifest-replay/replay.py --checker-dir "$2"
' sh "$manifest_python" "$checker_dir"
```

Expect `result: PASS`. The two review-required cases return exit 1 from the
checker. The replay checks input and runtime fingerprints after each invocation
and removes scratch before printing. The separately downloaded public files
remain in `checker_dir` for reuse. Keep real documents, manifests, and reports
in their private workspace.
