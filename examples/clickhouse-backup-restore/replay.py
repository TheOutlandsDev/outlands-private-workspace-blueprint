"""Rehearse native ClickHouse backup and restore with fictional data."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import UUID, uuid4


HERE = Path(__file__).resolve().parent
IMAGE = (
    "clickhouse/clickhouse-server:26.7-alpine"
    "@sha256:2a36c138b8ed843fad95cf41e67df74bdfb6f1b5d7cedded62884b90add251db"
)
ARCHIVE_DIR = "/fixture-archives"
TABLE_DEFINITION = (
    "(batch UInt8, event_id UInt8, value UInt16) ENGINE = MergeTree "
    "PARTITION BY batch ORDER BY event_id"
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Lab:
    def __init__(self, workspace):
        self.prefix = "blueprint-ch-restore-" + uuid4().hex[:12]
        self.label = "blueprint.clickhouse-restore=" + self.prefix
        self.volume = self.prefix + "-archives"
        self.config = workspace / "backup-config.xml"
        shutil.copyfile(HERE / self.config.name, self.config)
        self.config.chmod(0o644)
        self.env = {"PATH": os.environ.get("PATH", os.defpath), "LANG": "C.UTF-8",
                    "DOCKER_CONFIG": str(workspace / "docker")}

    def docker(self, *args, payload=None, check=True):
        result = subprocess.run(
            ["docker", "--host", "unix:///var/run/docker.sock", *args],
            input=payload, text=True, capture_output=True, env=self.env, timeout=90,
        )
        if check and result.returncode:
            raise RuntimeError(f"Docker {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}")
        return result

    def create_archive_volume(self):
        platform = self.docker("image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", IMAGE).stdout.strip()
        require(platform == "linux/amd64", "Use the cached Linux AMD64 ClickHouse image.")
        self.docker("volume", "create", "--label", self.label, self.volume)
        self.docker(
            "run", "--rm", "--pull", "never", "--network", "none", "--label", self.label,
            "--user", "0:0", "--mount", self.archive_mount(), "--entrypoint", "/bin/sh",
            IMAGE, "-ec", f"chown clickhouse:clickhouse {ARCHIVE_DIR}",
        )

    def archive_mount(self, read_only=False):
        mount = f"type=volume,src={self.volume},dst={ARCHIVE_DIR}"
        return mount + ",readonly" if read_only else mount

    @contextmanager
    def server(self, role, read_only=False):
        name = self.prefix + "-" + role
        self.docker(
            "run", "--detach", "--pull", "never", "--name", name, "--label", self.label,
            "--network", "none", "--mount", self.archive_mount(read_only),
            "--mount", f"type=bind,src={self.config},dst=/etc/clickhouse-server/config.d/blueprint.xml,readonly",
            IMAGE,
        )
        try:
            network = self.docker("inspect", "--format", "{{.HostConfig.NetworkMode}}", name).stdout.strip()
            ports = self.docker("port", name).stdout.strip()
            require(network == "none" and not ports, "Unexpected network or published ports")
            deadline = monotonic() + 30
            while monotonic() < deadline:
                ready = self.sql(name, "SELECT 1", check=False)
                if ready.returncode == 0 and ready.stdout.strip() == "1":
                    break
                sleep(0.2)
            else:
                raise RuntimeError(f"The disposable {role} did not become ready: {ready.stderr.strip()}")
            yield name
        finally:
            self.docker("rm", "-f", "-v", name)

    def sql(self, container, query, payload=None, check=True):
        return self.docker(
            "exec", "-i", container, "clickhouse-client", "--host", "127.0.0.1", "--query", query,
            payload=payload, check=check,
        )

    def insert(self, container, table, rows):
        payload = "".join(json.dumps(row) + "\n" for row in rows)
        self.sql(container, f"INSERT INTO {table} FORMAT JSONEachRow", payload=payload)

    def rows(self, container, table):
        output = self.sql(
            container, f"SELECT batch, event_id, value FROM {table} ORDER BY batch, event_id FORMAT JSONEachRow",
        ).stdout
        return [json.loads(line) for line in output.splitlines()]

    def archive_hash(self, container, filename):
        path = f"{ARCHIVE_DIR}/{filename}"
        output = self.docker("exec", container, "sh", "-ec", 'test -s "$1"; sha256sum "$1"', "checksum", path).stdout
        digest = output.split()[0]
        require(re.fullmatch(r"[0-9a-f]{64}", digest), "Invalid archive digest")
        return digest

    def operation_status(self, container, operation_id):
        operation_id = str(UUID(operation_id))
        return self.sql(container, f"SELECT status FROM system.backups WHERE id = '{operation_id}'").stdout.strip()

    def completed(self, container, query, expected):
        operation_id, returned = self.sql(container, query).stdout.strip().split("\t")
        observed = self.operation_status(container, operation_id)
        require(returned == observed == expected, f"Expected native status {expected}")
        return observed

    def cleanup(self):
        selector = "label=" + self.label
        containers = self.docker("ps", "-aq", "--filter", selector).stdout.split()
        if containers:
            self.docker("rm", "-f", "-v", *containers)
        volumes = self.docker("volume", "ls", "-q", "--filter", selector).stdout.split()
        if volumes:
            self.docker("volume", "rm", *volumes)
        require(not self.docker("ps", "-aq", "--filter", selector).stdout.strip(), "Disposable containers remain")
        require(not self.docker("volume", "ls", "-q", "--filter", selector).stdout.strip(), "Disposable volumes remain")


def backup(lab, source, filename, batch=None):
    partition = "" if batch is None else f" PARTITIONS {int(batch)}"
    query = f"BACKUP TABLE fixture.events{partition} TO File('{ARCHIVE_DIR}/{filename}')"
    status = lab.completed(source, query, "BACKUP_CREATED")
    return status, lab.archive_hash(source, filename)


def restore_case(lab, target, case, filename, recorded, seed):
    backup_status, source_hash = recorded
    matches_archive = lab.archive_hash(target, filename) == source_hash
    require(matches_archive, "Archive checksum changed before restore")
    table = f"restored.{case}"
    query = f"RESTORE TABLE fixture.events AS {table} FROM File('{ARCHIVE_DIR}/{filename}')"
    restore_status = lab.completed(target, query, "RESTORED")
    rows = lab.rows(target, table)
    matches_seed = rows == seed["events"]
    return {
        "backup": backup_status,
        "restore": restore_status,
        "archive_hash_matches": matches_archive,
        "batches": sorted({row["batch"] for row in rows}),
        "rows": len(rows),
        "value_sum": sum(row["value"] for row in rows),
        "matches_seed": matches_seed,
        "decision": "PASS" if matches_seed else "HOLD",
    }


def occupied_case(lab, target, sentinel):
    table = "restored.occupied"
    lab.sql(target, f"CREATE TABLE {table} {TABLE_DEFINITION}")
    lab.insert(target, table, [sentinel])
    before = lab.rows(target, table)
    operation_id = str(uuid4())
    query = (
        f"RESTORE TABLE fixture.events AS {table} FROM File('{ARCHIVE_DIR}/full.zip') "
        f"SETTINGS id = '{operation_id}'"
    )
    rejected = lab.sql(target, query, check=False)
    require(
        rejected.returncode != 0
        and "(CANNOT_RESTORE_TABLE)" in rejected.stderr
        and "already contains some data" in rejected.stderr,
        "Expected ClickHouse to reject the nonempty table",
    )
    state = lab.operation_status(target, operation_id)
    after = lab.rows(target, table)
    return {
        "restore": state,
        "native_denial": "CANNOT_RESTORE_TABLE",
        "sentinel_unchanged": before == after == [sentinel],
        "rows": len(after),
        "decision": "HOLD",
    }


def run(lab, seed):
    lab.create_archive_volume()
    with lab.server("source") as source:
        lab.sql(source, "CREATE DATABASE fixture")
        lab.sql(source, f"CREATE TABLE fixture.events {TABLE_DEFINITION}")
        lab.insert(source, "fixture.events", seed["events"])
        require(lab.rows(source, "fixture.events") == seed["events"], "Source rows differ from the seed")
        full = backup(lab, source, "full.zip")
        partial = backup(lab, source, "partial.zip", seed["partial_batch"])
    with lab.server("target", read_only=True) as target:
        lab.sql(target, "CREATE DATABASE restored")
        return {
            "complete_restore": restore_case(lab, target, "complete", "full.zip", full, seed),
            "incomplete_backup": restore_case(lab, target, "partial", "partial.zip", partial, seed),
            "occupied_target": occupied_case(lab, target, seed["sentinel"]),
        }


def main():
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="clickhouse-backup-restore-") as workspace:
        lab = Lab(Path(workspace))
        try:
            cases = run(lab, seed)
        finally:
            lab.cleanup()
    passed = cases == seed["expected"]
    print(json.dumps({"result": "PASS" if passed else "FAIL", "cases": cases, "cleanup": "PASS"}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
