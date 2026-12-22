#!/usr/bin/env python3
"""Serve read-only access decisions and drive fictional admin actions over stdin."""

from contextlib import closing
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socket
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread

HERE = Path(__file__).resolve().parent
LOOPBACK = "127.0.0.1"
CASES = {"grant", "expiry", "revocation"}
SCHEMA = """
CREATE TABLE grants (
    grant_id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    application TEXT NOT NULL,
    issued_tick INTEGER NOT NULL,
    expires_tick INTEGER NOT NULL CHECK (expires_tick > issued_tick),
    revoked_tick INTEGER,
    UNIQUE (subject, application)
);
CREATE TABLE audit (
    sequence INTEGER PRIMARY KEY,
    action TEXT NOT NULL,
    grant_id TEXT NOT NULL,
    actor TEXT NOT NULL,
    tick INTEGER NOT NULL
);
"""


def issue_grant(ledger, seed, tick):
    with closing(sqlite3.connect(ledger)) as db, db:
        db.execute(
            "INSERT INTO grants (grant_id, subject, application, issued_tick, expires_tick) VALUES (?, ?, ?, ?, ?)",
            (seed["grant_id"], seed["subject"], seed["application"], tick, seed["expires_tick"]),
        )
        db.execute(
            "INSERT INTO audit (action, grant_id, actor, tick) VALUES (?, ?, ?, ?)",
            ("granted", seed["grant_id"], seed["actor"], tick),
        )


def revoke_grant(ledger, seed, tick):
    with closing(sqlite3.connect(ledger)) as db, db:
        result = db.execute(
            "UPDATE grants SET revoked_tick = ? WHERE grant_id = ? AND revoked_tick IS NULL",
            (tick, seed["grant_id"]),
        )
        if result.rowcount != 1:
            raise ValueError("Expected exactly one active fictional grant.")
        db.execute(
            "INSERT INTO audit (action, grant_id, actor, tick) VALUES (?, ?, ?, ?)",
            ("revoked", seed["grant_id"], seed["actor"], tick),
        )


def allows(ledger, subject, application, tick):
    with closing(sqlite3.connect(ledger)) as db:
        row = db.execute(
            "SELECT 1 FROM grants WHERE subject = ? AND application = ? "
            "AND issued_tick <= ? AND expires_tick > ? AND revoked_tick IS NULL",
            (subject, application, tick, tick),
        ).fetchone()
        return row is not None


def audit_events(ledger):
    with closing(sqlite3.connect(ledger)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT action, grant_id, actor, tick FROM audit ORDER BY sequence")]


def handler_for(ledger, allowed_apps, sessions, now):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def reply(self, status, body):
            encoded = json.dumps(body, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            try:
                cookie = SimpleCookie()
                cookie.load(self.headers.get("Cookie", ""))
            except CookieError:
                cookie = {}
            session = cookie.get("fixture_session")
            subject = sessions.get(session.value) if session else None
            if self.path == "/session":
                self.reply(200 if subject else 401, {"signed_in": bool(subject)})
                return
            application = allowed_apps.get(self.path)
            if application is None:
                self.reply(404, {"result": "not_found"})
            elif subject is None:
                self.reply(401, {"result": "sign_in_required"})
            elif allows(ledger, subject, application, now()):
                self.reply(200, {"result": "allowed", "application": application})
            else:
                self.reply(403, {"result": "denied"})

    return Handler


def expect_command(command):
    if sys.stdin.readline().strip() != command:
        raise ValueError("Unexpected command on the private fixture pipe.")


def emit(payload):
    print(json.dumps(payload), flush=True)


def run(case, seed, scratch):
    clock = seed["issued_tick"]
    ledger = scratch / "grants.sqlite3"
    with closing(sqlite3.connect(ledger)) as db:
        db.executescript(SCHEMA)
    token = secrets.token_urlsafe(32)
    apps = {"/apps/" + seed[key]: seed[key] for key in ("application", "other_application")}
    handler = handler_for(ledger, apps, {token: seed["subject"]}, lambda: clock)
    with ThreadingHTTPServer((LOOPBACK, 0), handler) as server:
        port = server.server_port
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            emit({"port": port, "session": token})
            expect_command("grant")
            issue_grant(ledger, seed, clock)
            if case == "expiry":
                clock = seed["expires_tick"] - 1
            emit({"tick": clock})
            expect_command("transition")
            if case == "expiry":
                clock = seed["expires_tick"]
            elif case == "revocation":
                clock = seed["revoke_tick"]
                revoke_grant(ledger, seed, clock)
            emit({"tick": clock})
            expect_command("close")
        finally:
            server.shutdown()
            thread.join(timeout=3)
            if thread.is_alive():
                raise RuntimeError("The fixture server thread did not stop.")
    try:
        with socket.create_connection((LOOPBACK, port), timeout=2):
            raise RuntimeError("The fixture listener remained open.")
    except ConnectionRefusedError:
        return audit_events(ledger)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CASES:
        sys.exit("Usage: fixture.py grant|expiry|revocation")
    fixture = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    if not fixture["issued_tick"] < fixture["revoke_tick"] < fixture["expires_tick"]:
        sys.exit("Invalid seeded grant clock.")
    with TemporaryDirectory(prefix="grant-ledger-") as directory:
        scratch = Path(directory)
        events = run(sys.argv[1], fixture, scratch)
    if scratch.exists():
        sys.exit("Fixture ledger directory was not removed.")
    emit({"audit": events, "listener_closed": True, "ledger_removed": True})
