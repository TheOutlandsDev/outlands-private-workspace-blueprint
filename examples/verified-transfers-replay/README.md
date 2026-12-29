# Verified Transfers backup and restore replay

Back up and restore the fictional current files from the
[Release Preflight replay](../release-preflight-replay/README.md).
The three files are treated as opaque bytes in a disposable workspace.
The expected backup manifest and its SHA-256 pin are defined in this example
before the backup runs.

[![OUTLANDS Verified Transfers results showing three matching restored files and two refused restores](../../assets/verified-transfers-results-branded.jpg)](../../assets/verified-transfers-results-branded.jpg)

*All three fictional files matched the source byte for byte. The corrupt
bundle created no restore directory, and the occupied destination stayed
unchanged.*

| Seeded case | Expected result |
| --- | --- |
| Verified round trip | Backup, pinned verification, and restore exit 0. All three restored files match the source byte for byte. |
| Corrupted bundle | A separate bundle copy gets a one-byte payload change. The pinned manifest and checksum stay intact. Verify and restore both exit 2 with `TRANSFER_REFUSED_OR_FAILED`, and no restore directory is created. |
| Occupied destination | A restore from the valid bundle exits 2 with `TRANSFER_REFUSED_OR_FAILED`. The seeded existing directory and file stay unchanged. |

The replay supplies `--confirm-stopped` for the disposable fixture directory.
That flag records an operator assertion. The example uses only fictional state.
Keep actual backup sources, bundles, manifests, and restore results private.

## Prepare the public tool

Use Linux with Python 3.12–3.15, `curl`, and `unshare`. Download the
[pinned MIT Verified Transfers 0.1.0 source](https://github.com/TheOutlandsDev/outlands-public-tools/tree/fed84fa4a0fca29d1a78a1428f48dd8494163864/tools/verified-transfers)
before going offline. The replay verifies the byte length and SHA-256 hash of
each runtime and notice file.

```sh
checker_dir="$(mktemp -d)"
checker_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/fed84fa4a0fca29d1a78a1428f48dd8494163864/tools/verified-transfers'
for file in transfer.py transfer_windows.py LICENSE THIRD-PARTY-NOTICES.md; do
  curl -q --fail --silent --show-error --location \
    --output "$checker_dir/$file" "$checker_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for the download and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/verified-transfers-replay/replay.py \
  --checker-dir "$checker_dir"
```

Expect `"result": "PASS"` from the replay. It verifies the source and fixture
hashes, the valid bundle and restored files, both refusal paths, and scratch
cleanup. The downloaded public tool files stay in `checker_dir`.
