"""Serve and verify the Blueprint's fictional fleet view on loopback."""
import argparse
from copy import deepcopy
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import socket
import sys
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fleet import fleet_rows, load_fixture, render


LOOPBACK = "127.0.0.1"


def require(condition, explanation):
    if not condition:
        raise RuntimeError(explanation)


class ViewHandler(BaseHTTPRequestHandler):
    def respond(self, code, body, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if code == 405:
            self.send_header("Allow", "GET")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.respond(200, self.server.page, "text/html; charset=utf-8")
        elif self.path == "/api/inventory":
            self.respond(200, self.server.document, "application/json; charset=utf-8")
        else:
            self.respond(404, b'{"error":"not found"}', "application/json")

    def do_POST(self):
        self.respond(405, b'{"error":"read-only fixture"}', "application/json")

    def log_message(self, *_args):
        """Keep the replay output limited to fixture results."""


def request(port, method, path):
    connection = HTTPConnection(LOOPBACK, port, timeout=3)
    try:
        connection.request(method, path)
        reply = connection.getresponse()
        return reply.status, reply.read(65536)
    finally:
        connection.close()


def check_scope(seed, reconcile, expected):
    trimmed = deepcopy(seed)
    for rows in (trimmed["capture"]["running_services"], trimmed["health_evidence"]):
        rows[:] = [row for row in rows if row["project"] == trimmed["registry"]["project"]]
    require(fleet_rows(trimmed, reconcile) == expected, "Neighboring observations changed the scoped view.")
    promoted = deepcopy(seed)
    for row in promoted["capture"]["running_services"] + promoted["health_evidence"]:
        if row["service_id"] == "archive-reader":
            row["project"] = promoted["registry"]["project"]
    controlled = {row["service"]: row for row in fleet_rows(promoted, reconcile)}
    require(controlled["archive-reader"] ==
            {"service": "archive-reader", "presence": "RUNNING", "health": "healthy", "age_seconds": 5},
            "An in-scope positive observation did not change the view.")


def check_view(port, snapshot):
    status, data = request(port, "GET", "/api/inventory")
    require(status == 200 and json.loads(data) == snapshot, "Unexpected JSON view.")
    status, source = request(port, "GET", "/")
    require(status == 200 and source == render(snapshot).encode("utf-8"), "Unexpected HTML view.")
    require(request(port, "POST", "/api/inventory")[0] == 405, "The inventory accepted a write.")
    require(request(port, "GET", "/seed.json")[0] == 404, "The fixture server exposed its input.")
    require(request(port, "GET", "/api/inventory") == (200, data), "The read-only inventory changed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="Show the fictional view on an ephemeral loopback port.")
    args = parser.parse_args()
    try:
        seed, reconcile, snapshot = load_fixture()
        require(snapshot["fleet"] == seed["expected_fleet"], "Fleet evidence differs from the seed.")
        require(snapshot["coverage"] == [
            {"project": "Cedar", "source_files": 12}, {"project": "Juniper", "source_files": 0},
            {"project": "Willow", "source_files": None},
        ], "Git coverage differs from the seed.")
        check_scope(seed, reconcile, snapshot["fleet"])

        with HTTPServer((LOOPBACK, 0), ViewHandler) as server:
            server.page = render(snapshot).encode("utf-8")
            server.document = json.dumps(snapshot, separators=(",", ":")).encode("utf-8")
            port = server.server_port
            if args.serve:
                print(f"http://{LOOPBACK}:{port}/", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    return
            else:
                worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
                worker.start()
                try:
                    check_view(port, snapshot)
                finally:
                    server.shutdown()
                    worker.join()
        with socket.socket() as probe:
            probe.settimeout(2)
            require(probe.connect_ex((LOOPBACK, port)) != 0, "The loopback listener remained open.")
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        raise SystemExit(f"Fleet replay failed: {error}") from None
    print(json.dumps({"result": "PASS", **snapshot, "neighbor_ignored": True,
                      "read_only": True, "listener_closed": True}, indent=2))


if __name__ == "__main__":
    main()
