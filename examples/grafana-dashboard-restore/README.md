# Grafana dashboard backup and restore

Restore a saved dashboard and run its panel query in a fresh Grafana instance.
The replay creates a fictional dashboard and Prometheus-compatible datasource,
then checks three SQLite snapshots.

## Run the seeded cases

Use Linux, Python 3.10 or later, `ip`, `unshare`, and a trusted standalone
Grafana OSS distribution. The replay was tested with
[Grafana OSS 13.2.4](https://grafana.com/grafana/download/13.2.4?edition=oss&platform=linux).
Verify the upstream archive checksum, then unpack it separately. Use the
directory containing `bin/grafana` and `conf/defaults.ini` as the argument.

From the Blueprint root, start the replay in a new network namespace.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/grafana-dashboard-restore/replay.py --grafana-dir "$1"
' sh /path/to/unpacked-grafana
```

| Case | Expected result |
| --- | --- |
| Complete restore | Grafana is healthy, the original dashboard and datasource UIDs resolve, and the saved panel query returns the fixture value of 17. |
| Stale snapshot | Grafana is healthy and the dashboard API returns 404 for the expected UID. The snapshot predates the dashboard. |
| Missing datasource | Grafana is healthy and the dashboard is readable. The saved datasource UID is missing and its panel query fails. |

## How it works

The [seed](seed.json) defines the dashboard, datasource, expected sample, and
outcomes. The replay saves data through Grafana's HTTP API, stops the source
instance before each SQLite copy, and verifies the copied bytes and SQLite
integrity. Each snapshot starts in a fresh temporary workspace. The replay reads
the saved dashboard through Grafana and submits the restored panel target to
Grafana's datasource query API.

Grafana and the metric fixture bind to loopback and use temporary state and
random lab credentials. The replay requires loopback as the only network
interface. The local metric fixture answers one synthetic Prometheus query.
Recovery evidence consists of Grafana health, the saved dashboard and datasource
UIDs, and the returned panel value. Temporary snapshots and logs are removed
after the replay.

See [Grafana's backup guide](https://grafana.com/docs/grafana/latest/administration/back-up-grafana/)
for the SQLite shutdown procedure and the additional configuration and plugin
files a real deployment may require.
