# Loki restart readiness and log continuity replay

Check a bounded readiness gate, then verify that a fictional Jade Station log
survives a graceful restart and a new log is queryable afterward.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, `ip`, and a trusted local Loki
executable. The replay was verified with
[Loki 3.7.11](https://github.com/grafana/loki/releases/tag/v3.7.11).
Verify release checksums before extracting a downloaded binary.

From the Blueprint root:

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/loki-restart-readiness/replay.py --loki "$1"
' sh /path/to/loki
```

| Case | Expected result |
| --- | --- |
| Warm-up succeeds | Scripted readiness changes from `503` to `200` before the deadline. The gate allows one simulated push. |
| Warm-up times out | Scripted readiness stays at `503` through the deadline. The gate allows zero pushes. |
| Logs survive restart | A disposable Loki stores one marker. After a graceful stop and restart with the same scratch storage, the replay queries that marker, pushes a second marker, and reads both exact lines. |

## How it works

The [seed](seed.json) fixes the readiness responses, log lines, and expected
outcomes. The two scripted cases use a fake clock and the same readiness gate
as the real restart. Loki listens on loopback and uses local scratch storage
with its write-ahead log enabled. Once each process is ready, the real case verifies the expected log lines
through the [Loki HTTP API](https://grafana.com/docs/loki/latest/reference/loki-http-api/).

The runner stops both disposable processes and removes the scratch directory.
It prints the case outcomes and counts. The replay uses only fictional log
lines, a temporary configuration, and an isolated loopback network.
