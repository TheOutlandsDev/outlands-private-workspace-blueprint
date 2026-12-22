# Document Intake Checker replay

Preview a selected DOCX table with the published Document Intake Checker and
an invented mapping. The replay generates all three DOCX files from the seed.

| Case | Expected result |
| --- | --- |
| Identical duplicate | Two accepted records and one duplicate. The repeated record retains both source row numbers. Ready for explicit review. |
| Conflicts and invalid value | Two rows withheld for a conflicting identity, one invalid integer rejected, and zero accepted records. Review required. |
| Mixed validity | One valid record appears in the preview and one invalid integer is rejected. The entire batch still requires review. |

## Run offline from the Blueprint root

Use Linux, Python 3.12 or 3.13, `unshare`, and `ip`. Download
`document-intake-checker-0.1.0.zip` before going offline. The replay checks
the released archive's SHA-256 and copies the six runtime files and their
license notices into scratch. [Document Intake Checker 0.1.0](https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/document-intake-checker-v0.1.0)

Set `intake_python` to the Python executable and `intake_zip` to the downloaded
archive. Use absolute paths for both.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec "$1" -I -B examples/document-intake-replay/replay.py --checker-zip "$2"
' sh "$intake_python" "$intake_zip"
```

Expect `result: PASS` for the replay. The two held batches return exit 1 from
the checker and are expected cases. The replay verifies exact typed records,
source rows, diagnostics, row counts, input hashes, and the review gate. It checks
the DOCX inputs, mapping, and runtime after each preview. Only fixed statuses
and counts are printed after the scratch directory has been removed.

Readiness means a fictional batch can proceed to explicit review. The example
performs a preview only. Real DOCX files, mappings, accepted values, provenance,
and intake reports belong in a private workspace.
