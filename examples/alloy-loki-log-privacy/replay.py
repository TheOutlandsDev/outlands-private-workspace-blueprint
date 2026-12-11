"""Verify that an isolated Alloy pipeline stores only projected fictional Loki events."""

import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
from time import monotonic, sleep, time_ns
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener


HERE = Path(__file__).resolve().parent
HTTP = build_opener(ProxyHandler({}))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def local_ports(count):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(count)]
        for endpoint in sockets:
            endpoint.bind(("127.0.0.1", 0))
        return [endpoint.getsockname()[1] for endpoint in sockets]


def request(port, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(f"http://127.0.0.1:{port}{path}", data=data, headers={"Content-Type": "application/json"})
    with HTTP.open(req, timeout=3) as response:
        return response.status, response.read(256_000)


@contextmanager
def service(workspace, *command):
    process = subprocess.Popen(
        command, cwd=workspace, env={"PATH": os.defpath, "LANG": "C"},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def await_ready(name, process, port):
    deadline = monotonic() + 30
    while monotonic() < deadline and process.poll() is None:
        try:
            status, _ = request(port, "/ready")
            if status == 200:
                return
        except URLError:
            sleep(0.1)
    raise RuntimeError(f"Disposable {name} did not become ready")


def prepare_config(workspace, loki_port, loki_grpc, ingest_port, ingest_grpc):
    config = json.loads((HERE / "loki.example.json").read_text(encoding="utf-8"))
    config["server"].update(http_listen_port=loki_port, grpc_listen_port=loki_grpc)
    loki_config = workspace / "loki.json"
    loki_config.write_text(json.dumps(config), encoding="utf-8")

    template = (HERE / "pipeline.alloy.example").read_text(encoding="utf-8")
    pipeline = workspace / "pipeline.alloy"
    pipeline.write_text(
        template.replace("@INGEST_PORT@", str(ingest_port))
        .replace("@INGEST_GRPC_PORT@", str(ingest_grpc))
        .replace("@LOKI_PORT@", str(loki_port)),
        encoding="utf-8",
    )
    return loki_config, pipeline


def push_fixture(port, seed, start):
    lines = [
        json.dumps(seed["valid_event"]),
        json.dumps(seed["private_fields"]),
        seed["malformed_event"],
        json.dumps(seed["known_good_control"]),
    ]
    status, _ = request(port, "/loki/api/v1/push", {
        "streams": [{
            "stream": seed["input_labels"],
            "values": [[str(start + offset), line] for offset, line in enumerate(lines)],
        }],
    })
    require(status == 204, "Alloy did not accept the fixture batch")


def query_loki(port, start):
    query = urlencode({
        "query": '{service_name=~".+"}', "start": start, "end": time_ns() + 1_000_000_000,
        "direction": "forward", "limit": 20,
    })
    status, response = request(port, "/loki/api/v1/query_range?" + query)
    result = json.loads(response)
    require(status == 200 and result["status"] == "success" and result["data"]["resultType"] == "streams",
            "Loki did not return a successful stream query")
    return result["data"]["result"]


def stored_rows(streams):
    return sorted((int(entry[0]), entry[1]) for stream in streams for entry in stream["values"])


def await_batch(port, start, count):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        streams = query_loki(port, start)
        if len(stored_rows(streams)) >= count:
            return
        sleep(0.1)
    raise RuntimeError("The known-good fixture events did not all reach Loki")


def verify(streams, seed):
    rows = stored_rows(streams)
    require(len(rows) == len(seed["expected_lines"]), "Unexpected number of stored events")
    require(len(streams) == 1 and streams[0]["stream"] == seed["expected_stream_labels"],
            "Unexpected stored stream labels")
    require(all(len(entry) == 2 for stream in streams for entry in stream["values"]),
            "Unexpected stored metadata")
    payload = json.dumps(streams)
    require(not any(marker in payload for marker in seed["planted_markers"]),
            "A planted marker leaked into a stored line or label")
    lines = [json.loads(line) for _, line in rows]
    require(lines == seed["expected_lines"], "Stored events differ from the projected fixture")
    return {
        "result": "PASS",
        "cases": {
            "valid_event": {"stored": 1, "projected_fields_match": True, "stream_labels_match": True},
            "private_fields": {"stored": 1, "planted_fields_and_labels_absent": True},
            "malformed_event": {"stored": 0, "known_good_control_stored": 1},
        },
    }


def run(alloy, loki, seed, workspace):
    loki_port, loki_grpc, ingest_port, ingest_grpc, alloy_admin = local_ports(5)
    loki_config, pipeline = prepare_config(workspace, loki_port, loki_grpc, ingest_port, ingest_grpc)
    with service(workspace, str(loki), f"-config.file={loki_config}") as loki_process:
        await_ready("loki", loki_process, loki_port)
        with service(
            workspace, str(alloy), "run", f"--server.http.listen-addr=127.0.0.1:{alloy_admin}",
            f"--storage.path={workspace / 'alloy-state'}", "--disable-reporting", str(pipeline),
        ) as alloy_process:
            await_ready("alloy", alloy_process, ingest_port)
            start = time_ns()
            push_fixture(ingest_port, seed, start)
            await_batch(loki_port, start, len(seed["expected_lines"]))
            sleep(0.3)
            return verify(query_loki(loki_port, start), seed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alloy", required=True, type=Path)
    parser.add_argument("--loki", required=True, type=Path)
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        parser.error("Run in a Linux network namespace with loopback as its only interface")
    alloy, loki = (path.resolve(strict=True) for path in (args.alloy, args.loki))
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="alloy-loki-fixture-") as scratch:
        report = run(alloy, loki, seed, Path(scratch))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
