# Label Mapping Contract Checker replay

Run the public checker against three fictional changes to the same taxonomy.
Each case starts with the labels `inspect` and `park`.

| Case | Expected result |
| --- | --- |
| Complete rename | Map `park` to `hold` and explicitly map `inspect` to itself. Both mappings pass as one-to-one. |
| Ambiguous split | Map `inspect` to both `inspect-now` and `inspect-later`, and keep `park`. The checker retains the full assessment and returns `RECORD_LEVEL_SPLIT_RULE_REQUIRED`. |
| Missing mapping | Include the `inspect` mapping and omit `park`. The checker returns `SOURCE_MAPPING_MISSING` and withholds the assessment. |

The replay checks the exact report, including the normalized before and after
taxonomy hashes. The checker examines declarations only. It leaves records as
they are and supplies no authorization to retire labels.

## Prepare the public checker

Use Linux with Python 3.12 or 3.13, `curl`, `unshare`, and `ip`. Download
the six files before going offline. The replay verifies each SHA-256 pin
before copying the runtime and notices into scratch.
[Pinned public source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/efabe6bee296e6165c61b84c77290a75d00a0885/tools/label-mapping-contract-checker)

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/efabe6bee296e6165c61b84c77290a75d00a0885/tools/label-mapping-contract-checker'
for file in labels.py decision_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Set `label_python` to the Python executable and use `checker_dir` from the
download step. Use absolute paths for both.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/label-mapping-replay/replay.py --checker-dir "$2"
' sh "$label_python" "$checker_dir"
```

Expect `result: PASS` for the replay. The two review-required cases return
exit 1 from the checker. The replay verifies input and runtime fingerprints
after each case and removes scratch before printing. The separately downloaded
public files remain in `checker_dir` for reuse. Keep real labels, mappings,
records, and reports in their private workspace.
