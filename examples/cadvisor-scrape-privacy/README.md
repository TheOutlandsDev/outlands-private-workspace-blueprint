# cAdvisor scrape privacy replay

Scrape fictional cAdvisor-style metrics and query what Prometheus actually
stored. Two instances of the fictional binder workload keep distinct aliases
after the scrape drops raw container labels.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, `ip`, and a trusted native
Prometheus binary. This replay was verified with
[Prometheus 3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0).
Verify the published release checksum before extracting a download.

From the Blueprint root, pass the executable path and enable loopback inside
the new network namespace.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/cadvisor-scrape-privacy/replay.py --prometheus "$1"
' sh /path/to/prometheus
```

| Case | Expected result |
| --- | --- |
| Approved readings | `binder-east` and `binder-west` store 1,048,576 and 2,097,152 bytes, respectively. |
| Private labels | The stored memory series contain just the metric name, workload alias, job, and fixture instance. The planted container IDs, image labels, names, and paths disappear. |
| Unapproved samples | Prometheus sees four input samples and retains exactly two. An unapproved workload with a supplied alias and an extra CPU metric stay out of the stored series. |

## How it works

The [seed](seed.json) fixes the four exposition samples and their expected
readings. The [scrape configuration](prometheus.example.json) keeps one metric,
discards incoming workload aliases, maps exact fixture identities to two
approved aliases, and keeps a fixed label set. Distinct aliases preserve the
identity of both series after relabeling.

The test runs Prometheus with temporary storage and a loopback-only endpoint.
It waits for a successful scrape, then checks the values, stored series, and
scrape counters through the Prometheus API. Automatically generated scrape
telemetry such as `up` supports the assertions and has its own label set.
The test stops the disposable processes and removes their temporary files.
The endpoint serves only invented cAdvisor-style samples and needs no Docker
socket or host mounts.

See [cAdvisor's metric reference](https://github.com/google/cadvisor/blob/master/docs/storage/prometheus.md)
and [Prometheus metric relabeling](https://prometheus.io/docs/prometheus/latest/configuration/configuration/#metric_relabel_configs).
