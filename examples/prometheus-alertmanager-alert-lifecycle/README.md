# Prometheus to Alertmanager alert lifecycle replay

Drive a fictional Bramble Works gauge through a real Prometheus rule and
Alertmanager route, then verify firing and resolved notifications at a loopback
webhook.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, `ip`, and trusted local copies of
[Prometheus 3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0)
and [Alertmanager 0.33.1](https://github.com/prometheus/alertmanager/releases/tag/v0.33.1).
Verify release checksums before extracting downloaded binaries.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/prometheus-alertmanager-alert-lifecycle/replay.py \
    --prometheus "$1" --alertmanager "$2"
' sh /path/to/prometheus /path/to/alertmanager
```

| Stage | Expected result |
| --- | --- |
| Healthy | Prometheus successfully scrapes `17`. The rule is inactive, and the webhook receives zero messages during the observation window. |
| Firing | Prometheus scrapes `41`, above `30`. The rule fires, and the webhook receives one firing notification with the expected labels. |
| Resolved | Prometheus scrapes `23` and the rule returns to inactive. The webhook receives one resolved notification with the same alert fingerprint. |

## How it works

The [seed](seed.json) sets the gauge values and expected observations. The replay
drives a local exporter and waits for both a successful scrape and the expected
[Prometheus rule state](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/).
Alertmanager sends the actual firing and resolved notifications through a
[webhook](https://prometheus.io/docs/alerting/latest/configuration/#webhook_config).
The replay checks their state, labels and fingerprint, and checks a final
quiet window for extra messages.

The four listeners bind to loopback. Both services use temporary files and state,
and Alertmanager's clustering is disabled. The replay uses only fictional metrics
and the in-memory receiver. It prints case results and counts.
