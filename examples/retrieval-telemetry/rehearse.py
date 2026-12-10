"""Replay fictional retrieval and verify its counts in disposable local services."""

import argparse
from hashlib import sha256
from ipaddress import IPv4Network
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from time import sleep
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from verify_grafana import verify

PLUGIN = "grafana-clickhouse-datasource"
PLUGIN_BYTES = 14_579_324
PLUGIN_SHA256 = "685a86a787dce383224e0bbe7f455acd339d3f42f3c9fef6598bb2f64d42e0ad"
PLUGIN_URL = (
    "https://grafana.com/api/plugins/grafana-clickhouse-datasource/"
    "versions/4.24.0/download?os=linux&arch=amd64"
)
QUESTION = "Who owns the fictional Quillbarrow Relay?"
PASSAGE = "Quillbarrow Relay | owner | Neri"
MARKERS = (QUESTION, PASSAGE, "quillbarrow-current", "quillbarrow-draft", "source_id", "passage")
CASES = (
    ("draft-only", 200, {"outcome": "no_match", "evidence": []}),
    ("with-current", 200, {"outcome": "matched", "evidence": [
        {"source_id": "quillbarrow-current", "line": 3, "passage": PASSAGE},
    ]}),
    ("integrity-failure", 503, {"outcome": "error", "code": "SOURCE_INTEGRITY"}),
)
EXPECTED_ROWS = [{"outcome": value, "runs": 1} for value in ("error", "matched", "no_match")]
QUERY = "SELECT outcome, runs FROM telemetry.retrieval_outcomes ORDER BY outcome FORMAT JSONEachRow"
REQUEST = """
import sys
from http.client import HTTPConnection

client = HTTPConnection("127.0.0.1", 8080, timeout=5)
client.request("POST", "/v1/retrieve", body=sys.stdin.buffer.read(),
               headers={"Content-Type": "application/json"})
response = client.getresponse()
print(response.status)
sys.stdout.buffer.write(response.read(65536))
"""


def require(condition, explanation):
    if not condition:
        raise RuntimeError(explanation)


class Rehearsal:
    def __init__(self, scratch, subnet):
        self.scratch = scratch
        self.name = "blueprint-retrieval-" + secrets.token_hex(8)
        self.assets = scratch / "assets"
        self.plugin = scratch / "plugins" / PLUGIN
        docker_config = scratch / "docker"
        docker_config.mkdir()
        empty_env = scratch / "empty.env"
        empty_env.touch()
        self.env = {
            "PATH": os.environ.get("PATH", os.defpath), "LANG": "C.UTF-8",
            "DOCKER_HOST": "unix:///var/run/docker.sock", "DOCKER_CONFIG": str(docker_config),
            "COMPOSE_ANSI": "never", "COMPOSE_PROGRESS": "plain",
            "REPLAY_ASSET_DIR": str(self.assets), "REPLAY_PLUGIN_DIR": str(self.plugin),
            "REPLAY_LOADER_PASSWORD": secrets.token_hex(24),
            "REPLAY_READER_PASSWORD": secrets.token_hex(24),
            "REPLAY_GRAFANA_PASSWORD": secrets.token_hex(24),
        }
        self.arguments = (
            "--project-name", self.name, "--env-file", empty_env, "-f", HERE / "compose.yaml",
        )
        if subnet:
            require(subnet.is_private and not subnet.is_loopback and not subnet.is_link_local
                    and not subnet.is_reserved and subnet.prefixlen <= 29,
                    "Provide an unused private IPv4 subnet with room for three services.")
            override = scratch / "network.yaml"
            override.write_text(json.dumps({
                "networks": {"replay": {"ipam": {"config": [{"subnet": str(subnet)}]}}},
            }))
            self.arguments += ("-f", override)

    def run(self, label, *command, stdin=None, seconds=60, error=None):
        result = subprocess.run(command, cwd=HERE, env=self.env, input=stdin, capture_output=True,
                                timeout=seconds)
        output = result.stdout.decode(errors="replace")
        (self.scratch / (label + ".log")).write_bytes(result.stdout + result.stderr)
        if error is None:
            require(result.returncode == 0, f"{label} failed (exit {result.returncode}).")
        else:
            require(result.returncode != 0 and error.encode() in result.stdout + result.stderr,
                    f"{label} did not return the expected denial.")
        return output

    def compose(self, label, *command, **options):
        return self.run(label, "docker", "compose", *self.arguments, *command, **options)

    def resources(self):
        label = "label=com.docker.compose.project=" + self.name
        commands = (("ps", "-aq"), ("network", "ls", "-q"), ("volume", "ls", "-q"))
        return [self.run("inventory-" + cmd[0], "docker", *cmd, "--filter", label).splitlines()
                for cmd in commands]

    def checked_container(self, service):
        identifier = self.compose("id-" + service, "ps", "-q", service).strip()
        require(re.fullmatch(r"[a-f0-9]{64}", identifier), f"Missing disposable {service} container.")
        require(not self.run("ports-" + service, "docker", "port", identifier).strip(),
                "Unexpected published container ports.")
        networks = self.run("networks-" + service, "docker", "inspect", "--format",
                            "{{range $name, $info := .NetworkSettings.Networks}}{{$name}} {{end}}",
                            identifier).split()
        require(networks == [self.name + "_replay"], "Unexpected container network membership.")
        return identifier

    def sql(self, label, *options, stdin=None, error=None):
        return self.compose(label, "exec", "-T", "clickhouse", "sh", "-ec",
                            'exec clickhouse-client --host clickhouse --user "$CLICKHOUSE_USER" '
                            '--password "$CLICKHOUSE_PASSWORD" "$@"', "rehearsal", *options,
                            stdin=stdin, error=error)

    def stage(self, archive, offline):
        arch = self.run("docker-arch", "docker", "info", "--format", "{{.Architecture}}").strip()
        require(arch == "x86_64", "Use a local x86-64 Linux Docker engine.")
        self.run("compose-version", "docker", "compose", "version")
        assets = ("retrieval.py", "fixture.json", "grafana/datasources/retrieval.yaml",
                  "grafana/dashboards/provider.yaml", "grafana/outcomes.json")
        for name in assets:
            destination = self.assets / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HERE / name, destination)
            destination.chmod(0o644)
        for directory, _, _ in os.walk(self.assets):
            Path(directory).chmod(0o755)

        if archive is None:
            require(not offline, "Supply the pinned plugin archive for an offline rehearsal.")
            archive = self.scratch / "plugin.zip"
            self.run("download-plugin", "curl", "--disable", "--fail", "--silent", "--show-error",
                     "--location", "--proto", "=https", "--proto-redir", "=https", "--max-time", "120",
                     "--output", archive, PLUGIN_URL, seconds=130)
        require(archive.is_file() and archive.stat().st_size == PLUGIN_BYTES,
                "Unexpected Grafana plugin archive size.")
        file_hash = sha256()
        with archive.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                file_hash.update(chunk)
        require(file_hash.hexdigest() == PLUGIN_SHA256, "Grafana plugin archive SHA-256 differs.")
        with ZipFile(archive) as bundle:
            for member in bundle.infolist():
                parts = Path(member.filename).parts
                require(parts and parts[0] == PLUGIN and ".." not in parts,
                        "Unexpected path in the pinned plugin archive.")
                target = Path(bundle.extract(member, self.plugin.parent))
                executable = member.external_attr & (0o111 << 16)
                target.chmod(0o755 if member.is_dir() or executable else 0o644)

        images = self.compose("compose-images", "config", "--images").splitlines()
        require(len(set(images)) == 3 and all(re.search(r"@sha256:[a-f0-9]{64}$", ref) for ref in images),
                "Expected three digest-pinned public images.")
        for index, image in enumerate(images):
            try:
                self.run(f"inspect-image-{index}", "docker", "image", "inspect", "--format", "{{.Id}}", image)
            except RuntimeError:
                require(not offline, "A pinned Docker image is missing from the local cache.")
                self.run(f"pull-image-{index}", "docker", "pull", image, seconds=900)

    def seed_and_check_storage(self):
        for _ in range(45):
            try:
                self.sql("clickhouse-ready", "--query", "SELECT 1")
                break
            except RuntimeError:
                sleep(1)
        else:
            raise RuntimeError("ClickHouse did not become ready.")
        schema = (HERE / "schema.sql").read_text()
        password = self.env["REPLAY_READER_PASSWORD"]
        grants = (
            f"CREATE USER telemetry_reader IDENTIFIED WITH sha256_password BY '{password}';\n"
            "GRANT SELECT ON telemetry.retrieval_outcomes TO telemetry_reader;\n"
        )
        self.sql("create-schema", "--multiquery", stdin=(schema + grants).encode())

        receipts = []
        for case, expected_status, expected in CASES:
            reply = self.compose("retrieval-" + case, "exec", "-T", "retrieval", "python", "-I", "-B",
                                 "-u", "-c", REQUEST, stdin=json.dumps({"case": case, "query": QUESTION}).encode())
            status, body = reply.split("\n", 1)
            observed = json.loads(body)
            require(int(status) == expected_status and observed == expected, f"Unexpected retrieval case: {case}")
            receipts.append({"outcome": observed["outcome"], "runs": 1})

        insert = "INSERT INTO telemetry.retrieval_outcomes FORMAT JSONEachRow"
        payload = "".join(json.dumps(row) + "\n" for row in receipts).encode()
        self.sql("write-counts", "--query", insert, stdin=payload)
        bad = json.dumps({"outcome": QUESTION, "runs": 1}).encode() + b"\n"
        self.sql("reject-raw-prompt", "--query", insert, stdin=bad, error="UNKNOWN_ELEMENT_OF_ENUM")
        self.compose("reader-write-denied", "exec", "-T", "clickhouse", "sh", "-ec",
                     'IFS= read -r password; exec clickhouse-client --host clickhouse '
                     '--user telemetry_reader --password "$password" --query "$1"',
                     "rehearsal", "INSERT INTO telemetry.retrieval_outcomes VALUES ('matched',1)",
                     stdin=(password + "\n").encode(), error="ACCESS_DENIED")

        columns = self.sql("schema-readback", "--query", "SELECT name FROM system.columns "
                           "WHERE database = 'telemetry' AND table = 'retrieval_outcomes' ORDER BY position")
        require(columns.splitlines() == ["outcome", "runs"], "Unexpected ClickHouse telemetry columns.")
        stored = self.sql("clickhouse-readback", "--query", QUERY)
        rows = [json.loads(line) for line in stored.splitlines()]
        require(rows == EXPECTED_ROWS and not any(marker in stored for marker in MARKERS),
                "Unexpected stored outcomes or synthetic source content in ClickHouse.")
        return rows

    def execute(self):
        require(not any(self.resources()), "Expected a fresh disposable project.")
        try:
            self.compose("start", "up", "-d", "--pull", "never", seconds=120)
            active, networks, _ = self.resources()
            require(len(active) == 3 and len(networks) == 1 and
                    self.run("verify-network", "docker", "network", "inspect", "--format", "{{.Internal}}",
                             networks[0]).strip() == "true", "Expected three services on a single internal network.")
            containers = {name: self.checked_container(name)
                          for name in ("clickhouse", "retrieval", "grafana")}
            rows = self.seed_and_check_storage()
            dashboard = verify(self.run, containers["grafana"], MARKERS)
        finally:
            self.compose("cleanup", "down", "--volumes", seconds=90)
            require(not any(self.resources()), "Disposable project resources remain.")
        return {
            "status": "PASS",
            "retrieval": {name: {"http": code, "outcome": response["outcome"]}
                          for name, code, response in CASES},
            "clickhouse": rows, "grafana": dashboard, "source_markers_in_telemetry": 0,
            "reader_can_write": False, "project_removed": True,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin-archive", type=Path, help="Use a local copy of the pinned plugin archive.")
    parser.add_argument("--offline", action="store_true", help="Require the archive and images to be cached.")
    parser.add_argument("--subnet", type=IPv4Network, help="Use an available private subnet for this rehearsal.")
    args = parser.parse_args()
    os.umask(0o077)
    scratch = Path(mkdtemp(prefix="retrieval-telemetry-", dir="/tmp"))
    try:
        example = Rehearsal(scratch, args.subnet)
        example.stage(args.plugin_archive.resolve() if args.plugin_archive else None, args.offline)
        print("Dependencies verified. Starting the local replay.", file=sys.stderr, flush=True)
        report = example.execute()
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError,
            KeyboardInterrupt) as error:
        print(f"Replay failed. Private diagnostics: {scratch}", file=sys.stderr)
        if isinstance(error, RuntimeError):
            print(error, file=sys.stderr)
        return 1
    shutil.rmtree(scratch)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
