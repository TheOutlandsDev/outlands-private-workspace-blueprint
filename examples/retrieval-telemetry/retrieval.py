"""Local retrieval endpoint for the fixed fictional Quillbarrow Relay fixture."""

from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import sys


QUESTION = "Who owns the fictional Quillbarrow Relay?"
OWNER_RECORD = re.compile(r"Quillbarrow Relay \| owner \| [A-Za-z]+")
SOURCES_PER_CASE = {
    "draft-only": ("quillbarrow-draft",),
    "with-current": ("quillbarrow-draft", "quillbarrow-current"),
    "integrity-failure": ("quillbarrow-draft", "quillbarrow-current-damaged"),
}
EXPECTED_SOURCES = {name for names in SOURCES_PER_CASE.values() for name in names}


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON field")
    return result


def load_fixture(path):
    with path.open("rb") as stream:
        raw = stream.read(16_385)
    if len(raw) > 16_384:
        raise ValueError("fixture exceeds size limit")
    fixture = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if (
        not isinstance(fixture, dict)
        or set(fixture) != {"schema_version", "question", "sources"}
        or type(fixture["schema_version"]) is not int
        or fixture["schema_version"] != 1
        or fixture["question"] != QUESTION
        or not isinstance(fixture["sources"], dict)
        or set(fixture["sources"]) != EXPECTED_SOURCES
    ):
        raise ValueError("unexpected fixture structure")
    for source in fixture["sources"].values():
        if (
            not isinstance(source, dict)
            or set(source) != {"text", "sha256"}
            or not isinstance(source["text"], str)
            or not isinstance(source["sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", source["sha256"]) is None
        ):
            raise ValueError("unexpected source record")
        source["text"].encode("utf-8")
    return fixture["sources"]


def retrieve(sources, case):
    evidence = []
    for source_id in SOURCES_PER_CASE[case]:
        source = sources[source_id]
        data = source["text"].encode("utf-8")
        if sha256(data).hexdigest() != source["sha256"]:
            return 503, {"outcome": "error", "code": "SOURCE_INTEGRITY"}

        lines = source["text"].splitlines()
        if lines and lines[0] == "status: current":
            for number, line in enumerate(lines, start=1):
                if OWNER_RECORD.fullmatch(line):
                    evidence.append({"source_id": source_id, "line": number, "passage": line})
    return 200, {"outcome": "matched" if evidence else "no_match", "evidence": evidence}


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *_args):
        """Keep request details outside logs."""

    def send_json(self, status, body):
        data = json.dumps(body).encode("utf-8") + b"\n"
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, {"status": "ok"})
        else:
            self.send_json(404, {"outcome": "error", "code": "UNKNOWN_ROUTE"})

    def do_POST(self):
        if self.path != "/v1/retrieve":
            self.send_json(404, {"outcome": "error", "code": "UNKNOWN_ROUTE"})
            return
        try:
            request = self.read_request()
        except (OSError, ValueError):
            self.send_json(400, {"outcome": "error", "code": "INVALID_REQUEST"})
            return
        status, body = retrieve(self.server.sources, request["case"])
        self.send_json(status, body)

    def read_request(self):
        sizes = self.headers.get_all("Content-Length", [])
        if (
            self.headers.get_content_type() != "application/json"
            or self.headers.get("Transfer-Encoding") is not None
            or len(sizes) != 1
            or re.fullmatch(r"[0-9]{1,3}", sizes[0]) is None
            or not 0 < int(sizes[0]) <= 512
        ):
            raise ValueError("invalid request framing")
        size = int(sizes[0])
        body = self.rfile.read(size)
        if len(body) != size:
            raise ValueError("incomplete request body")
        request = json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)
        if (
            not isinstance(request, dict)
            or set(request) != {"case", "query"}
            or request["query"] != QUESTION
            or not isinstance(request["case"], str)
            or request["case"] not in SOURCES_PER_CASE
        ):
            raise ValueError("unrecognized fictional request")
        return request


class FixtureServer(HTTPServer):
    def handle_error(self, _request, _client_address):
        print("Fictional retrieval connection failed.", file=sys.stderr)


def main():
    try:
        sources = load_fixture(Path(__file__).with_name("fixture.json"))
    except (OSError, ValueError):
        raise SystemExit("could not load the fictional retrieval fixture") from None
    with FixtureServer(("", 8080), Handler) as server:
        server.sources = sources
        server.serve_forever()


if __name__ == "__main__":
    main()
