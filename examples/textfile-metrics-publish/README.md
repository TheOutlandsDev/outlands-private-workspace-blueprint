# Node Exporter textfile publishing replay

Publish one fictional gauge through the Node Exporter textfile collector.
The replay compares the scraped value and file timestamp after a successful
update, an interrupted write, and a rejected candidate.

## Run the seeded cases

Use Linux, Python 3.10 or later, `unshare`, `ip`, and a trusted native
Node Exporter binary. The replay was tested with
[Node Exporter 1.13.1](https://github.com/prometheus/node_exporter/releases/tag/v1.13.1).
Verify the release checksum before unpacking the binary.

From the Blueprint root, start the replay with only loopback in a fresh
network namespace.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/textfile-metrics-publish/replay.py --node-exporter "$1"
' sh /path/to/node_exporter
```

| Case | Expected scrape |
| --- | --- |
| Successful update | The job count changes from 7 to 0 and the timestamp advances. |
| Interrupted write | The partial temporary file remains staged. The count stays at 7 and the published bytes and timestamp are preserved. |
| Invalid candidate | The publisher rejects the malformed gauge. The count stays at 7 and the published bytes and timestamp are preserved. |

All three cases expect the collector’s scrape error signal to stay at zero. The replay prints JSON
and exits nonzero when a result differs from the [seed](seed.json).

## How it works

Each case uses a fresh temporary directory and an ephemeral loopback port.
Node Exporter runs with only the textfile collector enabled. The publisher
writes the candidate beside its destination using a `.tmp` suffix, validates
the fixture's single nonnegative integer gauge, and atomically replaces the
published `.prom` file. A staged file lacks the `.prom` suffix, so the
collector skips it even when a write is interrupted.

The printed report keeps only the fictional value, the seeded file timestamp,
and the checks. The replay stops the disposable exporter and removes the
temporary files. See the
[Node Exporter textfile collector guide](https://github.com/prometheus/node_exporter#textfile-collector)
for the collector's file discovery and exposition rules.
