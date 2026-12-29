# Fleet Inventory replay

Inspect a fictional fleet and the Blueprint's fictional Git project coverage
in a read-only HTML or JSON view. The example reads its checked-in seed and
uses no live inventory, credentials, containers, or external services.

![OUTLANDS Fleet Inventory showing healthy, stale, and unavailable fictional services and three Git coverage results](../../assets/fleet-inventory-branded.jpg)

*Branded capture of the read-only Willow Paperworks fixture. The service table
shows which health evidence belongs to the selected project. The Git table
keeps a recorded zero distinct from unavailable coverage.*

## Run the offline verification

Use Linux, Python 3.10 or later, `unshare` with user and network namespaces,
and `ip`. From the Blueprint root, run the replay on an isolated loopback interface.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/fleet-inventory-replay/replay.py
'
```

| Service | Registry presence | Health evidence |
| --- | --- | --- |
| `folder-index` | Running | Healthy, observed 15 seconds before the fixture clock |
| `print-spool` | Running | Stale, observed 180 seconds before the fixture clock |
| `archive-reader` | Unknown in a partial capture | Unavailable |

The [seed](seed.json) gives the neighboring project a fresh observation for
`archive-reader`. Removing the neighboring rows leaves the result unchanged.
A control moves the same observations into the selected project, where the
service becomes healthy. The threshold is 60 seconds.

The program verifies the exact JSON projection and HTML response, rejects a
write request, and checks that the listener closes after the replay.

## View the example

To open the fictional page in your browser, run the server on the host and
open its printed loopback URL. Press Ctrl+C to close it.

```sh
python3 -I -B examples/fleet-inventory-replay/replay.py --serve
```

The fleet uses the existing
[registry reconciliation](../service-registry-reconciliation/README.md)
to determine presence. Health comes from separately timestamped fictional
evidence. The separate [Git coverage fixture](../git-manager-coverage/README.md)
renders Cedar at 12 files, Juniper at 0, and Willow as unavailable. The Git table uses its own project evidence.
