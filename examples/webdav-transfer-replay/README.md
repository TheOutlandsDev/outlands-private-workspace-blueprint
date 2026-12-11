# WebDAV verified transfer replay

Upload the fictional Juniper Parcel to a staging path, read it back over
WebDAV, and verify its SHA-256 before moving it into place. Protect an
existing destination with the `Overwrite: F` header.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, `ip`, and a trusted local rclone
executable. This replay was verified with
[rclone v1.76.1](https://github.com/rclone/rclone/releases/tag/v1.76.1).
Verify the release checksum before extracting a download.

From the Blueprint root, pass the executable path and bring up loopback
inside the new network namespace.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/webdav-transfer-replay/replay.py --rclone "$1"
' sh /path/to/rclone
```

| Case | Expected result |
| --- | --- |
| Verified transfer | The staged hash matches, WebDAV `MOVE` returns 201, the final hash matches, and the staging file is gone. |
| Read-back mismatch | The fixture uploads deliberately altered bytes. They remain at the staging path and the final file stays absent. |
| Occupied destination | WebDAV returns 412 for `MOVE` with `Overwrite: F`. The destination and the verified staging file keep their expected hashes. |

## How it works

The [seed](seed.json) supplies the three fictional payloads and digests.
The replay reserves a fresh staging directory on the disposable backend
for each transfer. The files themselves are uploaded and read back over
HTTP. The tested rclone backend accepted a repeated conditional `PUT`,
so the replay uses the fresh staging directory for upload isolation and
checks no-overwrite behavior at final `MOVE`.

The server listens only on loopback and serves a disposable directory with
empty rclone configuration. The replay stops the server and removes its
temporary storage at exit. It prints only case outcomes.

See [rclone's WebDAV server](https://rclone.org/commands/rclone_serve_webdav/)
and [RFC 4918 on MOVE overwrite behavior](https://www.rfc-editor.org/rfc/rfc4918.html#section-9.9.3).
