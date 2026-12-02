#!/usr/bin/env python3
"""Fictional Python service for checking a container setup."""

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


SERVICE_NAME = "cedar-python-demo"
PORT = 8080


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "PythonContainerDemo/1.0"
    sys_version = ""

    def _send_json(self, status: HTTPStatus, result: str) -> None:
        body = json.dumps({"service": SERVICE_NAME, "status": result}, sort_keys=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        if urlsplit(self.path).path in {"/", "/healthz"}:
            self._send_json(HTTPStatus.OK, "ok")
        else:
            self._send_json(HTTPStatus.NOT_FOUND, "not_found")

    def log_message(self, _format: str, *args: object) -> None:
        """Suppress request logging for the fictional health service."""


def main() -> None:
    with ThreadingHTTPServer(("0.0.0.0", PORT), RequestHandler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
