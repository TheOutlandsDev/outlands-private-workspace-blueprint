#!/usr/bin/env python3
"""Verify fictional post-failover endpoint evidence through isolated loopback."""

import argparse
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
from socket import create_connection
from socketserver import TCPServer
import sys


FIXTURE = Path(__file__).with_name("seed.json")
LOOPBACK = "127.0.0.1"
TIMEOUT = 2
CASE_IDS = ("replacement_identity_matches", "former_worker_endpoint_stale", "wrong_workload_http_200")


class IdentityHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/identity":
            self.send_error(404)
            return
        body = json.dumps({"workload_id": self.server.workload_id}).encode("utf-8")
        self.send_response_only(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        """Keep stdout limited to the replay result."""


def probe_identity(workload_id):
    with TCPServer((LOOPBACK, 0), IdentityHandler) as listener:
        listener.workload_id = workload_id
        listener.timeout = TIMEOUT
        port = listener.server_address[1]
        with closing(HTTPConnection(LOOPBACK, port, timeout=TIMEOUT)) as client:
            client.request("GET", "/identity")
            listener.handle_request()
            with closing(client.getresponse()) as response:
                status = response.status
                reported_id = json.loads(response.read(4096))["workload_id"]

    try:
        with create_connection((LOOPBACK, port), timeout=TIMEOUT):
            raise RuntimeError("The disposable loopback listener still accepts connections.")
    except ConnectionRefusedError:
        return status, reported_id


def assess(seed, case):
    endpoint = case["endpoint"]
    observed_at = endpoint.get("observed_at")
    evaluated_at = seed["evaluated_at"]
    age = evaluated_at - observed_at if type(observed_at) is int and 0 <= observed_at <= evaluated_at else None
    status = reported_id = listener_closed = None
    if (age is None or age > seed["max_evidence_age_seconds"]
            or observed_at <= seed["failover_at"]):
        decision, reason = "hold", "endpoint_evidence_missing_or_stale"
    elif endpoint.get("worker") != seed["replacement_worker"] or endpoint.get("ready") is not True:
        decision, reason = "hold", "replacement_endpoint_unverified"
    else:
        status, reported_id = probe_identity(case["response_workload_id"])
        listener_closed = True
        if status != 200 or reported_id != seed["expected_workload_id"]:
            decision, reason = "rejected", "workload_identity_not_verified"
        else:
            decision, reason = "passed", "replacement_endpoint_identity_verified"

    return {
        "decision": decision,
        "reason": reason,
        "endpoint_worker": endpoint.get("worker"),
        "endpoint_evidence_age_seconds": age,
        "probe_attempts": int(status is not None),
        "http_status": status,
        "observed_workload_id": reported_id,
        "listener_closed": listener_closed,
    }


def replay(seed):
    controller, former, replacement = (seed[name] for name in ("controller", "former_worker", "replacement_worker"))
    if len({controller, former, replacement}) != 3:
        raise ValueError("Expected one fictional control plane and two distinct workers.")
    failover_at, evaluated_at, max_age = (
        seed[name] for name in ("failover_at", "evaluated_at", "max_evidence_age_seconds")
    )
    if (any(type(value) is not int for value in (failover_at, evaluated_at, max_age))
            or not 0 <= failover_at <= evaluated_at or max_age < 0):
        raise ValueError("Expected a fixed clock, a failover time, and a freshness limit.")
    if tuple(case["id"] for case in seed["cases"]) != CASE_IDS:
        raise ValueError("Expected the three seeded endpoint cases in order.")

    results = []
    for case in seed["cases"]:
        report = assess(seed, case)
        if report != case["expected"]:
            raise ValueError(f"Unexpected result for {case['id']}.")
        results.append({"id": case["id"], **report})
    return results


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        original = FIXTURE.read_bytes()
        digest = sha256(original).hexdigest()
        seed = json.loads(original)
        cases = replay(seed)
        if sha256(FIXTURE.read_bytes()).hexdigest() != digest:
            raise ValueError("The fixture SHA-256 changed during replay.")
    except (OSError, HTTPException, RuntimeError, KeyError, TypeError, ValueError) as error:
        print(f"K3s service endpoint replay failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "result": "PASS",
        "evaluated_at": seed["evaluated_at"],
        "probe_attempts": sum(case["probe_attempts"] for case in cases),
        "listeners_closed": sum(case["listener_closed"] is True for case in cases),
        "cluster_writes": 0,
        "fixture_sha256": digest,
        "fixture_hash_unchanged": True,
        "cases": cases,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
