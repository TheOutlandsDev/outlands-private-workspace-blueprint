# Grafana dashboard provisioning and rollback replay

Provision a fictional Quartz Pier dashboard and validate its saved panel
through Grafana. Reject a revision whose query returns the wrong value
and restore the exact last verified dashboard file.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, `ip`, and a trusted standalone
Grafana OSS distribution. This example was verified with
[Grafana OSS 13.2.4](https://grafana.com/grafana/download/13.2.4?edition=oss&platform=linux).
Verify the release checksum before extracting the archive. Use the
directory containing `bin/grafana` and `conf/defaults.ini`.

From the Blueprint root:

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/grafana-dashboard-provisioning-rollback/replay.py --grafana-dir "$1"
' sh /path/to/unpacked-grafana
```

| Case | Expected result |
| --- | --- |
| Baseline | The dashboard is provisioned with the seeded UID and its panel returns `17`. |
| Verified update | The same UID resolves to the new revision and its saved panel returns `23`. |
| Rollback | The candidate is provisioned and returns `41`, failing the expected value of `23`. Restore the last verified file and SHA-256, then verify that Grafana serves its revision and the panel returns `23` again. |

## How it works

The [seed](seed.json) defines the fictional UID, panel queries, samples, and
expected results. The replay writes temporary dashboard and datasource
provisioning files, starts Grafana, and uses the
[dashboard provisioning reload API](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/admin/#reload-provisioning-configurations)
after each atomic file replacement. It reads the saved dashboard by UID
and sends that version's saved query through Grafana's datasource API.

The fixture uses one loopback Grafana process, temporary SQLite state,
generated admin credentials, and a loopback Prometheus-compatible metrics
endpoint. The rollback restores the saved file bytes and checks the
served dashboard and its query in the same process. The runner stops the
disposable process and removes its scratch state and credentials at exit.
