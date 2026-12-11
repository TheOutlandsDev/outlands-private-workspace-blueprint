# Alloy and Loki log privacy replay

Send a fictional batch through Alloy and query the entries stored by Loki.
Alloy projects approved event and outcome pairs into fixed JSON lines and
assigns one fixed stream label.

## Run the seeded cases

Use Linux, Python 3.10 or later, `unshare`, `ip`, and trusted native Alloy and
Loki binaries. The replay was tested with
[Alloy 1.22.1](https://github.com/grafana/alloy/releases/tag/v1.22.1) and
[Loki 3.7.11](https://github.com/grafana/loki/releases/tag/v3.7.11).
Verify the release checksums before extracting the binaries.

From the Blueprint root, run the replay in a fresh network namespace.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/alloy-loki-log-privacy/replay.py --alloy "$1" --loki "$2"
' sh /path/to/alloy /path/to/loki
```

| Case | Expected Loki result |
| --- | --- |
| Valid event | Store the approved completion event with the exact projected fields and stream label. |
| Private fields | Store the retry event. The fake token, note, and supplied labels stay out of the stored result. |
| Malformed event | Store zero malformed records. A known-good event from the same batch still arrives. |

## How it works

The [seed](seed.json) defines the input batch, planted markers, and exact
expected Loki response fields. The [Alloy template](pipeline.alloy.example)
drops malformed input, constructs a fixed line for each approved event
and outcome pair, and keeps only the fixed `service_name` label. The
replay substitutes scratch ports into that template and the
[Loki configuration](loki.example.json). Loki's automatic level discovery and
structured metadata are disabled in this fixture.

All listeners use loopback and both processes use temporary directories.
The replay queries Loki, compares every returned line and all stream labels,
checks for unexpected returned metadata, and emits case counts. It stops the
disposable processes and removes the temporary files. The checks cover the
seeded input shape and approved event pairs.

See [Alloy log processing](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.process/)
and the [Loki HTTP API](https://grafana.com/docs/loki/latest/reference/loki-http-api/)
for the upstream pipeline and query interfaces.
