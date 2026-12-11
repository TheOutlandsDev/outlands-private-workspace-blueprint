# Private entry route recovery replay

Recover a stopped fictional route while its backend stays running. The replay
starts a loopback service for the fictional backend, applies a one-start guard,
and checks the response from a separate loopback route when recovery is allowed.

From the Blueprint root, run with Python 3.10 or later.

```sh
python3 -I -B examples/private-entry-recovery/replay.py
```

Both servers use ephemeral loopback ports. To run on Linux with no external
network interface, use `unshare` and `ip` to bring up only loopback in a new
network namespace.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/private-entry-recovery/replay.py
'
```

| Seeded case | Expected result |
| --- | --- |
| Stopped route, verified backend | Start once, receive HTTP 200 with the expected fixture identity through the route, and confirm the receipt. |
| Wrong backend identity | Receive HTTP 200 from the backend with the wrong service ID, hold the attempt, and make zero start calls. |
| Uncertain prior start | Hold the attempt, preserve the existing pending receipt byte for byte, and make zero additional start calls. |

## How it works

The [seed](seed.json) supplies the complete expected backend response and
the expected results. The guard checks the backend before requesting a start.
It creates a pending receipt exclusively before calling the start function.
A failed start or an unverified route leaves the pending receipt in place.
After the route returns the expected response, the guard replaces that receipt
with a confirmed one.

The replay prints counts and decisions and removes its temporary files. It
exercises recovery decisions and HTTP responses within the loopback lab. See
the [private entry guide](../../modules/access/private-entry/README.md) for
device, TLS, and application access checks.
