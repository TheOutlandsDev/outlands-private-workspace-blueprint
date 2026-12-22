#!/usr/bin/env python3
"""Run each fictional Account Portal case with a fresh HTTPS identity fixture."""

import asyncio
from base64 import b64encode
import errno
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "modules" / "native-auth"))
from run_native import tls_fixture

CASES = (
    ("owner_sign_in", "invented-owner", 1),
    ("reader_denied", "invented-reader", 1),
    ("owner_sign_out", "invented-owner", 0),
)


def browser_input(config, fixture_dir, case):
    cert = x509.load_pem_x509_certificate((fixture_dir / "fixture-cert.pem").read_bytes())
    public_key = cert.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return json.dumps({
        "origin": config.origin,
        "issuer": config.issuer,
        "fixture_spki": b64encode(sha256(public_key).digest()).decode("ascii"),
        "case": case,
    }).encode()


async def check_browser(config, fixture_dir, case, profile_dir):
    env = dict(os.environ, TMPDIR=str(profile_dir), XDG_CONFIG_HOME=str(profile_dir),
               XDG_CACHE_HOME=str(profile_dir), XDG_DATA_HOME=str(profile_dir))
    process = await asyncio.create_subprocess_exec(
        "node", str(HERE / "browser_check.cjs"), env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        output, error = await asyncio.wait_for(
            process.communicate(browser_input(config, fixture_dir, case)), 60
        )
    finally:
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.communicate(), 8)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
    if process.returncode:
        # The driver emits only a predetermined step label, never a browser trace.
        message = error.decode(errors="replace").strip()
        if message.startswith("Chromium check failed at: ") and "\n" not in message:
            raise RuntimeError(f"{case}: {message}")
        raise RuntimeError(f"{case}: Chromium driver did not complete.")
    result = json.loads(output)
    if result.get("case") != case or result.get("external_requests") != 0:
        raise RuntimeError("Unexpected browser result or external requests.")
    return result


def verify_closed(config):
    for origin in (config.origin, config.issuer):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1)
            if sock.connect_ex(("127.0.0.1", urlsplit(origin).port)) != errno.ECONNREFUSED:
                raise RuntimeError("Could not verify that a fixture listener closed.")


async def run_case(case, subject, expected_sessions):
    with TemporaryDirectory(prefix="portal-browser-", dir="/tmp") as scratch:
        profile_dir = Path(scratch)
        async with tls_fixture(account_portal=True) as (config, issuer, adapter, _, fixture_dir):
            issuer.subject = subject
            observed = await check_browser(config, fixture_dir, case, profile_dir)
            if len(adapter.sessions) != expected_sessions:
                raise RuntimeError(f"{case}: Unexpected server-side session count.")
    verify_closed(config)
    if fixture_dir.exists() or profile_dir.exists():
        raise RuntimeError("Fixture or browser scratch directory stayed on disk.")
    return dict(observed, server_sessions=expected_sessions, listeners_closed=True, scratch_removed=True)


async def main():
    results = []
    for case, subject, sessions in CASES:
        results.append(await run_case(case, subject, sessions))
    print(json.dumps({"result": "PASS", "cases": results}, sort_keys=True))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except RuntimeError as error:
        sys.exit(str(error))
