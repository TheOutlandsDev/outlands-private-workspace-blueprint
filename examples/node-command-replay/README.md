# Node Command replay

Run a Grafana dashboard for fictional CPU, memory, and filesystem readings.
Each case is a separate Prometheus scrape target using a loopback fixture.

[![Branded Node Command Low disk view showing green CPU and memory readings and 8% filesystem free space in red](../../assets/node-command-low-disk-branded.jpg)](../../assets/node-command-low-disk-branded.jpg)

*The fictional Low disk case captured in Chromium with Grafana's original value colors.*

## Run offline

Use Linux, Python 3.10 or later, standalone Prometheus and Grafana OSS
distributions, and `unshare` with network and user namespace support. Use
previously downloaded and checksum-verified releases. The replay was verified
with [Prometheus 3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0)
and [Grafana OSS 13.2.4](https://grafana.com/grafana/download/13.2.4?edition=oss&platform=linux).
Pass the Prometheus
executable and the Grafana directory containing `bin/grafana` and
`conf/defaults.ini`.

From the Blueprint root:

~~~sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/node-command-replay/replay.py \
    --prometheus "$1" --grafana-dir "$2"
' node-command /path/to/prometheus /path/to/grafana
~~~

For browser verification, add `--browser` after the Grafana directory
argument inside the quoted command. Use Node.js with Playwright Core and
its Chromium browser already available locally.

| Case | CPU busy | Available memory | Filesystem free space |
| --- | ---: | ---: | ---: |
| Within bounds | 35% | 42% | 24% |
| Low disk | 35% | 42% | 8%, flagged as low headroom |
| Missing memory | 0% | No data | 24% |

## How it works

The runner provisions the [dashboard](dashboard.json) and verifies its saved
instant queries through the Grafana datasource API. The browser check opens
the native dashboard for each case, verifies all three panels, and checks
that only the filesystem value changes color in the low-disk case.
A measured CPU zero is visible even when the memory series is absent.
The 10% filesystem threshold belongs to this fictional fixture.

The [seed](seed.json) contains all input values. Prometheus storage, Grafana
state and credentials, and fixture endpoints are disposable. The replay
checks that the listeners close and its scratch directory is removed.
