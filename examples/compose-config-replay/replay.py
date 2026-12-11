"""Verify the resolved settings and hash of a fictional Compose service."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
PROJECT = "harbor-press-fixture"
SERVICE = "press"
BASE = "compose.yaml"
LAYOUT = "compose.layout.yaml"
RELEASE = "compose.release.yaml"
MISSING = "compose.missing.yaml"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compose(docker, workspace, *args):
    return subprocess.run(
        [
            docker, "--config", workspace / "docker-config",
            "--host", f"unix://{workspace / 'unavailable.sock'}",
            "compose", "--project-directory", workspace, "--project-name", PROJECT,
            "--env-file", workspace / "empty.env", *args,
        ],
        cwd=workspace, env={"HOME": str(workspace), "PATH": os.defpath, "LANG": "C"},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15,
    )


def verify_order(docker, workspace, files, expected, seed):
    inputs = []
    for filename in files:
        inputs.extend(("-f", filename))
    rendered = compose(docker, workspace, *inputs, "config", "--format", "json")
    require(rendered.returncode == 0, "Compose did not render the supplied file order.")
    model = json.loads(rendered.stdout)
    require(model["name"] == PROJECT and set(model["services"]) == {SERVICE},
            "Rendered project or service differs from the fixture.")
    service = model["services"][SERVICE]
    environment = {**seed["common_environment"], "PRESS_MODE": expected["mode"]}
    require(service["environment"] == environment and service["image"] == seed["image"]
            and service["command"] == seed["command"],
            "Rendered service settings differ from the fixture.")

    hashed = compose(docker, workspace, *inputs, "config", "--hash", SERVICE)
    hash_fields = hashed.stdout.split()
    require(hashed.returncode == 0 and hash_fields == [SERVICE, expected["hash"]],
            "Compose service hash differs from the fixture.")
    return hash_fields[1]


def replay(docker, workspace, seed):
    (workspace / "docker-config").mkdir()
    (workspace / "empty.env").touch()
    for filename in (BASE, LAYOUT, RELEASE):
        shutil.copyfile(HERE / filename, workspace / filename)
    version = compose(docker, workspace, "version", "--short")
    require(version.returncode == 0 and version.stdout.strip().removeprefix("v") == seed["compose_version"],
            "Use Docker Compose v5.5.0 for the pinned service hashes.")

    approved = verify_order(docker, workspace, (BASE, LAYOUT, RELEASE), seed["approved"], seed)
    print("PASS approved order: service settings and hash matched.")

    reversed_hash = verify_order(docker, workspace, (BASE, RELEASE, LAYOUT), seed["reversed"], seed)
    require(approved != reversed_hash and seed["approved"]["mode"] != seed["reversed"]["mode"],
            "Reversing the overrides did not produce the expected drift.")
    print("PASS reversed overrides: the effective mode and service hash both changed.")

    missing = compose(docker, workspace, "-f", BASE, "-f", LAYOUT, "-f", MISSING,
                      "config", "--format", "json")
    require(missing.returncode != 0 and not missing.stdout.strip()
            and MISSING in missing.stderr and "no such file or directory" in missing.stderr,
            "Compose must refuse the missing override without a rendered model.")
    print("PASS missing override: Compose reported the missing input and produced no model.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker", required=True, type=Path, help="path to the Docker CLI")
    args = parser.parse_args()
    try:
        docker = args.docker.resolve(strict=True)
        seed = json.loads((HERE / "seed.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="compose-config-replay-", dir="/tmp") as scratch:
            replay(docker, Path(scratch).resolve(), seed)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, subprocess.TimeoutExpired):
        raise SystemExit("Replay failed while preparing or rendering the fictional Compose files.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("PASS Docker Compose configuration replay: 3/3 cases.")


if __name__ == "__main__":
    main()
