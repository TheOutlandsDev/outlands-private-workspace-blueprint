"""Verify staged reads and no-overwrite moves on disposable WebDAV."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory, mkdtemp
from time import monotonic, sleep


SEED = Path(__file__).with_name("seed.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_isolated_network():
    rows = Path("/proc/net/dev").read_text().splitlines()[2:]
    names = [row.split(":", 1)[0].strip() for row in rows]
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    require(names == ["lo"] and not routes, "Run the replay in an isolated network namespace.")


def request(port, method, path, body=None, headers=None):
    client = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        client.request(method, path, body, headers or {})
        response = client.getresponse()
        return response.status, response.read(65536)
    finally:
        client.close()


def wait_for_webdav(process, port):
    deadline = monotonic() + 15
    while monotonic() < deadline and process.poll() is None:
        try:
            if request(port, "GET", "/fixture-readiness")[0] == 404:
                return
        except (OSError, HTTPException):
            pass
        sleep(0.1)
    raise ValueError("Disposable WebDAV did not become ready.")


@contextmanager
def webdav(binary, workspace, storage):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    process = subprocess.Popen(
        [
            binary, "serve", "webdav", storage, "--addr", f"127.0.0.1:{port}",
            "--config", "/dev/null", "--cache-dir", workspace / "cache",
            "--vfs-cache-mode", "off", "--dir-cache-time", "0s",
        ],
        cwd=workspace, env={"HOME": str(workspace), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_webdav(process, port)
        yield port
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def put_new(port, path, body):
    status, _ = request(port, "PUT", path, body)
    require(status == 201, "WebDAV upload did not report creation.")


def stage(port, storage, body):
    collection = Path(mkdtemp(prefix="stage-", dir=storage)).name
    path = f"/{collection}/parcel.txt"
    put_new(port, path, body)
    return path


def read_hash(port, path):
    status, data = request(port, "GET", path)
    require(status == 200, "WebDAV read-back failed.")
    return sha256(data).hexdigest()


def move_if_verified(port, staged, destination, expected_hash):
    if read_hash(port, staged) != expected_hash:
        return None
    status, _ = request(
        port, "MOVE", staged,
        headers={"Destination": f"http://127.0.0.1:{port}{destination}", "Overwrite": "F"},
    )
    return status


def replay(port, storage, seed):
    payload = seed["payload"].encode("utf-8")
    expected_hash = seed["payload_sha256"]
    require(sha256(payload).hexdigest() == expected_hash, "Source fixture hash differs.")
    approved = stage(port, storage, payload)
    require(move_if_verified(port, approved, "/verified.txt", expected_hash) == 201,
            "Verified stage did not move to the final path.")
    require(read_hash(port, "/verified.txt") == expected_hash
            and request(port, "GET", approved)[0] == 404,
            "The final hash or removal of the staging file did not verify.")
    print("PASS verified transfer: the final hash matched and the staging path was cleared.")

    altered = stage(port, storage, seed["altered_payload"].encode("utf-8"))
    require(move_if_verified(port, altered, "/mismatch.txt", expected_hash) is None,
            "A mismatched read-back passed the verification gate.")
    require(request(port, "GET", "/mismatch.txt")[0] == 404
            and read_hash(port, altered) == seed["altered_sha256"],
            "A failed verification changed the final path or the staged file.")
    print("PASS hash mismatch: the altered bytes stayed staged and no final file appeared.")

    destination = "/occupied.txt"
    put_new(port, destination, seed["existing_payload"].encode("utf-8"))
    existing_hash = seed["existing_sha256"]
    require(read_hash(port, destination) == existing_hash, "Existing fixture hash differs.")
    fresh = stage(port, storage, payload)
    require(move_if_verified(port, fresh, destination, expected_hash) == 412,
            "MOVE with Overwrite: F did not refuse the occupied destination.")
    require(read_hash(port, destination) == existing_hash
            and read_hash(port, fresh) == expected_hash,
            "The occupied destination or verified staging file changed.")
    print("PASS occupied destination: MOVE returned 412 and preserved both files.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rclone", required=True, type=Path, help="path to the rclone executable")
    args = parser.parse_args()
    try:
        require_isolated_network()
        binary = args.rclone.resolve(strict=True)
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="webdav-replay-", dir="/tmp") as scratch:
            workspace = Path(scratch).resolve()
            storage = workspace / "files"
            storage.mkdir()
            with webdav(binary, workspace, storage) as port:
                replay(port, storage, seed)
    except (OSError, HTTPException, json.JSONDecodeError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while starting or reading the disposable WebDAV fixture.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS WebDAV verified transfer: 3/3 cases.")


if __name__ == "__main__":
    main()
