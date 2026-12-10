"""Run three synthetic Alertmanager routes against a disposable SMTP inbox."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
import json
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import tempfile
from threading import Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


HERE = Path(__file__).resolve().parent
# Python's isolated mode excludes the script directory from import resolution.
sys.path.insert(0, str(HERE))
from smtp_inbox import Inbox

HTTP = build_opener(ProxyHandler({}))
QUIET_SECONDS = 1.2


def request(base_url, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(base_url + path, data=data, headers={"Content-Type": "application/json"})
    with HTTP.open(req, timeout=2) as response:
        return response.read()


def await_ready(process, url):
    deadline = monotonic() + 8
    while monotonic() < deadline and process.poll() is None:
        try:
            request(url, "/-/ready")
            return
        except URLError:
            sleep(0.05)
    raise RuntimeError("Disposable Alertmanager did not become ready")


def unused_port():
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        return reservation.getsockname()[1]


@contextmanager
def test_instance(binary, workspace, inbox):
    config = json.loads((HERE / "alertmanager.example.json").read_text(encoding="utf-8"))
    config["global"]["smtp_smarthost"] = f"127.0.0.1:{inbox.server_address[1]}"
    config_path = workspace / "alertmanager.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    listen = f"127.0.0.1:{unused_port()}"
    url = "http://" + listen
    with (workspace / "alertmanager.log").open("wb") as log:
        process = subprocess.Popen(
            [str(binary), f"--config.file={config_path}", f"--storage.path={workspace / 'data'}",
             f"--web.listen-address={listen}", f"--web.external-url={url}",
             "--cluster.listen-address="],
            cwd=workspace,
            env={"PATH": os.defpath, "LANG": "C"},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            await_ready(process, url)
            yield url
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def publish(url, labels, note=""):
    now = datetime.now(timezone.utc)
    alert = {
        "labels": labels,
        "annotations": {"fixture_note": note},
        "startsAt": (now - timedelta(seconds=5)).isoformat(),
        "endsAt": (now + timedelta(minutes=2)).isoformat(),
    }
    request(url, "/api/v2/alerts", [alert])
    return alert


def observed_alert(url, labels):
    alerts = json.loads(request(url, "/api/v2/alerts"))
    return next((row for row in alerts if row["labels"] == labels), None)


def receive(inbox):
    try:
        data = inbox.messages.get(timeout=8)
    except queue.Empty:
        raise RuntimeError("Expected SMTP message did not arrive") from None
    return BytesParser(policy=policy.default).parsebytes(data)


def content(message):
    return [
        part.get_content()
        for part in message.walk()
        if part.get_content_maintype() == "text"
    ]


def allowed_fields(message, labels, state):
    expected_subject = f"{state} {labels['service']} {labels['severity']}"
    fields = [f"Service: {labels['service']}", f"Severity: {labels['severity']}", f"State: {state}"]
    bodies = content(message)
    return (
        str(message["Subject"]) == expected_subject
        and bool(bodies)
        and all(all(field in body for field in fields) for body in bodies)
    )


def extra_messages(inbox):
    """Count every additional delivery throughout the bounded observation."""
    deadline = monotonic() + QUIET_SECONDS
    count = 0
    while (remaining := deadline - monotonic()) > 0:
        try:
            inbox.messages.get(timeout=remaining)
        except queue.Empty:
            break
        count += 1
    return count


def alert_lifecycle(url, inbox, seed):
    labels = seed["matched"]
    alert = publish(url, labels)
    firing = receive(inbox)
    alert["endsAt"] = (datetime.now(timezone.utc) - timedelta(milliseconds=50)).isoformat()
    request(url, "/api/v2/alerts", [alert])
    resolved = receive(inbox)
    if not allowed_fields(firing, labels, "firing") or not allowed_fields(resolved, labels, "resolved"):
        raise RuntimeError("Unexpected lifecycle notification or fields")
    if extra_messages(inbox):
        raise RuntimeError("Unexpected additional lifecycle notification")
    return {"firing": 1, "resolved": 1}


def unmatched_alert(url, inbox, seed):
    labels = seed["unmatched"]
    publish(url, labels)
    return {
        "accepted_by_alertmanager": observed_alert(url, labels) is not None,
        "received": extra_messages(inbox),
    }


def privacy_filter(url, inbox, seed):
    labels, marker = seed["matched"], seed["planted_marker"]
    publish(url, labels, marker)
    source = observed_alert(url, labels)
    message = receive(inbox)
    decoded = [str(value) for _, value in message.items()] + content(message)
    return {
        "annotation_present_at_source": source is not None and source["annotations"].get("fixture_note") == marker,
        "allowed_fields_received": allowed_fields(message, labels, "firing"),
        "marker_found_in_message": any(marker in value for value in decoded),
        "received": 1 + extra_messages(inbox),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alertmanager", type=Path, required=True, help="Path to the trusted upstream executable")
    args = parser.parse_args()
    binary = args.alertmanager.resolve(strict=True)
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    results = {}
    for case in (alert_lifecycle, unmatched_alert, privacy_filter):
        with tempfile.TemporaryDirectory(prefix="alert-routing-") as directory, Inbox() as inbox:
            thread = Thread(target=inbox.serve_forever, daemon=True)
            thread.start()
            try:
                with test_instance(binary, Path(directory), inbox) as url:
                    results[case.__name__] = case(url, inbox, seed)
            finally:
                inbox.shutdown()
                thread.join()

    passed = results == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
