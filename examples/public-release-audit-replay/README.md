# Public Release Audit replay

Screen an explicitly selected fictional duct-pressure export. The replay
keeps its reports and manifests in an external scratch directory and feeds
the auditor only the files in the example.

| Seeded case | Expected result |
| --- | --- |
| Clean fictional export | Manifest creation and comparison each return exit 0 and `NO_PATTERN_FINDINGS`. The manifest records the two selected files, their sizes, and SHA-256 hashes. |
| Fictional private marker | The scan returns exit 1 and `REVIEW_REQUIRED` with one `PRIVATE_LITERAL` finding. The report omits the marker text. A separate manifest request exits 2 and writes no manifest. |
| Changed export | A separate copy starts with one harmless byte changed. Comparison returns exit 1 and `MANIFEST_MISMATCH` with zero pattern findings. |

A pattern scan covers the selected files and configured rules. Review
privacy, rights, and Git history separately before publishing a real export.
Keep actual exports, marker lists, reports, and manifests private.

## Prepare the public auditor

Use Linux with Python 3.12–3.15, `curl`, and `unshare`. Download the
[pinned MIT Public Release Audit 0.1.0 source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/ce85a1100a266985068341842440a96a5e65109e/tools/public-release-audit)
before going offline. The replay checks the byte length and SHA-256 hash of
every runtime and notice file before use.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/ce85a1100a266985068341842440a96a5e65109e/tools/public-release-audit'
for file in release_audit.py audit_windows.py LICENSE THIRD-PARTY-NOTICES.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/public-release-audit-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It checks exact summaries and
outputs, fingerprints the staged inputs and fixtures before and after each
audit call, and removes the scratch workspace. Downloaded tool files stay
in `checker_dir`.
