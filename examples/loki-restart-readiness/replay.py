"""Replay Loki readiness deadlines and verify disposable log continuity."""

import argparse
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
from time import monotonic, sleep, time_ns
from urllib.parse import urlencode


HERE = Path(__file__).resolve().parent
LABELS = {"service_name": "jade-station"}


def after_ready(probe, action, *, timeout, interval, clock=monotonic, pause=sleep):
    deadline = clock() + timeout
    while (remaining := deadline - clock()) > 0:
        status = probe(remaining)
        remaining = deadline - clock()
        if remaining <= 0:
            break
        if status == 200:
            action()
            return True
        if status not in (None, 503):
            raise RuntimeError(f"Unexpected readiness status {status}.")
        pause(min(interval, remaining))
    return False


def scripted_case(statuses, timeout):
    now = 0
    probes = iter(statuses)
    observed = []
    writes = []

    def probe(_remaining):
        status = next(probes)
        observed.append(status)
        return status

    def pause(seconds):
        nonlocal now
        now += seconds

    ready = after_ready(probe, lambda: writes.append(1), timeout=timeout,
                        interval=1, clock=lambda: now, pause=pause)
    return {"ready": ready, "statuses": observed, "pushes": len(writes)}


def local_ports():
    with ExitStack() as stack:
        listeners = [stack.enter_context(socket.socket()) for _ in range(2)]
        for listener in listeners:
            listener.bind(("127.0.0.1", 0))
        return [listener.getsockname()[1] for listener in listeners]


def request(port, path, *, payload=None, timeout=2):
    connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        if payload is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, body=json.dumps(payload).encode("utf-8"),
                               headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        body = response.read(128_001)
        if len(body) > 128_000:
            raise RuntimeError("Disposable Loki response exceeded the fixture limit.")
        return response.status, body
    finally:
        connection.close()


@contextmanager
def running_loki(executable, config, workspace):
    process = subprocess.Popen(
        [executable, f"-config.file={config}"], cwd=workspace,
        env={"HOME": str(workspace), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"Disposable Loki did not shut down cleanly ({process.returncode}).")


def live_ready(process, port, action):
    def probe(remaining):
        if process.poll() is not None:
            raise RuntimeError("Disposable Loki exited before readiness.")
        try:
            return request(port, "/ready", timeout=min(1, remaining))[0]
        except OSError:
            return None

    if not after_ready(probe, action, timeout=30, interval=0.1):
        raise RuntimeError("Disposable Loki did not become ready within the deadline.")


def push(port, timestamp, line):
    status, _ = request(port, "/loki/api/v1/push", payload={
        "streams": [{"stream": LABELS, "values": [[str(timestamp), line]]}],
    })
    if status != 204:
        raise RuntimeError(f"Disposable Loki push returned {status}; expected 204.")


def query_rows(port, start):
    query = urlencode({"query": '{service_name="jade-station"}', "start": start,
                       "end": time_ns() + 1_000_000_000, "direction": "forward", "limit": 10})
    status, body = request(port, "/loki/api/v1/query_range?" + query)
    if status != 200:
        raise RuntimeError(f"Disposable Loki query returned {status}; expected 200.")
    report = json.loads(body)
    if report["status"] != "success" or report["data"]["resultType"] != "streams":
        raise RuntimeError("Disposable Loki did not return stream results.")
    rows = []
    for stream in report["data"]["result"]:
        if stream["stream"] != LABELS:
            raise RuntimeError("Disposable Loki returned unexpected stream labels.")
        rows.extend((int(timestamp), line) for timestamp, line in stream["values"])
    return sorted(rows)


def await_rows(port, start, expected):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        rows = query_rows(port, start)
        if rows == expected:
            return
        if rows != expected[:len(rows)]:
            raise RuntimeError("Disposable Loki returned unexpected log rows.")
        sleep(0.1)
    raise RuntimeError("Expected log rows were not queryable within the deadline.")


def replay_restart(loki, workspace, seed):
    port, grpc_port = local_ports()
    config = json.loads((HERE / "loki.example.json").read_text(encoding="utf-8"))
    config["server"].update(http_listen_port=port, grpc_listen_port=grpc_port)
    config_path = workspace / "loki.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    before = time_ns()
    before_rows = [(before, seed["before_line"])]

    def write_first():
        push(port, before, seed["before_line"])
        await_rows(port, before, before_rows)

    with running_loki(loki, config_path, workspace) as first:
        live_ready(first, port, write_first)

    def check_and_write():
        await_rows(port, before, before_rows)
        after = max(time_ns(), before + 1)
        push(port, after, seed["after_line"])
        await_rows(port, before, [*before_rows, (after, seed["after_line"])])

    with running_loki(loki, config_path, workspace) as second:
        live_ready(second, port, check_and_write)

    return {"pre_restart_rows": 1, "post_restart_rows": 2, "new_marker_queryable": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loki", required=True, type=Path, help="path to the Loki executable")
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        parser.error("Run in a Linux network namespace with loopback as its only interface.")
    try:
        loki = args.loki.resolve(strict=True)
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        results = {
            name: scripted_case(statuses, seed["scripted_deadline_seconds"])
            for name, statuses in seed["readiness_sequences"].items()
        }
        with tempfile.TemporaryDirectory(prefix="loki-restart-replay-") as scratch:
            results["restart_continuity"] = replay_restart(loki, Path(scratch), seed)
    except (OSError, KeyError, StopIteration, TypeError, ValueError):
        raise SystemExit("Replay failed while preparing or reading the fictional fixture.") from None
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    passed = results == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
