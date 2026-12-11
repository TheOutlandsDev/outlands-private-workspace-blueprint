# Prometheus alert rule replay

Decide whether a fictional scheduled job is reporting a fresh timestamp, an
old timestamp, or a missing metric while scrapes still succeed. The
[rule file](rules.yml) limits both alerts to the fictional scrape job.
The [test file](replay.test.yml) supplies all inputs and expected alerts.

Use a trusted `promtool` binary on your PATH. The replay was tested with
[promtool from Prometheus 3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0).
Verify the release checksum before extracting the binary. From the
Blueprint root, run the following checks.

```sh
promtool check rules examples/prometheus-rule-replay/rules.yml
promtool test rules examples/prometheus-rule-replay/replay.test.yml
```

The tests run offline and leave Prometheus and Alertmanager services alone.
Promtool exits nonzero on a rule error or an unexpected result.

| Case | Expected result |
| --- | --- |
| Fresh zero | The pending-job gauge reads 0 and neither alert is active. |
| Stale reading | The alert is inactive at minute 10, pending at minute 12, and firing at minute 13. The missing-metric alert stays quiet. |
| Missing metric | The last-success series disappears after minute 0. The missing-metric alert is pending at minute 2 and firing at minute 3. The stale alert stays quiet. |

## How it works

A successful scrape is a prerequisite for either alert. The stale rule uses
the job's reported last-success time, which can stay fixed across successful
scrapes. With a strict 10-minute threshold and one-minute evaluations, the
rule first becomes pending at minute 11. The two-minute hold then ends at
minute 13.

The missing-metric rule matches by `job` and `instance`. It checks for a
successful scrape with no matching last-success series. The missing fixture
uses a staleness marker to make the previously reported series disappear at a
known time. The zero gauge remains valid data in the fresh case.

See [Prometheus rule unit tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
for the fixture format and [Alertmanager routing](../alertmanager-routing/README.md)
for testing delivery after a rule fires.
