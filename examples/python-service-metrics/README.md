# Python Service Template metrics replay

Scrape a fictional Python service and verify the counters and labels
Prometheus stores. The fixture records HTTP status and one of three fixed
route labels. Requests to `/metrics/` do not increment the request counter.

## Run offline

Use Linux, Python 3, `unshare`, `ip`, and a trusted native Prometheus executable.
From the Blueprint root:

~~~sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/python-service-metrics/replay.py --prometheus "$1"
' sh /path/to/prometheus
~~~

| Seeded case | Expected result |
| --- | --- |
| Exact counts | Prometheus stores two 200s for `/healthz` and one 404 for the `unmatched` route. |
| Route privacy | Two fictional widget IDs share the `/widgets/{id}` series. Neither ID nor the query-string canary appears in the raw endpoint or stored labels. |
| Failed scrape | Prometheus reports `up=0` after the fixture service stops. Before traffic, a successful scrape reports `up=1` with no request counters. |

The [seed](seed.json) defines the requests and expected results. A fresh
Prometheus process scrapes the disposable loopback service and the replay uses
the [Prometheus HTTP API](https://prometheus.io/docs/prometheus/latest/querying/api/)
to check series and values. The replay verifies both listeners close and
removes the temporary Prometheus configuration and storage.

This example follows the [cAdvisor scrape replay](../cadvisor-scrape-privacy/README.md)
for temporary Prometheus setup. The
[readiness replay](../python-service-readiness/README.md) exercises the separate
HTTP liveness and readiness contracts.
