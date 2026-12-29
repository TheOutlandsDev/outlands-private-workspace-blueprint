# Game Server Operations readiness and recovery

A running process can load an older save. This replay checks liveness and the
actual save identity through a disposable loopback HTTP fixture.

[![OUTLANDS Game Server Operations evidence showing fictional checkpoint 37 recovered to 42](../../assets/game-server-checkpoint-37-to-42-branded.jpg)](../../assets/game-server-checkpoint-37-to-42-branded.jpg)

*Checkpoint 37 returned HTTP 200 for liveness and HTTP 503 for readiness. After
restoring checkpoint 42 and restarting the disposable service, readiness
returned HTTP 200 and the restored save matched the expected snapshot bytes.*

| Seeded case | Expected response |
| --- | --- |
| Expected save | Liveness and readiness return HTTP 200. The service reports checkpoint 42 and the expected save digest. |
| Older save | Liveness returns HTTP 200. Readiness returns HTTP 503 and reports checkpoint 37 against the expected 42. |
| Recovered save | The old save is held, the listener stops, and the replay restores and verifies the snapshot bytes. A fresh service process reports checkpoint 42 and returns HTTP 200 for readiness. |

## Run offline on Linux

Use Python 3.10 or newer, `unshare`, and `ip`. From the Blueprint root:

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec python3 -I -B examples/game-server-recovery/replay.py
'
```

The replay compares frozen responses using the
[Python service readiness helpers](../python-service-readiness/README.md).
The fixture loads its save at startup and checks the world, checkpoint, and
SHA-256 digest. Restoration stages a verified copy and replaces the disposable
active save while the service is stopped. The replay checks the snapshot and
the restored bytes again after restart. Each listener is verified closed and
the scratch directory is removed before a pass is reported.

The fictional HTTP service and saves demonstrate operator checks. They
exercise no game protocol, live server, player data, or production save.
