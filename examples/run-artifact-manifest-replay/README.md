# Run Artifact Manifest Builder replay

Build a path-free manifest from the five fictional artifacts shared with the
[Run Provenance Checker replay](../run-provenance-replay/README.md). The manifest
records symbolic IDs, declared roles, byte counts, and SHA-256 hashes.

| Seeded case | Expected CLI result |
| --- | --- |
| Complete selection | Exit 0 and `PASS`. All five entries match the frozen manifest. The provenance checker accepts the generated manifest with the original contract and snapshot. |
| Reordered selection | Exit 0 and `PASS`. The selection and binding order are reversed. The canonical manifest bytes and manifest hash stay identical. |
| Missing artifact | Exit 2 and `BINDING_COVERAGE_INVALID` when the selected result has no file binding. The builder writes no report or manifest. |

The two recipe markers are inert text. Use only fictional artifacts and keep
real files, paths, and run records private.

## Prepare the public tools

Use Linux with Python 3.12 or 3.13, `curl`, and `unshare`. Download the pinned
[MIT builder](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/run-artifact-manifest-builder)
and [provenance checker](https://github.com/TheOutlandsDev/outlands-public-tools/tree/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools/run-provenance-checker)
before going offline. Keep the two runtime directories separate. The replay
checks every downloaded file's byte length and SHA-256 hash before use.

```sh
checker_dir="$(mktemp -d)"
source_url='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/cc7f1fca49dae44725346378219a7c0f8451d8bc/tools'
mkdir "$checker_dir/builder" "$checker_dir/provenance" || exit 1
for file in artifacts.py run_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/builder/$file" "$source_url/run-artifact-manifest-builder/$file" || exit 1
done
for file in provenance.py snapshot.py run_core.py toolkit.py native_windows.py LICENSE ORIGINS.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/provenance/$file" "$source_url/run-provenance-checker/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/run-artifact-manifest-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It verifies exact reports and exit
codes, fixture and scratch fingerprints, and scratch cleanup. The downloaded
public tools stay in `checker_dir`.
