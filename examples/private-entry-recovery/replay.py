"""Rehearse recovery of a stopped fictional route over loopback."""

from contextlib import contextmanager, ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


SEED = Path(__file__).resolve().with_name("seed.json")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


HTTP = build_opener(ProxyHandler({}), NoRedirect())


def probe(url):
    try:
        response = HTTP.open(url + "/status", timeout=2)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


class StatusHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/status":
            self.send_error(404)
            return
        try:
            status, data = self.server.status_response()
        except (OSError, ValueError):
            status, data = 503, {"status": "backend_unreachable"}
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@contextmanager
def serve(status_response):
    with HTTPServer(("127.0.0.1", 0), StatusHandler) as server:
        server.status_response = status_response
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def write_receipt(path, route_id, state):
    with path.open("x", encoding="utf-8") as handle:
        json.dump({"route_id": route_id, "state": state}, handle)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def recover(backend_url, seed, receipt, start_route):
    outcome = {"decision": "HOLD", "backend_http": None, "route_http": None}
    if receipt.exists():
        return dict(outcome, reason="prior_start_receipt")

    try:
        outcome["backend_http"], backend_identity = probe(backend_url)
    except (OSError, ValueError):
        return dict(outcome, reason="backend_unverified")
    if outcome["backend_http"] != 200 or backend_identity != seed["backend"]:
        return dict(outcome, reason="backend_identity_mismatch")

    try:
        write_receipt(receipt, seed["route_id"], "pending")
    except FileExistsError:
        return dict(outcome, reason="prior_start_receipt")

    try:
        route_url = start_route()
        outcome["route_http"], route_identity = probe(route_url)
    except (OSError, ValueError):
        return dict(outcome, reason="route_unverified")
    if outcome["route_http"] != 200 or route_identity != seed["backend"]:
        return dict(outcome, reason="route_unverified")

    confirmed = receipt.with_suffix(".confirmed")
    write_receipt(confirmed, seed["route_id"], "confirmed")
    confirmed.replace(receipt)
    return dict(outcome, decision="RECOVERED", reason="route_verified")


def replay_case(workspace, case, seed):
    workspace.mkdir()
    receipt = workspace / "start.json"
    if case == "uncertain_start":
        write_receipt(receipt, seed["route_id"], "pending")
    before = receipt.read_bytes() if receipt.exists() else None
    identity = seed["wrong_backend"] if case == "wrong_backend" else seed["backend"]

    with serve(lambda: (200, identity)) as backend_url, ExitStack() as routes:
        starts = 0

        def start_route():
            nonlocal starts
            starts += 1
            return routes.enter_context(serve(lambda: probe(backend_url)))

        result = recover(backend_url, seed, receipt, start_route)

    result["start_calls"] = starts
    result["receipt"] = (
        json.loads(receipt.read_text(encoding="utf-8"))["state"] if receipt.exists() else "absent"
    )
    if before is not None:
        result["prior_receipt_unchanged"] = receipt.read_bytes() == before
    return result


def main():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="private-entry-recovery-") as scratch:
        workspace = Path(scratch)
        results = {
            case: replay_case(workspace / case, case, seed)
            for case in ("stopped_route", "wrong_backend", "uncertain_start")
        }
    passed = results == seed["cases"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
