#!/usr/bin/env python3
"""Serve the loaded fictional save identity on an ephemeral loopback listener."""

from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys

LOOPBACK = "127.0.0.1"
MAX_SAVE_BYTES = 4096


def read_save(path):
    with path.open("rb") as save:
        data = save.read(MAX_SAVE_BYTES + 1)
    if len(data) > MAX_SAVE_BYTES:
        raise ValueError("Fictional save exceeds its fixture size limit.")
    saved = json.loads(data)
    if (type(saved) is not dict or set(saved) != {"world", "checkpoint", "tick", "stores"}
            or not isinstance(saved["world"], str) or not saved["world"]
            or any(type(saved[key]) is not int or saved[key] < 0 for key in ("checkpoint", "tick"))
            or type(saved["stores"]) is not dict):
        raise ValueError("Unexpected fictional save shape.")
    return {"world": saved["world"], "checkpoint": saved["checkpoint"], "sha256": sha256(data).hexdigest()}


def readiness(loaded, expected):
    for field, reason in (("world", "world_mismatch"), ("checkpoint", "checkpoint_mismatch"),
                          ("sha256", "save_digest_mismatch")):
        if loaded[field] != expected[field]:
            return 503, {"ready": False, "reason": reason, "loaded": loaded, "expected": expected}
    return 200, {"ready": True, "loaded": loaded}


def serve(loaded, expected):
    replies = {
        "/healthz": (200, {"status": "running"}),
        "/readyz": readiness(loaded, expected),
    }

    class FixtureHandler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            status, body = replies.get(self.path, (404, {"status": "not_found"}))
            payload = json.dumps(body, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with HTTPServer((LOOPBACK, 0), FixtureHandler) as server:
        print(server.server_port, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: service.py ACTIVE_SAVE EXPECTED_IDENTITY")
    loaded_save = read_save(Path(sys.argv[1]))
    identity = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    serve(loaded_save, identity)
