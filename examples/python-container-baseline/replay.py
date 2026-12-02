#!/usr/bin/env python3
"""Compare real loopback HTTP responses with the checked-in fixtures."""

import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from app import RequestHandler


def main() -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "expected.json"
    expected = json.loads(fixture_path.read_text(encoding="utf-8"))
    observed = []
    with ThreadingHTTPServer(("127.0.0.1", 0), RequestHandler) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            for case in expected:
                path = case["path"]
                expected_body = json.dumps(case["body"], sort_keys=True).encode()
                connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    connection.request("GET", path)
                    response = connection.getresponse()
                    status = response.status
                    content_type = response.getheader("Content-Type")
                    body = response.read(len(expected_body) + 1)
                finally:
                    connection.close()
                if status != case["status"]:
                    raise SystemExit(f"{path}: expected HTTP {case['status']}, got {status}")
                if content_type != "application/json; charset=utf-8" or body != expected_body:
                    raise SystemExit(f"{path}: response differs from the frozen JSON")
                observed.append({"path": path, "status": status, "body": json.loads(body)})
        finally:
            server.shutdown()
            worker.join()
    print(json.dumps(observed, indent=2))


if __name__ == "__main__":
    main()
