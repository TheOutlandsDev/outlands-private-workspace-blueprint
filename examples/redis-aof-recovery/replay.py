"""Verify Redis append-only recovery using a disposable local instance."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic, sleep


SEED = Path(__file__).with_name("seed.json")
AOF_DIRECTORY = "appendonlydir"
MANIFEST = "appendonly.aof.manifest"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def environment(workspace):
    return {"HOME": str(workspace), "PATH": os.defpath, "LANG": "C"}


def cli_command(cli, socket_path, *args):
    return subprocess.run(
        [cli, "-s", socket_path, "-e", "--raw", *args],
        cwd=socket_path.parent, env=environment(socket_path.parent),
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=3,
    )


def redis(cli, socket_path, *args):
    result = cli_command(cli, socket_path, *args)
    require(result.returncode == 0, "A Redis fixture command failed.")
    return result.stdout.removesuffix("\n")


@contextmanager
def redis_process(server, data):
    socket_path = data / "redis.sock"
    with TemporaryFile(dir=data) as log:
        process = subprocess.Popen(
            [
                server, "--port", "0", "--unixsocket", socket_path, "--unixsocketperm", "700",
                "--dir", data, "--daemonize", "no", "--supervised", "no", "--save", "",
                "--appendonly", "yes", "--appendfsync", "always", "--appenddirname", AOF_DIRECTORY,
                "--aof-use-rdb-preamble", "no", "--auto-aof-rewrite-percentage", "0",
                "--aof-load-truncated", "no",
            ],
            cwd=data, env=environment(data), stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            yield process, socket_path, log
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


@contextmanager
def running_redis(server, cli, data):
    with redis_process(server, data) as (process, socket_path, _):
        deadline = monotonic() + 10
        while monotonic() < deadline and process.poll() is None:
            if socket_path.exists():
                ping = cli_command(cli, socket_path, "PING")
                if ping.returncode == 0 and ping.stdout.strip() == "PONG":
                    break
            sleep(0.05)
        else:
            raise ValueError("Disposable Redis did not become ready.")
        yield socket_path
    require(process.returncode == 0, "Disposable Redis did not shut down cleanly.")


def aof_hashes(directory):
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in directory.iterdir()}


def check_strict_startup(server, workspace, intact):
    source = intact / AOF_DIRECTORY
    intact_hashes = aof_hashes(source)
    damaged_data = workspace / "damaged"
    damaged_data.mkdir()
    aof = damaged_data / AOF_DIRECTORY
    shutil.copytree(source, aof)
    entries = [line.split() for line in (aof / MANIFEST).read_text(encoding="utf-8").splitlines()]
    incremental = [fields[1] for fields in entries
                   if len(fields) == 6 and fields[0] == "file" and fields[4:] == ["type", "i"]]
    require(len(incremental) == 1 and Path(incremental[0]).name == incremental[0],
            "Expected one local incremental AOF file in the manifest.")
    log_file = aof / incremental[0]
    contents = log_file.read_bytes()
    require(contents.endswith(b"\r\n"), "Expected the disposable AOF to end in a complete command.")
    log_file.write_bytes(contents[:-1])
    damaged_hashes = aof_hashes(aof)
    require(damaged_hashes != intact_hashes, "The disposable AOF copy was not changed.")
    with redis_process(server, damaged_data) as (process, _, log):
        code = process.wait(timeout=8)
        log.seek(0)
        output = log.read()
        require(code != 0 and b"Unexpected end of file reading the append only file" in output
                and b"Ready to accept connections" not in output,
                "Redis did not specifically refuse the truncated AOF at startup.")
    require(aof_hashes(aof) == damaged_hashes and aof_hashes(source) == intact_hashes,
            "Strict startup changed the damaged copy or intact AOF.")
    print("PASS damaged copy: strict startup refused the truncated AOF and left both copies unchanged.")


def replay(server, cli, workspace, seed):
    data = workspace / "intact"
    data.mkdir()
    before = seed["initial"]
    update = seed["update"]
    deleted = seed["delete"]
    require(len(before) == 2 and set(before) == {update["key"], deleted}
            and update["value"] != before[update["key"]],
            "Expected two initial keys, one update, and one deletion.")
    with running_redis(server, cli, data) as path:
        for key, value in before.items():
            require(redis(cli, path, "SET", key, value) == "OK", "A seeded write failed.")
    with running_redis(server, cli, data) as path:
        restored = {key: redis(cli, path, "GET", key) for key in before}
        require(restored == before and redis(cli, path, "DBSIZE") == "2",
                "The first restart did not recover the two expected keys and values.")
        print("PASS restart: both seeded key values were recovered.")
        require(redis(cli, path, "SET", update["key"], update["value"]) == "OK"
                and redis(cli, path, "DEL", deleted) == "1", "Seeded update or deletion failed.")
    with running_redis(server, cli, data) as path:
        require(redis(cli, path, "GET", update["key"]) == update["value"]
                and redis(cli, path, "EXISTS", deleted) == "0"
                and redis(cli, path, "DBSIZE") == "1",
                "The updated value or the deletion did not survive the second restart.")
        print("PASS update and delete: the updated value and deletion both survived restart.")
    check_strict_startup(server, workspace, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--redis-server", required=True, type=Path)
    parser.add_argument("--redis-cli", required=True, type=Path)
    args = parser.parse_args()
    try:
        server = args.redis_server.resolve(strict=True)
        cli = args.redis_cli.resolve(strict=True)
        seed = json.loads(SEED.read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="redis-aof-", dir="/tmp") as scratch:
            replay(server, cli, Path(scratch).resolve(), seed)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Replay failed while preparing the fixture or running disposable Redis.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS Redis AOF recovery: 3/3 cases.")


if __name__ == "__main__":
    main()
