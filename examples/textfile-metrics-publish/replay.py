"""Replay publication of one fictional gauge through Node Exporter's textfile collector."""

import argparse
from contextlib import contextmanager
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener


HERE = Path(__file__).resolve().parent
METRIC = "fictional_finch_shelf_jobs"
TYPE_LINE = f"# TYPE {METRIC} gauge\n"
GAUGE = re.compile(re.escape(TYPE_LINE + METRIC + " ").encode() + rb"[0-9]+\n")
HTTP = build_opener(ProxyHandler({}))


def gauge(value):
    return f"{TYPE_LINE}{METRIC} {value}\n".encode("ascii")


def stage_candidate(directory, content, mtime):
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".finch-shelf-", suffix=".tmp", delete=False) as file:
        file.write(content)
        file.flush()
        os.utime(file.name, (mtime, mtime))
        os.fsync(file.fileno())
        return Path(file.name)


def publish_candidate(staged, destination):
    try:
        if not GAUGE.fullmatch(staged.read_bytes()):
            return False
        staged.replace(destination)
        return True
    finally:
        staged.unlink(missing_ok=True)


def fixture_state(path):
    return path.read_bytes(), path.stat().st_mtime_ns


def metric_value(lines, prefix):
    matches = [line.rsplit(maxsplit=1)[1] for line in lines if line.startswith(prefix)]
    value, = matches
    parsed = Decimal(value)
    if not parsed.is_finite() or parsed != parsed.to_integral_value():
        raise RuntimeError("Expected an integer fixture observation")
    return int(parsed)


def scrape(url):
    with HTTP.open(url + "/metrics", timeout=2) as response:
        lines = response.read(256_000).decode("utf-8").splitlines()
    return {
        "scraped_jobs": metric_value(lines, METRIC + " "),
        "scraped_mtime_seconds": metric_value(lines, "node_textfile_mtime_seconds{"),
        "scrape_error": metric_value(lines, "node_textfile_scrape_error "),
    }


def wait_for_exporter(process, url):
    deadline = monotonic() + 8
    while monotonic() < deadline and process.poll() is None:
        try:
            return scrape(url)
        except URLError:
            sleep(0.05)
    raise RuntimeError("The disposable Node Exporter did not become ready")


@contextmanager
def textfile_exporter(binary, directory):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    address = f"127.0.0.1:{port}"
    url = f"http://{address}"
    process = subprocess.Popen(
        [str(binary), "--collector.disable-defaults", "--collector.textfile",
         f"--collector.textfile.directory={directory}", f"--web.listen-address={address}",
         "--web.disable-exporter-metrics"],
        env={"PATH": os.defpath, "LANG": "C"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield url, wait_for_exporter(process, url)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def replay_case(binary, directory, case, seed):
    directory.mkdir()
    published = directory / "finch-shelf.prom"
    baseline = stage_candidate(directory, gauge(seed["previous_jobs"]), seed["previous_mtime_seconds"])
    if not publish_candidate(baseline, published):
        raise RuntimeError("The baseline did not match the fixture gauge format")
    before = fixture_state(published)

    with textfile_exporter(binary, directory) as (url, observed):
        if observed != {
            "scraped_jobs": seed["previous_jobs"],
            "scraped_mtime_seconds": seed["previous_mtime_seconds"],
            "scrape_error": 0,
        }:
            raise RuntimeError("The baseline scrape did not match the fixture")

        if case == "interrupted_write":
            staged = stage_candidate(directory, seed["partial_text"].encode("ascii"), seed["next_mtime_seconds"])
            decision = "INTERRUPTED"
        else:
            value = seed["invalid_value"] if case == "invalid_candidate" else seed["next_jobs"]
            staged = stage_candidate(directory, gauge(value), seed["next_mtime_seconds"])
            accepted = publish_candidate(staged, published)
            decision = "PUBLISHED" if accepted else "REJECTED"

        return {
            "decision": decision,
            **scrape(url),
            "prior_file_preserved": fixture_state(published) == before,
            "staged_file_present": staged.exists(),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-exporter", type=Path, required=True, help="Path to the trusted upstream executable")
    args = parser.parse_args()
    binary = args.node_exporter.resolve(strict=True)
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        parser.error("Run in a Linux network namespace with loopback as its only interface")
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="textfile-publish-") as scratch:
        root = Path(scratch)
        cases = {
            case: replay_case(binary, root / case, case, seed)
            for case in ("successful_update", "interrupted_write", "invalid_candidate")
        }
    passed = cases == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": cases}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
