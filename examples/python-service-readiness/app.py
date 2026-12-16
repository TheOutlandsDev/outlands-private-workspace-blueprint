"""Fictional loopback service with separate liveness and readiness checks."""

import argparse
import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys


class RequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            code, status = HTTPStatus.OK, "alive"
        elif self.path == "/readyz":
            if self.server.dependency.is_file():
                code, status = HTTPStatus.OK, "ready"
            else:
                code, status = HTTPStatus.SERVICE_UNAVAILABLE, "dependency_unavailable"
        else:
            code, status = HTTPStatus.NOT_FOUND, "not_found"

        payload = {"service": self.server.service_name, "status": status}
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *args):
        """Keep the demo output limited to its startup signal."""


class ReadinessServer(HTTPServer):
    def __init__(self, service_name, dependency):
        self.service_name = service_name
        self.dependency = dependency
        super().__init__(("127.0.0.1", 0), RequestHandler)


def read_service_name(config):
    try:
        service_name = json.loads(config.read_text(encoding="utf-8"))["service"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(service_name, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,62}", service_name):
        return service_name
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("dependency_marker", type=Path)
    args = parser.parse_args()

    service_name = read_service_name(args.config)
    if service_name is None:
        print("INVALID_CONFIGURATION", file=sys.stderr)
        return 2

    with ReadinessServer(service_name, args.dependency_marker) as server:
        print(server.server_port, flush=True)
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
