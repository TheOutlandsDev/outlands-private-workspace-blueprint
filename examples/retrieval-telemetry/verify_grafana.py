"""Verify the provisioned Grafana panel using the disposable container's API."""

import json
import re
import time

DASHBOARD_UID = "fictional-retrieval-outcomes"
DATASOURCE = {"type": "grafana-clickhouse-datasource", "uid": "retrieval-counts"}
OUTCOMES = ["error", "matched", "no_match"]
PANEL_SQL = (
    "SELECT outcome AS label, sum(runs) AS runs "
    "FROM telemetry.retrieval_outcomes GROUP BY outcome ORDER BY outcome"
)

# Curl reads credentials from its config stream. File descriptor 3 remains
# connected to docker exec's input for the separate JSON request body.
CURL_SCRIPT = r"""
exec 3<&0
if [ "$2" = post ]; then
    set -- "$1" --header 'Content-Type: application/json' --data-binary @/dev/fd/3
else
    set -- "$1"
fi
printf 'user = "admin:%s"\n' "${GF_SECURITY_ADMIN_PASSWORD:?}" |
    curl --disable --config - --noproxy '*' --fail --silent --show-error --max-time 6 "$@"
"""


def request(run, container_id, name, path, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    result = run(
        name, "docker", "exec", "-i", container_id, "sh", "-ec", CURL_SCRIPT,
        "grafana-api", "http://127.0.0.1:3000" + path, "get" if body is None else "post",
        stdin=body, seconds=8,
    )
    return json.loads(result)


def wait_for_grafana(run, container_id):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        try:
            ready = request(run, container_id, "grafana-health", "/api/health")
        except (RuntimeError, ValueError):
            pass
        else:
            if ready.get("database") == "ok":
                return
        time.sleep(1)
    raise RuntimeError("Grafana did not become ready before the deadline.")


def verify(run, container_id, forbidden_markers):
    """Return only the verified Grafana outcome counts."""
    if not re.fullmatch(r"[0-9a-f]{64}", container_id):
        raise ValueError("Use the full ID of the disposable Grafana container.")
    wait_for_grafana(run, container_id)
    dashboard_response = request(
        run, container_id, "grafana-dashboard", "/api/dashboards/uid/" + DASHBOARD_UID,
    )
    dashboard = dashboard_response["dashboard"]
    panel, = dashboard["panels"]
    target, = panel["targets"]
    if (
        dashboard["uid"] != DASHBOARD_UID
        or dashboard_response["meta"]["provisioned"] is not True
        or panel["type"] != "table"
        or panel["datasource"] != DATASOURCE
        or target.get("datasource", panel["datasource"]) != DATASOURCE
        or target["refId"] != "A"
        or target["rawSql"] != PANEL_SQL
    ):
        raise ValueError("The provisioned Grafana panel differs from the reviewed fixture.")

    query = {**target, "datasource": DATASOURCE, "intervalMs": 1000, "maxDataPoints": 10}
    response = request(
        run, container_id, "grafana-query", "/api/ds/query",
        {"from": "now-1h", "to": "now", "queries": [query]},
    )
    result = response["results"]["A"]
    if result.get("error"):
        raise ValueError("Grafana could not run the provisioned query.")
    frame, = result["frames"]
    columns = [field["name"] for field in frame["schema"]["fields"]]
    labels, counts = frame["data"]["values"]
    if columns != ["label", "runs"] or labels != OUTCOMES or counts != [1, 1, 1]:
        raise ValueError("Grafana did not return the three exact outcome counts.")

    captured = json.dumps([dashboard_response, response], ensure_ascii=False)
    if any(marker and marker in captured for marker in forbidden_markers):
        raise ValueError("A forbidden retrieval marker reached Grafana.")
    return [{"label": label, "runs": count} for label, count in zip(labels, counts)]
