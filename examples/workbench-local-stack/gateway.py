"""Bridge the fixed public retrieval fixture to local Open WebUI and Ollama."""
from base64 import b64encode
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from uuid import uuid4


QUESTION = "Who owns the fictional Quillbarrow Relay?"
MODEL = "qwen3:0.6b"
MODELS = {
    "blueprint-control": "draft-only",
    "blueprint-current": "with-current",
    "blueprint-integrity": "integrity-failure",
}
MAX_BODY = 65536


def post(host, port, path, body, *, headers=None, timeout=8):
    connection = HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request("POST", path, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read(MAX_BODY + 1)
        if len(data) > MAX_BODY:
            raise ValueError("Oversized fixture response.")
        return response.status, data
    finally:
        connection.close()


def post_json(host, port, path, doc, *, timeout=8):
    status, data = post(host, port, path, json.dumps(doc).encode("utf-8"),
                        headers={"Content-Type": "application/json"}, timeout=timeout)
    return status, json.loads(data)


def retrieve(case):
    status, result = post_json("retrieval", 8080, "/v1/retrieve", {"case": case, "query": QUESTION})
    if status == 503 and result == {"outcome": "error", "code": "SOURCE_INTEGRITY"}:
        return "error", None
    if status == 200 and result == {"outcome": "no_match", "evidence": []}:
        return "no_match", None
    if status == 200 and result.get("outcome") == "matched":
        evidence, = result["evidence"]
        return "matched", evidence
    raise ValueError("Unexpected retrieval result.")


def local_answer(evidence):
    passage = evidence["passage"]
    status, response = post_json("ollama", 11434, "/api/generate", {
        "model": MODEL, "stream": False, "think": False,
        "prompt": "Read the record. Respond with only the owner name after the last vertical bar.\n" + passage,
        "options": {"temperature": 0, "seed": 17, "num_predict": 24},
    }, timeout=125)
    if status != 200 or response.get("done") is not True:
        raise ValueError("Local Ollama did not complete the fixture.")
    answer = response["response"].strip()
    if answer != passage.rsplit("|", 1)[-1].strip():
        raise ValueError("Local answer differs from retrieved evidence.")
    return answer


def store_outcome(outcome):
    if outcome not in {"no_match", "matched", "error"}:
        raise ValueError("Unknown outcome.")
    auth = b64encode(("blueprint_writer:" + os.environ["BLUEPRINT_WRITER_PASSWORD"]).encode()).decode()
    query = b"INSERT INTO telemetry.retrieval_outcomes FORMAT JSONEachRow\n"
    record = json.dumps({"outcome": outcome, "runs": 1}).encode() + b"\n"
    status, _ = post("clickhouse", 8123, "/", query + record, headers={"Authorization": "Basic " + auth})
    if status != 200:
        raise ValueError("ClickHouse did not store the fixture outcome.")


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        """Keep prompts and request details outside diagnostics."""

    def reply(self, status, doc):
        payload = json.dumps(doc).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/v1/models":
            self.reply(200, {"object": "list", "data": [
                {"id": model, "object": "model", "owned_by": "blueprint"} for model in MODELS
            ]})
        elif self.path == "/health":
            self.reply(200, {"local_generations": self.server.generations})
        else:
            self.reply(404, {"error": "Unknown fixture route."})

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.reply(404, {"error": "Unknown fixture route."})
            return
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) != 1 or not lengths[0].isdigit()
                    or not 0 < int(lengths[0]) <= MAX_BODY or self.headers.get("Transfer-Encoding")):
                raise ValueError
            body = json.loads(self.rfile.read(int(lengths[0])))
            model = body["model"]
            turn = next(message["content"] for message in reversed(body["messages"]) if message["role"] == "user")
            if model not in MODELS or turn != QUESTION or body.get("stream") is not True:
                raise ValueError
        except (KeyError, TypeError, ValueError, StopIteration):
            self.reply(400, {"error": "Use a reviewed streaming fixture model and question."})
            return
        try:
            outcome, evidence = retrieve(MODELS[model])
            if outcome == "matched":
                answer = local_answer(evidence)
                self.server.generations += 1
            else:
                answer = {"no_match": "NOT_FOUND", "error": "RETRIEVAL_ERROR"}[outcome]
            store_outcome(outcome)
        except (OSError, ValueError, KeyError, TypeError):
            self.reply(502, {"error": "A local fixture dependency returned an unexpected result."})
            return

        completion = {"object": "chat.completion.chunk", "model": model, "id": uuid4().hex, "created": 0}
        chunk = completion | {"choices": [{"index": 0, "delta": {"content": answer}, "finish_reason": None}]}
        if evidence is not None:
            label = f'{evidence["source_id"]} · line {evidence["line"]}'
            chunk["event"] = {"type": "source", "data": {
                "source": {"name": label, "id": evidence["source_id"]},
                "document": [evidence["passage"]], "metadata": [{"source": label}],
            }}
        done = completion | {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        data = "".join(f"data: {json.dumps(event)}\n\n" for event in (chunk, done)) + "data: [DONE]\n\n"
        wire = data.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(wire)))
        self.end_headers()
        self.wfile.write(wire)


if __name__ == "__main__":
    with HTTPServer(("", 8000), Gateway) as server:
        server.generations = 0
        server.serve_forever()
