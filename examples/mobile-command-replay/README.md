# Mobile Command replay

Open a fictional Grafana overview at phone width, drill into a worker's
measurements, and return with that worker still selected.

[![Branded Mobile Command portrait showing Sorrel Index at 0% CPU, no memory reading, and 24% filesystem free space](../../assets/mobile-command-sorrel-branded.jpg)](../../assets/mobile-command-sorrel-branded.jpg)

*Fictional Sorrel Index detail captured in Chromium at 375 pixels wide.*

## Run offline

Use Linux, Python 3.10 or later, Node.js with Playwright Core and its Chromium
browser already available locally, and the trusted standalone Prometheus and
Grafana OSS distributions used by the [Node Command replay](../node-command-replay/README.md).
Run this from the Blueprint root with user and network namespaces enabled.

~~~sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/mobile-command-replay/replay.py \
    --prometheus "$1" --grafana-dir "$2"
' mobile-command /path/to/prometheus /path/to/grafana
~~~

| Case | Expected result |
| --- | --- |
| Overview | At 375 CSS pixels, the Viewer sees both worker summaries and can reach the detail links without horizontal scrolling. |
| Node detail and return | Sorrel Index shows CPU at 0% and memory as **No data**. Returning to Mobile Command keeps Sorrel Index selected. |
| Signed-out deep link | A fresh browser context reaches Grafana sign-in. The dashboard and datasource APIs deny access without returning panel data. |

The [worker seed](seed.json) supplies the overview. The replay uses Node
Command's fictional Prometheus readings and Grafana panel queries. Grafana
[dashboard URL variables](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/create-dashboard-url-variables/)
carry the selected worker between views. The runner creates a disposable
Viewer, checks the real Grafana pages in Chromium, closes the fixture and
service listeners, and removes its temporary state.
