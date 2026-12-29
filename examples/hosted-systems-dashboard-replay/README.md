# Hosted Systems dashboard replay

Compare three fictional readiness snapshots for Paper Finch's print queue
in native Grafana.

[![Branded Hosted Systems Blocked view showing the catalog store down while the indexer and print queue are running](../../assets/hosted-systems-blocked-branded.jpg)](../../assets/hosted-systems-blocked-branded.jpg)

*The fictional Paper Finch Blocked case, captured from the Grafana replay in Chromium.*

| Seeded state | Expected result |
| --- | --- |
| Ready | The print queue and both transitive dependencies are confirmed running. |
| Blocked | The print queue is running, but a complete capture confirms that its required catalog store is down. |
| Unknown | A partial capture has no in-project reading for the catalog store. A running catalog store in the preview project leaves that dependency unknown. |

Run from the Blueprint root with Linux, Python 3.10+, Node.js with
Playwright Core already available, and a trusted standalone Grafana OSS
distribution. The [Node Command replay](../node-command-replay/README.md)
links to the tested Grafana distribution. Use Playwright's locally cached
Chromium or set `HOSTED_SYSTEMS_CHROMIUM` to a local Chromium or Chrome
executable.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/hosted-systems-dashboard-replay/replay.py --grafana-dir "$1"
' hosted-systems /path/to/grafana
```

The [fixture](seed.json) contains the catalog, graph, captures, and expected
answers. The replay uses the
[service registry](../service-registry-reconciliation/README.md) to scope
runtime evidence and the [workspace planner](../../tools/workspace-plan/README.md)
to walk the required dependency chain. It provisions the computed snapshots
as read-only panels in a temporary loopback Grafana. Chromium verifies each
panel's status, explanation, and evidence rows. The runner removes the test
profiles and server state and checks that the listener closes.
