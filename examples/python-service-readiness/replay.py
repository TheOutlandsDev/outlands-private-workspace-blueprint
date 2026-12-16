"""Start the fictional service and compare real HTTP results with frozen cases."""

from http.client import HTTPConnection
import json
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
from socket import create_connection
from subprocess import PIPE, Popen, TimeoutExpired, run
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent
LOOPBACK = "127.0.0.1"
TIMEOUT = 5


def command(scratch, config, marker):
    config_path = scratch / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return [sys.executable, "-I", "-B", str(ROOT / "app.py"), str(config_path), str(marker)]


def startup_port(process):
    with DefaultSelector() as selector:
        selector.register(process.stdout, EVENT_READ)
        if not selector.select(TIMEOUT):
            raise SystemExit("FAIL: service did not report startup")
    line = process.stdout.readline().strip()
    if not line.isascii() or not line.isdecimal() or not 1 <= int(line) <= 65535:
        raise SystemExit("FAIL: service did not report a valid listener port")
    return int(line)


def request(port, path, expected):
    connection = HTTPConnection(LOOPBACK, port, timeout=TIMEOUT)
    expected_body = json.dumps(expected["body"], sort_keys=True).encode("utf-8")
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if (response.status != expected["status"]
                or response.getheader("Content-Type") != "application/json; charset=utf-8"
                or response.read(len(expected_body) + 1) != expected_body):
            raise SystemExit(f"FAIL: {path} did not match its frozen response")
        return {"status": response.status, "body": json.loads(expected_body)}
    finally:
        connection.close()


def stop(process):
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=TIMEOUT)
    except TimeoutExpired:
        process.kill()
        process.wait(timeout=TIMEOUT)
        raise SystemExit("FAIL: service did not stop") from None


def require_closed(port):
    try:
        with create_connection((LOOPBACK, port), timeout=TIMEOUT):
            raise SystemExit("FAIL: listener still accepts connections after stop")
    except ConnectionRefusedError:
        return


def replay_http(case, scratch):
    marker = scratch / "dependency.ready"
    argv = command(scratch, case["config"], marker)
    observed = []
    with Popen(argv, stdout=PIPE, text=True) as process:
        try:
            port = startup_port(process)
            for step in case["steps"]:
                if step["dependency_available"]:
                    marker.touch()
                else:
                    marker.unlink(missing_ok=True)
                health = request(port, "/healthz", step["health"])
                readiness = request(port, "/readyz", step["readiness"])
                observed.append({"step": step["name"], "health": health, "readiness": readiness})
        finally:
            stop(process)

    require_closed(port)
    return {"case": case["name"], "observed": observed, "listener_closed": True}


def replay_invalid(case, scratch):
    marker = scratch / "dependency.ready"
    argv = command(scratch, case["config"], marker)
    process = run(argv, capture_output=True, text=True, timeout=TIMEOUT)
    observed = {"exit_code": process.returncode, "stdout": process.stdout, "stderr": process.stderr}
    if observed != case["expected"]:
        raise SystemExit("FAIL: invalid startup did not match the frozen result")
    return {"case": case["name"], **observed}


def main():
    fixture = json.loads((ROOT / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="python-service-readiness-") as directory:
        scratch = Path(directory)
        results = [replay_http(case, scratch) for case in fixture["http_cases"]]
        results.append(replay_invalid(fixture["invalid_case"], scratch))
    print(json.dumps({"cases": results, "scratch_removed": not scratch.exists()}, indent=2))


if __name__ == "__main__":
    main()
