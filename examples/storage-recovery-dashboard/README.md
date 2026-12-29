# Storage & Recovery dashboard

See backup age, freshness, restore verification, and firing alerts together
in Grafana. The dashboard uses the fictional Copper Orchard
[recovery drill](../seeded-backup-recovery-drill/README.md) and the existing
[Prometheus readiness rules](../backup-readiness-alerting/rules.yml).

![OUTLANDS Storage & Recovery dashboard showing a fresh four-hour backup, an unverified restore receipt, and the Copper Orchard restore alert](../../assets/storage-recovery-copper-orchard.jpg)

*Case three in the fictional Copper Orchard replay. The native Grafana panels
show a fresh backup and an unverified restore receipt. The OUTLANDS header
and alert emphasis were applied for the capture.*

## Run offline

Use Linux, Python 3.10 or later with SQLite support, and Node.js with
Playwright Core and its Chromium browser already available locally. Use
trusted standalone Prometheus and Grafana OSS distributions and a Linux host
with user and network namespaces enabled. The
[Node Command replay](../node-command-replay/README.md) documents the tested
distributions.

From the Blueprint root:

~~~sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/storage-recovery-dashboard/replay.py \
    --prometheus "$1" --grafana-dir "$2"
' storage-recovery /path/to/prometheus /path/to/grafana
~~~

| Case | Backup | Restore receipt | Exact firing alerts |
| --- | --- | --- | --- |
| Fresh backup and matching receipt | 8 h, fresh | Verified | None |
| Newer attempt blocked at preflight | 25 h, stale | Verified | CopperOrchardBackupStale |
| Receipt refers to a different artifact | 4 h, fresh | Unverified | CopperOrchardRestoreUnverified |

The runner performs the fictional preflight and SQLite restore in scratch
storage. It exports the resulting status and measurements to loopback
fixtures. Prometheus loads the checked-in rules and checks the full set of
firing alert series. Chromium opens the [native dashboard](dashboard.json)
and verifies the four panels for each case. The **None** alert value requires
a present readiness series and zero firing alerts for that case.

The replay closes all test listeners and removes the temporary backup,
restore, metrics, and Grafana state. Use the bundled fictional data throughout.
