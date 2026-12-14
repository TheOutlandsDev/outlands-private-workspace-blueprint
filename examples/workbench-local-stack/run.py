"""Start, verify and remove one fictional Workbench stack."""
import argparse
from http.client import HTTPConnection
from ipaddress import IPv4Network
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic, sleep


HERE = Path(__file__).resolve().parent
TELEMETRY = HERE.parent / "retrieval-telemetry"
sys.path[:0] = [str(HERE), str(TELEMETRY)]
from dependencies import fetch, prepare
from rehearse import (EXPECTED_ROWS, MARKERS, PLUGIN_SHA256, PLUGIN_URL, QUERY,
                      Rehearsal, require, verify)


SERVICES = {"retrieval", "clickhouse", "grafana", "gateway", "ollama", "webui", "relay"}
EXPECTED_BROWSER = {
    "distinct_chats": 3, "theme_loaded": True, "signed_out_denied": True,
    "control": "NOT_FOUND", "answer": "Neri", "integrity": "RETRIEVAL_ERROR",
    "citation": {"source": "quillbarrow-current", "line": 3},
}
COUNTER = """import http.client
client = http.client.HTTPConnection('127.0.0.1', 8000, timeout=4)
client.request('GET', '/health')
print(client.getresponse().read().decode())
"""


def network_overrides(replay, access):
    networks = {}
    for name, subnet in (("replay", replay), ("access", access)):
        if subnet is not None:
            require(subnet.is_private and not subnet.is_loopback and not subnet.is_link_local
                    and not subnet.is_reserved and subnet.prefixlen <= 28,
                    "Use an unused private bridge subnet with room for the fixture services.")
            networks[name] = {"ipam": {"config": [{"subnet": str(subnet)}]}}
    if replay is not None and access is not None:
        require(not replay.overlaps(access), "The fixture bridges must use distinct subnets.")
    return networks


def wait_for(predicate, description, seconds=100):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        try:
            if predicate():
                return
        except (OSError, RuntimeError):
            pass
        sleep(1)
    raise RuntimeError(description)


def web_ready(port):
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request("GET", "/health")
        return connection.getresponse().status == 200
    finally:
        connection.close()


def stage(example, cache, offline, network_config):
    engine = example.run("engine-version", "docker", "version", "--format", "{{.Server.Version}}").strip()
    require(int(engine.split(".", 1)[0]) >= 28, "Use Docker Engine 28 or newer for loopback publishing.")
    plugin = fetch(example.run, cache / "grafana-clickhouse-linux-amd64.zip",
                   PLUGIN_URL, PLUGIN_SHA256, offline)
    example.stage(plugin, offline)
    versions = prepare(example, cache, offline)
    staged = example.assets / "workbench"
    staged.mkdir(mode=0o755)
    staged.chmod(0o755)
    for name in ("gateway.py", "relay.py", "custom.css"):
        destination = staged / name
        shutil.copyfile(HERE / name, destination)
        destination.chmod(0o644)
    example.env.update({name: secrets.token_hex(24) for name in
                        ("BLUEPRINT_WEBUI_PASSWORD", "BLUEPRINT_WEBUI_KEY", "BLUEPRINT_WRITER_PASSWORD")})
    example.arguments += ("-f", HERE / "compose.yaml")
    if network_config:
        network_file = example.scratch / "workbench-networks.json"
        network_file.write_text(json.dumps({"networks": network_config}), encoding="utf-8")
        example.arguments += ("-f", network_file)

    try:
        config = json.loads(example.compose("resolved-workbench", "config", "--format", "json"))
    finally:
        (example.scratch / "resolved-workbench.log").unlink(missing_ok=True)
    require(set(config["services"]) == SERVICES and set(config["networks"]) == {"access", "replay"}
            and config["networks"]["replay"]["internal"]
            and not config["networks"]["access"].get("internal"), "Unexpected Workbench topology.")
    images = {}
    for name, service in config["services"].items():
        ports = service.get("ports", [])
        if name == "relay":
            require(set(service["networks"]) == {"replay", "access"} and len(ports) == 2
                    and {(item["host_ip"], item["target"]) for item in ports}
                    == {("127.0.0.1", 8080), ("127.0.0.1", 3000)}, "Invalid relay configuration.")
        else:
            require(not ports and set(service["networks"]) == {"replay"}, "A service is exposed.")
        image = service["image"]
        require(re.search(r"@sha256:[a-f0-9]{64}$", image), "Use only pinned public image references.")
        images[name] = image
    for index, image in enumerate(sorted(set(images.values()))):
        try:
            example.run(f"workbench-image-{index}", "docker", "image", "inspect", "--format", "{{.Id}}", image)
        except RuntimeError:
            require(not offline, "Missing a pinned image in the local Docker cache.")
            example.run(f"pull-workbench-image-{index}", "docker", "pull", image, seconds=900)
    return versions | {"images": images, "docker_engine": engine, "docker_compose": example.run(
        "compose-resolved-version", "docker", "compose", "version", "--short").strip()}


def seed_clickhouse(example):
    wait_for(lambda: example.sql("clickhouse-ready", "--query", "SELECT 1"), "ClickHouse readiness timed out.")
    schema = (TELEMETRY / "schema.sql").read_text()
    grants = (
        f"CREATE USER telemetry_reader IDENTIFIED WITH sha256_password BY '{example.env['REPLAY_READER_PASSWORD']}';\n"
        "GRANT SELECT ON telemetry.retrieval_outcomes TO telemetry_reader;\n"
        f"CREATE USER blueprint_writer IDENTIFIED WITH sha256_password BY '{example.env['BLUEPRINT_WRITER_PASSWORD']}';\n"
        "GRANT INSERT ON telemetry.retrieval_outcomes TO blueprint_writer;\n"
    )
    example.sql("seed-accounts", "--multiquery", stdin=(schema + grants).encode())


def relay_port(example):
    relay_id = example.compose("relay-id", "ps", "-q", "relay").strip()
    require(re.fullmatch(r"[a-f0-9]{64}", relay_id), "Missing relay.")
    networks = example.run("relay-networks", "docker", "inspect", "--format",
                           "{{range $name, $value := .NetworkSettings.Networks}}{{$name}} {{end}}",
                           relay_id).split()
    require(set(networks) == {example.name + "_access", example.name + "_replay"}, "Unexpected relay networks.")
    ports = example.run("relay-ports", "docker", "port", relay_id).splitlines()
    match = [re.fullmatch(r"8080/tcp -> 127\.0\.0\.1:([0-9]+)", line) for line in ports]
    webui = [int(item[1]) for item in match if item]
    grafana = [line for line in ports if re.fullmatch(r"3000/tcp -> 127\.0\.0\.1:[0-9]+", line)]
    require(len(ports) == 2 and len(webui) == len(grafana) == 1, "Relay must publish only two loopback ports.")
    return webui[0]


def local_generations(example):
    return json.loads(example.compose("local-generations", "exec", "-T", "gateway", "python", "-I", "-c", COUNTER))


def check_telemetry(example, grafana_id):
    stored = example.sql("outcome-readback", "--query", QUERY)
    rows = [json.loads(row) for row in stored.splitlines()]
    columns = example.sql("outcome-schema", "--query",
                          "SELECT name FROM system.columns WHERE database='telemetry' "
                          "AND table='retrieval_outcomes' ORDER BY position")
    require(rows == EXPECTED_ROWS and columns.splitlines() == ["outcome", "runs"], "Unexpected telemetry rows or columns.")
    example.compose("reader-write-denied", "exec", "-T", "clickhouse", "sh", "-ec",
                    'IFS= read -r password; exec clickhouse-client --host clickhouse '
                    '--user telemetry_reader --password "$password" --query "$1"',
                    "blueprint", "INSERT INTO telemetry.retrieval_outcomes VALUES ('matched',1)",
                    stdin=(example.env["REPLAY_READER_PASSWORD"] + "\n").encode(), error="ACCESS_DENIED")
    fixture = json.loads((TELEMETRY / "fixture.json").read_text())
    markers = (*MARKERS, *(row["sha256"] for row in fixture["sources"].values()))
    require(not any(marker in stored for marker in markers), "Source content reached storage.")
    return {"clickhouse": rows, "grafana": verify(example.run, grafana_id, markers),
            "reader_can_write": False, "retrieval_markers_found": 0}


def execute(example, versions):
    require(not any(example.resources()), "Expected a fresh disposable project.")
    try:
        example.compose("start-storage", "up", "-d", "--pull", "never", "clickhouse", seconds=90)
        seed_clickhouse(example)
        example.compose("start-workbench", "up", "-d", "--pull", "never", seconds=120)
        resources = example.resources()
        require([len(items) for items in resources] == [7, 2, 3], "Unexpected disposable resource inventory.")
        bridge = example.run("network-membership", "docker", "network", "inspect", "--format",
                             '{{index .Labels "com.docker.compose.network"}} {{.Internal}}', *resources[1])
        require(set(bridge.splitlines()) == {"access false", "replay true"}, "Runtime network contract differs.")
        ids = {service: example.checked_container(service) for service in SERVICES - {"relay"}}
        port = relay_port(example)
        wait_for(lambda: web_ready(port), "Open WebUI readiness timed out.")
        wait_for(lambda: versions["model"] in example.compose("ollama-list", "exec", "-T", "ollama",
                                                             "ollama", "list").split(), "Local model not ready.")
        require(local_generations(example) == {"local_generations": 0}, "Unexpected generation before browser.")
        example.env["BLUEPRINT_WEBUI_ORIGIN"] = f"http://127.0.0.1:{port}"
        browser = json.loads(example.run("browser", "node", HERE / "browser.cjs", seconds=320))
        require(browser == EXPECTED_BROWSER, "The browser did not produce the three frozen results.")
        generations = local_generations(example)
        require(generations == {"local_generations": 1}, "Expected one local Ollama generation.")
        telemetry = check_telemetry(example, ids["grafana"])
    finally:
        example.compose("cleanup", "down", "--volumes", seconds=100)
        require(not any(example.resources()), "A disposable Workbench resource remains.")
    return {"result": "PASS", "browser": browser, **generations, **telemetry, "versions": versions,
            "cleanup": {"before": {"containers": 7, "networks": 2, "volumes": 3},
                        "after": {"containers": 0, "networks": 0, "volumes": 0}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=Path.home() / ".cache/blueprint-workbench")
    parser.add_argument("--offline", action="store_true", help="Require cached public images and artifacts.")
    parser.add_argument("--replay-subnet", type=IPv4Network, help="Optional unused private IPv4 subnet.")
    parser.add_argument("--access-subnet", type=IPv4Network, help="Optional second unused private IPv4 subnet.")
    args = parser.parse_args()
    os.umask(0o077)
    scratch = Path(mkdtemp(prefix="blueprint-workbench-"))
    try:
        require(sys.version_info >= (3, 12) and platform.system() == "Linux", "Use Linux and Python 3.12 or newer.")
        cache = args.cache_dir.resolve()
        require(not cache.is_relative_to(HERE.parents[1]), "Keep the public dependency cache outside the checkout.")
        example = Rehearsal(scratch, None)
        versions = stage(example, cache, args.offline, network_overrides(args.replay_subnet, args.access_subnet))
        print("Starting the isolated Workbench example.", file=sys.stderr, flush=True)
        report = execute(example, versions)
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        print(f"Workbench verification failed. Private diagnostics: {scratch}", file=sys.stderr)
        if isinstance(error, RuntimeError):
            print(error, file=sys.stderr)
        return 1
    shutil.rmtree(scratch)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
