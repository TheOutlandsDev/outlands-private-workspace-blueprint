# Source Inventory and Diff replay

Run the released Source Inventory and Source Inventory Diff tools on a
disposable fictional directory. The inventory tool captures selected paths,
sizes and hashes. The diff tool compares the saved reports.

| Seeded case | Expected result |
| --- | --- |
| Exact inventory | Three fictional paths appear with their pinned sizes and SHA-256 hashes. |
| Scope | One explicitly excluded folder and one link to a fictional sibling outside the selected root are counted as skips. The selected CSV rows match the first capture. |
| Same-size edit | `docs/bench.txt` has a different hash and keeps its 22-byte size and modification time. The other two records and the original report bytes stay unchanged. |

## Prepare the public release assets

Use Linux, Python 3.12 through 3.15, `unshare`, and `ip`. Download
`source-inventory-0.1.0.zip` and `source-inventory-diff-0.1.0.zip` before
going offline. Keep both archives outside the checkout. The replay verifies
their published SHA-256 digests and copies only the runtime scripts and
licenses into its temporary directory.

[Source Inventory 0.1.0](https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/source-inventory-v0.1.0) ·
[Source Inventory Diff 0.1.0](https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/source-inventory-diff-v0.1.0)

## Run offline from the Blueprint root

Set `inventory_zip` and `diff_zip` to the downloaded files and
`inventory_python` to your Python executable.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/source-inventory-diff-replay/replay.py \
    --inventory-zip "$2" --diff-zip "$3"
' sh "$inventory_python" "$inventory_zip" "$diff_zip"
```

Expect `result: PASS` and `scratch_removed: true`. The scope case uses a
link target larger than the configured inventory file limit and confirms
the link is skipped. A diff exit status of 1 is expected for the single
content change. Both tools run through their public CLI entry points.

The replay scans only generated files, executes no inventoried source, and
removes its generated trees and reports. The two downloaded release ZIPs
remain available for another run. Keep inventories from real directories
private. Even relative paths, sizes, timestamps, and hashes can identify
the source material.
