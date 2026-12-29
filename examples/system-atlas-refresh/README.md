# System Atlas snapshot refresh replay

Replay a fictional collector refreshing the published inventory snapshot for
Paper Finch. The snapshot combines a scoped runtime capture and dependency
records. A generation is the order in which the fixture collected its
evidence. It does not depend on when a capture arrived.

[![Branded System Atlas evidence showing generation 42 stayed published after a partial refresh and a late capture](../../assets/system-atlas-generation-42-branded.jpg)](../../assets/system-atlas-generation-42-branded.jpg)

*The fictional Paper Finch refresh decisions and the published generation 42 hash.*

| Seeded case | Expected reader result |
| --- | --- |
| Complete refresh | Generation 42 replaces generation 40 with the expected services and dependency order. A reader with the old file already open still reads generation 40. |
| Partial refresh | Generation 43 is missing the dependency source. The refresh reports the missing source and leaves generation 42 byte-for-byte unchanged. |
| Late capture | Complete generation 41 arrives after generation 42. It is held, and generation 42 stays byte-for-byte unchanged. |

## Run offline on Linux

Use Python 3.10 or newer, `unshare`, and `ip`. From the Blueprint root:

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set lo up
  test "$(ip -o link show | wc -l)" -eq 1
  ip -o link show dev lo >/dev/null
  test -z "$(ip -4 route show)"
  test -z "$(ip -6 route show)"
  exec python3 -I -B examples/system-atlas-refresh/replay.py
'
```

The replay reuses [registry reconciliation](../service-registry-reconciliation/README.md)
and [dependency ordering](../service-dependency-planner/README.md). A complete
runtime capture can still report a registered service absent. Missing collector
input is a separate reason to hold the refresh.

The refresh serializes writers while checking the current generation and
renaming the staged JSON on the same filesystem. Readers open one complete
file. Both held cases compare the actual bytes against the previously
published snapshot. The disposable directory and its contents are removed
before a pass is reported.

The seed represents fictional inventory only. The replay takes no live input,
starts no services, and publishes no file outside its temporary directory.
